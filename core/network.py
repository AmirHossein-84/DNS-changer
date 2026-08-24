import ctypes
import os
import re
import shutil
import socket
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

IP_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
IPV6_PATTERN = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){1,7}[0-9a-fA-F]{1,4}\b")

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def is_admin() -> bool:
    """Check if the current process has administrative / root privileges."""
    try:
        if IS_WINDOWS:
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        return os.geteuid() == 0
    except Exception:
        return False


def is_networkmanager_available() -> bool:
    """Checks whether nmcli is installed and NetworkManager daemon is reachable."""
    if not IS_LINUX:
        return False
    if not shutil.which("nmcli"):
        return False
    try:
        res = subprocess.run(["nmcli", "general", "status"], capture_output=True, text=True, timeout=2)
        return res.returncode == 0
    except Exception:
        return False


def _run_nmcli(args: List[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
    """Helper to run nmcli commands safely with argument lists and privilege fallback if needed."""
    cmd = ["nmcli"] + args
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, returncode=1, stdout="", stderr="Command timed out")
    except Exception as e:
        return subprocess.CompletedProcess(cmd, returncode=1, stdout="", stderr=str(e))

    if res.returncode != 0 and any(
        err_keyword in (res.stderr or "").lower()
        for err_keyword in ("insufficient privileges", "not authorized", "permission denied", "authorization")
    ):
        if not is_admin() and shutil.which("sudo"):
            try:
                res_sudo = subprocess.run(["sudo", "nmcli"] + args, capture_output=True, text=True, timeout=timeout)
                return res_sudo
            except Exception:
                pass
    return res


def elevate_privileges() -> bool:
    """
    Relaunches the current script or executable with Administrator / Root privileges.
    Works seamlessly on Windows (UAC runas) and macOS / Linux (sudo terminal relaunch).
    """
    if is_admin():
        return True

    if IS_WINDOWS:
        is_frozen = getattr(sys, "frozen", False)
        if is_frozen:
            executable = sys.executable
            params = " ".join([f'"{arg}"' for arg in sys.argv[1:]])
        else:
            executable = sys.executable
            script = os.path.abspath(sys.argv[0])
            params = f'"{script}" ' + " ".join([f'"{arg}"' for arg in sys.argv[1:]])

        try:
            ret = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", executable, params, None, 1
            )
            if ret > 32:
                sys.exit(0)
            else:
                return False
        except Exception:
            return False

    elif IS_MACOS or IS_LINUX:
        try:
            is_frozen = getattr(sys, "frozen", False)
            if is_frozen:
                args = ["sudo", sys.executable] + sys.argv[1:]
            else:
                args = ["sudo", sys.executable] + sys.argv
            os.execvp("sudo", args)
            return True
        except Exception:
            return False

    return False


def get_active_route_local_ip() -> Optional[str]:
    """
    Blazingly fast (0.5ms) native socket probe to find the local IP address
    currently bound to the active internet default gateway.
    Platform-independent (Windows, macOS, Linux).
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Does not send actual packets over wire, just queries kernel routing table
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
        return local_ip
    except Exception:
        return None


def get_all_adapters_and_config() -> Tuple[List[Dict[str, str]], Optional[str], Dict[str, Dict[str, any]]]:
    """
    Performs a single-pass, high-speed query to retrieve all network adapters,
    current DNS settings, and automatically identifies the primary active adapter.
    Cross-platform support for Windows (netsh), macOS (networksetup), and Linux (NetworkManager).
    """
    if IS_MACOS:
        return _get_macos_adapters_and_config()
    elif IS_LINUX:
        return _get_linux_adapters_and_config()
    return _get_windows_adapters_and_config()


def _get_linux_adapters_and_config() -> Tuple[List[Dict[str, str]], Optional[str], Dict[str, Dict[str, any]]]:
    """Linux implementation of adapter discovery and DNS inspection using NetworkManager (nmcli) and resolvectl."""
    adapters = []
    dns_configs = {}
    primary_name = None
    local_active_ip = get_active_route_local_ip()

    if not shutil.which("nmcli"):
        return adapters, primary_name, dns_configs

    try:
        # 1. Parse network devices and their IP / DNS properties
        devices: Dict[str, Dict[str, any]] = {}
        dev_res = subprocess.run(["nmcli", "dev", "show"], capture_output=True, text=True)
        current_dev = None
        if dev_res.returncode == 0:
            for line in dev_res.stdout.splitlines():
                line_str = line.strip()
                if not line_str or ":" not in line_str:
                    continue
                key, val = line_str.split(":", 1)
                key, val = key.strip(), val.strip()
                if key == "GENERAL.DEVICE":
                    current_dev = val
                    devices[current_dev] = {
                        "type": "",
                        "state": "",
                        "connection": "",
                        "ips": [],
                        "gateways": [],
                        "dns": [],
                        "dhcp_dns": [],
                    }
                elif current_dev:
                    d = devices[current_dev]
                    if key == "GENERAL.TYPE":
                        d["type"] = val
                    elif key == "GENERAL.STATE":
                        d["state"] = val
                    elif key == "GENERAL.CONNECTION":
                        d["connection"] = val if val != "--" else ""
                    elif key.startswith("IP4.ADDRESS"):
                        ip = val.split("/")[0].strip()
                        if IP_PATTERN.match(ip) and not ip.startswith("0.") and not ip.startswith("169.254."):
                            d["ips"].append(ip)
                    elif key == "IP4.GATEWAY":
                        if val != "--" and IP_PATTERN.match(val) and not val.startswith("0.") and not val.startswith("255."):
                            d["gateways"].append(val)
                    elif key.startswith("IP4.DNS"):
                        if IP_PATTERN.match(val) and not val.startswith("0.") and not val.startswith("255."):
                            d["dns"].append(val)
                    elif "domain_name_servers" in val:
                        for f in IP_PATTERN.findall(val):
                            if not f.startswith("0.") and not f.startswith("255.") and f not in d["dhcp_dns"]:
                                d["dhcp_dns"].append(f)

        # 2. Supplement device DNS from resolvectl if available
        if shutil.which("resolvectl"):
            try:
                resolv_res = subprocess.run(["resolvectl", "status"], capture_output=True, text=True)
                if resolv_res.returncode == 0:
                    curr_link_dev = None
                    for r_line in resolv_res.stdout.splitlines():
                        link_match = re.match(r"^Link\s+\d+\s+\(([^)]+)\)", r_line.strip())
                        if link_match:
                            curr_link_dev = link_match.group(1).strip()
                        elif curr_link_dev and curr_link_dev in devices:
                            if "DNS Servers:" in r_line or "Current DNS Server:" in r_line:
                                for ip in IP_PATTERN.findall(r_line):
                                    if (
                                        not ip.startswith("0.")
                                        and not ip.startswith("255.")
                                        and ip not in devices[curr_link_dev]["dns"]
                                    ):
                                        devices[curr_link_dev]["dns"].append(ip)
            except Exception:
                pass

        # 3. Parse NetworkManager connection profiles
        con_res = subprocess.run(
            ["nmcli", "-t", "-f", "UUID,NAME,DEVICE,TYPE,STATE,ACTIVE", "con", "show"],
            capture_output=True,
            text=True,
        )
        if con_res.returncode != 0:
            return adapters, primary_name, dns_configs

        ignored_types = {"loopback", "bridge", "bond", "team", "veth", "dummy"}
        ignored_dev_prefixes = ("lo", "docker", "br-", "veth")

        for line in con_res.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(":")
            if len(parts) < 6:
                continue
            uuid = parts[0]
            active_str = parts[-1].strip().lower()
            state_str_raw = parts[-2].strip().lower()
            c_type = parts[-3].strip().lower()
            c_device = parts[-4].strip()
            c_name = ":".join(parts[1:-4]).replace(r"\:", ":").strip()

            if c_type in ignored_types or any(c_device.startswith(p) for p in ignored_dev_prefixes):
                continue
            if c_type in ("tun", "tap") and active_str != "yes":
                continue

            is_connected = (active_str == "yes" or state_str_raw == "activated")
            state_str = "Connected" if is_connected else "Disconnected"

            if "wifi" in c_type or "802-11" in c_type:
                adapter_type = "Wireless"
            elif "vpn" in c_type or "wireguard" in c_type or "tun" in c_type:
                adapter_type = "VPN"
            else:
                adapter_type = "Dedicated"

            # Query static DNS settings of connection profile
            static_dns = []
            is_static = False
            prop_res = subprocess.run(
                ["nmcli", "-t", "-f", "ipv4.dns,ipv4.ignore-auto-dns", "connection", "show", uuid],
                capture_output=True,
                text=True,
            )
            if prop_res.returncode == 0:
                for p_line in prop_res.stdout.splitlines():
                    if p_line.startswith("ipv4.dns:"):
                        v = p_line.split(":", 1)[1].strip()
                        if v and v != "--":
                            for ip in IP_PATTERN.findall(v):
                                if ip not in static_dns and not ip.startswith("0.") and not ip.startswith("255."):
                                    static_dns.append(ip)
                    elif p_line.startswith("ipv4.ignore-auto-dns:"):
                        v = p_line.split(":", 1)[1].strip().lower()
                        if v in ("yes", "true", "1"):
                            is_static = True

            if static_dns:
                is_static = True

            iface_ips = []
            gateway_ips = []
            dhcp_dns = []
            dev_dns = []

            if c_device and c_device in devices:
                dev_info = devices[c_device]
                iface_ips = dev_info["ips"]
                gateway_ips = dev_info["gateways"]
                dhcp_dns = dev_info["dhcp_dns"]
                dev_dns = dev_info["dns"]

            dns_servers = static_dns if (is_static and static_dns) else (dhcp_dns if dhcp_dns else (dev_dns if dev_dns else static_dns))
            is_dhcp = not is_static
            is_router_default = (not dns_servers) or (
                not is_static and len(dns_servers) == 1 and (
                    dns_servers[0] in gateway_ips
                    or dns_servers[0].startswith("192.168.")
                    or dns_servers[0].startswith("10.")
                    or dns_servers[0].startswith("172.16.")
                )
            )

            dns_configs[c_name] = {
                "servers": dns_servers,
                "static_servers": static_dns,
                "dhcp_servers": dhcp_dns,
                "is_static": is_static,
                "is_dhcp": is_dhcp,
                "is_router_default": is_router_default,
                "ips": iface_ips,
                "gateways": gateway_ips,
            }

            adapters.append({
                "name": c_name,
                "admin_state": "Enabled",
                "state": state_str,
                "type": adapter_type,
            })

            if local_active_ip and local_active_ip in iface_ips:
                if not primary_name or adapter_type != "VPN":
                    primary_name = c_name

        # Fallback for primary adapter
        if not primary_name and adapters:
            for a in adapters:
                if a.get("state") == "Connected" and a.get("type") in ("Wireless", "Dedicated"):
                    primary_name = a["name"]
                    break
            if not primary_name:
                for a in adapters:
                    if a.get("state") == "Connected":
                        primary_name = a["name"]
                        break
            if not primary_name:
                for a in adapters:
                    if a.get("type") in ("Wireless", "Dedicated"):
                        primary_name = a["name"]
                        break
            if not primary_name:
                primary_name = adapters[0]["name"]

    except Exception:
        pass

    return adapters, primary_name, dns_configs


def _get_macos_adapters_and_config() -> Tuple[List[Dict[str, str]], Optional[str], Dict[str, Dict[str, any]]]:
    """macOS implementation of adapter discovery and DNS inspection using networksetup."""
    adapters = []
    dns_configs = {}
    primary_name = None
    local_active_ip = get_active_route_local_ip()

    try:
        # 1. List all network services (e.g. Wi-Fi, Ethernet, iPhone USB, Thunderbolt Bridge)
        res = subprocess.run(
            ["networksetup", "-listallnetworkservices"],
            capture_output=True,
            text=True,
            check=True,
        )
        service_names = []
        for line in res.stdout.splitlines():
            line = line.strip()
            # Asterisk prefix indicates disabled service
            if line and not line.startswith("*") and "An asterisk" not in line:
                service_names.append(line)

        for s_name in service_names:
            iface_ips = []
            gateway_ips = []
            is_connected = False

            # Query service info (IP, Subnet, Router)
            info_res = subprocess.run(
                ["networksetup", "-getinfo", s_name],
                capture_output=True,
                text=True,
            )
            for line in info_res.stdout.splitlines():
                if "IP address:" in line:
                    found = IP_PATTERN.findall(line)
                    if found and not found[0].startswith("0.") and not found[0].startswith("169.254."):
                        iface_ips.extend(found)
                        is_connected = True
                elif "Router:" in line:
                    found = IP_PATTERN.findall(line)
                    if found and not found[0].startswith("0."):
                        gateway_ips.extend(found)

            # Query configured DNS servers
            dns_res = subprocess.run(
                ["networksetup", "-getdnsservers", s_name],
                capture_output=True,
                text=True,
            )
            dns_out = dns_res.stdout.strip()
            static_dns = []
            if "There aren't any DNS Servers" not in dns_out and dns_out:
                for line in dns_out.splitlines():
                    found = IP_PATTERN.findall(line)
                    for ip in found:
                        if ip not in static_dns and not ip.startswith("0."):
                            static_dns.append(ip)

            is_static = bool(static_dns)
            is_dhcp = not is_static
            is_router_default = (not static_dns) or (
                len(static_dns) == 1 and (
                    static_dns[0] in gateway_ips
                    or static_dns[0].startswith("192.168.")
                    or static_dns[0].startswith("10.")
                )
            )

            dns_configs[s_name] = {
                "servers": static_dns,
                "static_servers": static_dns,
                "dhcp_servers": [],
                "is_static": is_static,
                "is_dhcp": is_dhcp,
                "is_router_default": is_router_default,
                "ips": iface_ips,
                "gateways": gateway_ips,
            }

            state_str = "Connected" if is_connected else "Disconnected"
            adapters.append({
                "name": s_name,
                "admin_state": "Enabled",
                "state": state_str,
                "type": "Wireless" if "wi-fi" in s_name.lower() or "airport" in s_name.lower() else "Dedicated",
            })

            if local_active_ip and local_active_ip in iface_ips:
                primary_name = s_name

        # Fallback for primary adapter
        if not primary_name and adapters:
            for a in adapters:
                if a.get("state") == "Connected":
                    primary_name = a["name"]
                    break
            if not primary_name:
                for a in adapters:
                    if "wi-fi" in a["name"].lower() or "ethernet" in a["name"].lower():
                        primary_name = a["name"]
                        break
            if not primary_name and adapters:
                primary_name = adapters[0]["name"]

    except Exception:
        pass

    return adapters, primary_name, dns_configs


def _get_windows_adapters_and_config() -> Tuple[List[Dict[str, str]], Optional[str], Dict[str, Dict[str, any]]]:
    """Windows implementation of adapter discovery and DNS inspection using netsh."""
    adapters = []
    dns_configs = {}
    primary_name = None
    local_active_ip = get_active_route_local_ip()

    try:
        result = subprocess.run(
            ["netsh", "interface", "ipv4", "show", "config"],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        output = result.stdout

        sections = re.split(r'Configuration for interface "([^"]+)"', output)
        if len(sections) > 1:
            for i in range(1, len(sections), 2):
                iface_name = sections[i].strip()
                iface_body = sections[i + 1]

                ip_lines = [l for l in iface_body.splitlines() if "IP Address" in l or "IPv4 Address" in l]
                iface_ips = []
                for l in ip_lines:
                    found = IP_PATTERN.findall(l)
                    iface_ips.extend(found)

                gateway_lines = [l for l in iface_body.splitlines() if "Default Gateway" in l]
                gateway_ips = []
                for l in gateway_lines:
                    found = IP_PATTERN.findall(l)
                    for g in found:
                        if not g.startswith("0.") and not g.startswith("255."):
                            gateway_ips.append(g)

                static_dns = []
                dhcp_dns = []
                current_mode = None

                for line in iface_body.splitlines():
                    if "Statically Configured DNS Servers:" in line:
                        current_mode = "static"
                        found = IP_PATTERN.findall(line)
                        for ip in found:
                            if ip not in static_dns and not ip.startswith("0.") and not ip.startswith("255."):
                                static_dns.append(ip)
                        continue
                    elif "DNS servers configured through DHCP:" in line:
                        current_mode = "dhcp"
                        found = IP_PATTERN.findall(line)
                        for ip in found:
                            if ip not in dhcp_dns and not ip.startswith("0.") and not ip.startswith("255."):
                                dhcp_dns.append(ip)
                        continue

                    if current_mode:
                        if ":" in line and not line.strip().startswith("Register"):
                            current_mode = None
                        else:
                            found = IP_PATTERN.findall(line)
                            for ip in found:
                                if not ip.startswith("0.") and not ip.startswith("255."):
                                    if current_mode == "static" and ip not in static_dns:
                                        static_dns.append(ip)
                                    elif current_mode == "dhcp" and ip not in dhcp_dns:
                                        dhcp_dns.append(ip)

                dns_servers = static_dns if static_dns else dhcp_dns
                is_static = bool(static_dns)
                is_dhcp = not is_static
                is_router_default = (not dns_servers) or (
                    not is_static and len(dns_servers) == 1 and (
                        dns_servers[0] in gateway_ips or dns_servers[0].startswith("192.168.") or dns_servers[0].startswith("10.")
                    )
                )

                dns_configs[iface_name] = {
                    "servers": dns_servers,
                    "static_servers": static_dns,
                    "dhcp_servers": dhcp_dns,
                    "is_static": is_static,
                    "is_dhcp": is_dhcp,
                    "is_router_default": is_router_default,
                    "ips": iface_ips,
                    "gateways": gateway_ips,
                }

                if local_active_ip and local_active_ip in iface_ips:
                    primary_name = iface_name

        iface_show = subprocess.run(
            ["netsh", "interface", "show", "interface"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        lines = iface_show.stdout.splitlines()
        start_idx = 0
        for idx, l in enumerate(lines):
            if "---" in l:
                start_idx = idx + 1
                break

        for l in lines[start_idx:]:
            l = l.strip()
            if not l:
                continue
            parts = l.split()
            if len(parts) >= 4:
                admin_state = parts[0]
                state = parts[1]
                iface_type = parts[2]
                name = " ".join(parts[3:])
                adapters.append(
                    {
                        "name": name,
                        "admin_state": admin_state,
                        "state": state,
                        "type": iface_type,
                    }
                )

        if not primary_name and adapters:
            for a in adapters:
                if a.get("state", "").lower() == "connected":
                    primary_name = a["name"]
                    break
            if not primary_name:
                primary_name = adapters[0]["name"]

    except Exception:
        pass

    return adapters, primary_name, dns_configs


def get_network_adapters() -> List[Dict[str, str]]:
    """Retrieves list of network adapters."""
    adapters, _, _ = get_all_adapters_and_config()
    return adapters


def get_primary_adapter(adapters: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
    """Retrieves primary active adapter name."""
    _, primary, _ = get_all_adapters_and_config()
    return primary


def get_current_dns(adapter_name: str) -> Dict[str, any]:
    """
    Retrieves currently configured DNS servers for the specified adapter.
    """
    _, _, dns_configs = get_all_adapters_and_config()
    if adapter_name in dns_configs:
        return dns_configs[adapter_name]

    if IS_MACOS:
        try:
            res = subprocess.run(
                ["networksetup", "-getdnsservers", adapter_name],
                capture_output=True,
                text=True,
            )
            out = res.stdout.strip()
            if "There aren't any DNS Servers" in out or not out:
                return {"servers": [], "is_static": False, "is_dhcp": True, "is_router_default": True}
            servers = IP_PATTERN.findall(out)
            return {
                "servers": servers,
                "is_static": bool(servers),
                "is_dhcp": not bool(servers),
                "is_router_default": not bool(servers),
            }
        except Exception:
            return {"servers": [], "is_static": False, "is_dhcp": True, "is_router_default": True}

    if IS_LINUX:
        dns_info = {"servers": [], "is_static": False, "is_dhcp": True, "is_router_default": True}
        try:
            if not shutil.which("nmcli"):
                return dns_info

            res = subprocess.run(
                ["nmcli", "-t", "-f", "ipv4.dns,ipv4.ignore-auto-dns,GENERAL.DEVICES", "connection", "show", adapter_name],
                capture_output=True,
                text=True,
            )
            static_dns = []
            is_static = False
            device_name = None

            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if line.startswith("ipv4.dns:"):
                        val = line.split(":", 1)[1].strip()
                        if val and val != "--":
                            for ip in IP_PATTERN.findall(val):
                                if ip not in static_dns and not ip.startswith("0.") and not ip.startswith("255."):
                                    static_dns.append(ip)
                    elif line.startswith("ipv4.ignore-auto-dns:"):
                        val = line.split(":", 1)[1].strip().lower()
                        if val in ("yes", "true", "1"):
                            is_static = True
                    elif line.startswith("GENERAL.DEVICES:"):
                        val = line.split(":", 1)[1].strip()
                        if val and val != "--":
                            device_name = val

            if static_dns:
                is_static = True

            dhcp_dns = []
            gateways = []
            if device_name:
                dev_res = subprocess.run(
                    ["nmcli", "-f", "IP4.GATEWAY,IP4.DNS,DHCP4", "dev", "show", device_name],
                    capture_output=True,
                    text=True,
                )
                if dev_res.returncode == 0:
                    for line in dev_res.stdout.splitlines():
                        if "IP4.GATEWAY:" in line:
                            for g in IP_PATTERN.findall(line):
                                if not g.startswith("0.") and not g.startswith("255."):
                                    gateways.append(g)
                        elif "IP4.DNS" in line or "domain_name_servers" in line:
                            for ip in IP_PATTERN.findall(line):
                                if not ip.startswith("0.") and not ip.startswith("255.") and ip not in dhcp_dns:
                                    dhcp_dns.append(ip)

            servers = static_dns if (is_static and static_dns) else (dhcp_dns if dhcp_dns else static_dns)
            is_router_default = (not servers) or (
                not is_static and len(servers) == 1 and (
                    servers[0] in gateways
                    or servers[0].startswith("192.168.")
                    or servers[0].startswith("10.")
                    or servers[0].startswith("172.16.")
                )
            )

            dns_info["servers"] = servers
            dns_info["is_static"] = is_static
            dns_info["is_dhcp"] = not is_static
            dns_info["is_router_default"] = is_router_default
        except Exception:
            pass
        return dns_info

    # Windows fallback
    dns_info = {"servers": [], "is_static": False, "is_dhcp": True, "is_router_default": True}
    try:
        res = subprocess.run(
            ["netsh", "interface", "ipv4", "show", "dnsservers", f"name={adapter_name}"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        output = res.stdout
        is_static = "Statically Configured DNS Servers" in output
        servers = []
        for line in output.splitlines():
            found = IP_PATTERN.findall(line)
            for ip in found:
                if not ip.startswith("0.") and not ip.startswith("255.") and ip not in servers:
                    servers.append(ip)

        dns_info["servers"] = servers
        dns_info["is_static"] = is_static
        dns_info["is_dhcp"] = not is_static
        dns_info["is_router_default"] = not is_static and (
            len(servers) == 0 or (len(servers) == 1 and (servers[0].startswith("192.168.") or servers[0].startswith("10.")))
        )
    except Exception:
        pass

    return dns_info


def has_ipv6_enabled(adapter_name: str) -> bool:
    """Checks if IPv6 is enabled and active on the adapter."""
    if IS_MACOS:
        try:
            res = subprocess.run(
                ["networksetup", "-getinfo", adapter_name],
                capture_output=True,
                text=True,
            )
            return "IPv6: Off" not in res.stdout
        except Exception:
            return True

    if IS_LINUX:
        try:
            if not shutil.which("nmcli"):
                return False
            res = subprocess.run(
                ["nmcli", "-t", "-f", "ipv6.method", "connection", "show", adapter_name],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                out = res.stdout.strip().lower()
                val = out.split(":", 1)[-1].strip() if ":" in out else out
                if val in ("disabled", "ignore"):
                    return False
                return True
            return True
        except Exception:
            return False

    try:
        res = subprocess.run(
            ["netsh", "interface", "ipv6", "show", "interface", f"name={adapter_name}"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        return res.returncode == 0
    except Exception:
        return False


def set_dns(
    adapter_name: str,
    dns1: str,
    dns2: Optional[str] = None,
    ipv6_1: Optional[str] = None,
    ipv6_2: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Configures static IPv4 and optional dual-stack IPv6 DNS servers for an adapter,
    then automatically flushes the DNS cache.
    Works seamlessly on Windows, macOS, and Linux.
    """
    if IS_MACOS:
        try:
            cmd = ["networksetup", "-setdnsservers", adapter_name, dns1]
            if dns2 and dns2.strip():
                cmd.append(dns2.strip())
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                return False, f"Failed to set macOS DNS: {res.stderr or res.stdout}"

            if ipv6_1 and ipv6_1.strip():
                cmd_v6 = ["networksetup", "-setv6dnsservers", adapter_name, ipv6_1.strip()]
                if ipv6_2 and ipv6_2.strip():
                    cmd_v6.append(ipv6_2.strip())
                subprocess.run(cmd_v6, capture_output=True, text=True)

            flush_dns_cache()
            return True, f"Successfully set DNS to {dns1}" + (f", {dns2}" if dns2 else "")
        except Exception as e:
            return False, str(e)

    if IS_LINUX:
        try:
            if not shutil.which("nmcli"):
                return False, "NetworkManager (nmcli) is required on Linux."

            dns_str = f"{dns1.strip()} {dns2.strip()}" if (dns2 and dns2.strip()) else dns1.strip()
            res = _run_nmcli(["con", "mod", adapter_name, "ipv4.dns", dns_str, "ipv4.ignore-auto-dns", "yes"])
            if res.returncode != 0:
                return False, f"Failed to set Linux DNS: {res.stderr or res.stdout}"

            if ipv6_1 and ipv6_1.strip() and has_ipv6_enabled(adapter_name):
                set_dns_v6(adapter_name, ipv6_1, ipv6_2)

            _run_nmcli(["con", "up", adapter_name], timeout=5)
            flush_dns_cache()
            return True, f"Successfully set DNS to {dns1}" + (f", {dns2}" if dns2 else "")
        except Exception as e:
            return False, str(e)

    # Windows implementation
    try:
        cmd_primary = [
            "netsh",
            "interface",
            "ipv4",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=static",
            f"address={dns1}",
            "register=primary",
            "validate=no",
        ]
        res1 = subprocess.run(
            cmd_primary,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        if res1.returncode != 0:
            return False, f"Failed to set primary DNS: {res1.stderr or res1.stdout}"

        if dns2 and dns2.strip():
            cmd_secondary = [
                "netsh",
                "interface",
                "ipv4",
                "add",
                "dnsservers",
                f"name={adapter_name}",
                f"address={dns2}",
                "index=2",
                "validate=no",
            ]
            res2 = subprocess.run(
                cmd_secondary,
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
            )
            if res2.returncode != 0:
                return False, f"Primary DNS set, but failed to set secondary DNS: {res2.stderr or res2.stdout}"

        # Dual-stack IPv6 configuration if available
        if ipv6_1 and has_ipv6_enabled(adapter_name):
            set_dns_v6(adapter_name, ipv6_1, ipv6_2)

        flush_dns_cache()
        return True, f"Successfully set DNS to {dns1}" + (f", {dns2}" if dns2 else "")
    except Exception as e:
        return False, str(e)


def set_dns_v6(adapter_name: str, ipv6_1: str, ipv6_2: Optional[str] = None) -> Tuple[bool, str]:
    """Configures static IPv6 DNS servers for an adapter."""
    if IS_MACOS:
        try:
            cmd = ["networksetup", "-setv6dnsservers", adapter_name, ipv6_1]
            if ipv6_2 and ipv6_2.strip():
                cmd.append(ipv6_2.strip())
            res = subprocess.run(cmd, capture_output=True, text=True)
            return res.returncode == 0, res.stderr or res.stdout
        except Exception as e:
            return False, str(e)

    if IS_LINUX:
        try:
            if not shutil.which("nmcli"):
                return False, "NetworkManager (nmcli) is required on Linux."

            v6_str = f"{ipv6_1.strip()} {ipv6_2.strip()}" if (ipv6_2 and ipv6_2.strip()) else ipv6_1.strip()
            res = _run_nmcli(["con", "mod", adapter_name, "ipv6.dns", v6_str, "ipv6.ignore-auto-dns", "yes"])
            if res.returncode != 0:
                return False, res.stderr or res.stdout

            _run_nmcli(["con", "up", adapter_name], timeout=5)
            return True, "IPv6 DNS configured successfully."
        except Exception as e:
            return False, str(e)

    try:
        cmd_v6_primary = [
            "netsh",
            "interface",
            "ipv6",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=static",
            f"address={ipv6_1}",
            "register=primary",
            "validate=no",
        ]
        res1 = subprocess.run(
            cmd_v6_primary,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        if res1.returncode != 0:
            return False, res1.stderr or res1.stdout

        if ipv6_2 and ipv6_2.strip():
            cmd_v6_sec = [
                "netsh",
                "interface",
                "ipv6",
                "add",
                "dnsservers",
                f"name={adapter_name}",
                f"address={ipv6_2}",
                "index=2",
                "validate=no",
            ]
            subprocess.run(
                cmd_v6_sec,
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
            )
        return True, "IPv6 DNS configured successfully."
    except Exception as e:
        return False, str(e)


def clear_dns(adapter_name: str) -> Tuple[bool, str]:
    """
    Resets both IPv4 and IPv6 DNS configurations on the adapter back to automatic (DHCP),
    then flushes the DNS cache.
    Works on Windows, macOS, and Linux.
    """
    if IS_MACOS:
        try:
            subprocess.run(["networksetup", "-setdnsservers", adapter_name, "empty"], capture_output=True, text=True)
            subprocess.run(["networksetup", "-setv6dnsservers", adapter_name, "empty"], capture_output=True, text=True)
            flush_dns_cache()
            return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."
        except Exception as e:
            return False, str(e)

    if IS_LINUX:
        try:
            if not shutil.which("nmcli"):
                return False, "NetworkManager (nmcli) is required on Linux."

            res = _run_nmcli(["con", "mod", adapter_name, "ipv4.dns", "", "ipv4.ignore-auto-dns", "no"])
            if res.returncode != 0:
                return False, f"Failed to reset DNS: {res.stderr or res.stdout}"

            clear_dns_v6(adapter_name)
            _run_nmcli(["con", "up", adapter_name], timeout=5)
            flush_dns_cache()
            return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."
        except Exception as e:
            return False, str(e)

    try:
        cmd = [
            "netsh",
            "interface",
            "ipv4",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=dhcp",
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        if res.returncode != 0:
            return False, f"Failed to reset DNS: {res.stderr or res.stdout}"

        clear_dns_v6(adapter_name)
        flush_dns_cache()
        return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."
    except Exception as e:
        return False, str(e)


def clear_dns_v6(adapter_name: str) -> Tuple[bool, str]:
    """Resets IPv6 DNS configuration to automatic DHCP."""
    if IS_MACOS:
        try:
            subprocess.run(["networksetup", "-setv6dnsservers", adapter_name, "empty"], capture_output=True, text=True)
            return True, "IPv6 DNS reset to DHCP."
        except Exception as e:
            return False, str(e)

    if IS_LINUX:
        try:
            if not shutil.which("nmcli"):
                return False, "NetworkManager (nmcli) is required on Linux."

            res = _run_nmcli(["con", "mod", adapter_name, "ipv6.dns", "", "ipv6.ignore-auto-dns", "no"])
            if res.returncode != 0:
                return False, res.stderr or res.stdout
            return True, "IPv6 DNS reset to DHCP."
        except Exception as e:
            return False, str(e)

    try:
        cmd = [
            "netsh",
            "interface",
            "ipv6",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=dhcp",
        ]
        subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,
        )
        return True, "IPv6 DNS reset to DHCP."
    except Exception as e:
        return False, str(e)


def flush_dns_cache() -> Tuple[bool, str]:
    """
    Flushes local DNS resolver caches:
    - Windows: native Win32 C API (DnsFlushResolverCache) in 0.1ms (fallback to ipconfig /flushdns).
    - macOS: dscacheutil -flushcache and killall -HUP mDNSResponder.
    - Linux: resolvectl flush-caches / systemd-resolve --flush-caches.
    """
    if IS_WINDOWS:
        try:
            ret = ctypes.windll.dnsapi.DnsFlushResolverCache()
            if ret != 0:
                return True, "DNS resolver cache flushed successfully."
        except Exception:
            pass

        try:
            res = subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0:
                return True, "DNS resolver cache flushed successfully."
            return False, res.stderr or res.stdout
        except Exception as e:
            return False, str(e)

    elif IS_MACOS:
        try:
            subprocess.run(["dscacheutil", "-flushcache"], capture_output=True, check=False)
            subprocess.run(["killall", "-HUP", "mDNSResponder"], capture_output=True, check=False)
            return True, "macOS DNS resolver cache flushed successfully."
        except Exception as e:
            return False, str(e)

    elif IS_LINUX:
        try:
            if shutil.which("resolvectl"):
                subprocess.run(["resolvectl", "flush-caches"], capture_output=True, check=False)
                return True, "Linux DNS resolver cache flushed successfully."
            elif shutil.which("systemd-resolve"):
                subprocess.run(["systemd-resolve", "--flush-caches"], capture_output=True, check=False)
                return True, "Linux DNS resolver cache flushed successfully."
            return True, "DNS flush requested."
        except Exception as e:
            return False, str(e)

    return True, "DNS cache flush completed."
