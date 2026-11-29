"""
DNS Changer Pro - Windows Network Backend
Manages network adapters, IPv4/IPv6 DNS, native Windows 11 DoH,
and cache flushing using netsh and Win32 APIs. Locale-resilient and encoding-safe.
"""

import ctypes
import ipaddress
import re
import socket
from typing import Any, Dict, List, Optional, Tuple

from core.backends.base import DNSBackend
from core.models import is_valid_ipv4, is_valid_ipv6
from core.storage import identify_dns_provider

IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def _extract_ipv6_tokens(text: str) -> List[str]:
    """Extracts valid IPv6 addresses from text using stdlib ipaddress."""
    valid_ips = []
    # Match potential hexadecimal IPv6 candidates (with colons)
    candidates = re.findall(r"(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}", text)
    for c in candidates:
        candidate = c.strip(":")
        if not candidate:
            continue
        # Also test with brackets stripped if any
        candidate = candidate.strip("[]")
        try:
            addr = ipaddress.IPv6Address(candidate)
            # Filter out unspecified and loopback
            if not addr.is_unspecified and not addr.is_loopback:
                ip_str = str(addr)
                if ip_str not in valid_ips:
                    valid_ips.append(ip_str)
        except ValueError:
            continue
    return valid_ips


class WindowsDNSBackend(DNSBackend):
    """Windows backend using netsh and Win32 dnsapi."""

    def get_all_adapters_and_config(
        self,
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
        """
        Discovers all network adapters, their IPv4/IPv6 DNS settings, and identifies primary adapter.
        Uses 2+ space regex parsing to remain completely resilient to localized Windows output.
        """
        adapters: List[Dict[str, Any]] = []
        dns_configs: Dict[str, Dict[str, Any]] = {}
        primary_name: Optional[str] = None

        # 1. Probe active internet route local IP
        local_active_ip = None
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                local_active_ip = s.getsockname()[0]
        except Exception:
            pass

        # 2. Parse IPv4 interface configuration via netsh
        res_v4 = self._run_cmd(["netsh", "interface", "ipv4", "show", "config"])
        if res_v4.returncode == 0:
            sections = re.split(r'Configuration for interface "([^"]+)"', res_v4.stdout)
            if len(sections) > 1:
                for i in range(1, len(sections), 2):
                    iface_name = sections[i].strip()
                    iface_body = sections[i + 1]

                    iface_ips = []
                    for line in iface_body.splitlines():
                        if "IP Address" in line or "IPv4 Address" in line or "IP-Adresse" in line or "Adresse IP" in line:
                            for ip in IPV4_PATTERN.findall(line):
                                if not ip.startswith("0.") and not ip.startswith("169.254.") and ip not in iface_ips:
                                    iface_ips.append(ip)

                    gateway_ips = []
                    for line in iface_body.splitlines():
                        if "Default Gateway" in line or "Standardgateway" in line or "Passerelle par défaut" in line:
                            for g in IPV4_PATTERN.findall(line):
                                if not g.startswith("0.") and not g.startswith("255.") and g not in gateway_ips:
                                    gateway_ips.append(g)

                    static_dns: List[str] = []
                    dhcp_dns: List[str] = []
                    current_mode: Optional[str] = None

                    for line in iface_body.splitlines():
                        lower_line = line.lower()
                        if "statically configured" in lower_line or "statisch konfigurierte" in lower_line:
                            current_mode = "static"
                            for ip in IPV4_PATTERN.findall(line):
                                if ip not in static_dns and not ip.startswith("0.") and not ip.startswith("255."):
                                    static_dns.append(ip)
                            continue
                        elif "dhcp" in lower_line and ("dns" in lower_line or "server" in lower_line):
                            current_mode = "dhcp"
                            for ip in IPV4_PATTERN.findall(line):
                                if ip not in dhcp_dns and not ip.startswith("0.") and not ip.startswith("255."):
                                    dhcp_dns.append(ip)
                            continue

                        if current_mode:
                            if ":" in line and not line.strip().startswith("Register"):
                                current_mode = None
                            else:
                                for ip in IPV4_PATTERN.findall(line):
                                    if not ip.startswith("0.") and not ip.startswith("255."):
                                        if current_mode == "static" and ip not in static_dns:
                                            static_dns.append(ip)
                                        elif current_mode == "dhcp" and ip not in dhcp_dns:
                                            dhcp_dns.append(ip)

                    dns_servers = static_dns if static_dns else dhcp_dns
                    is_static = bool(static_dns)
                    is_dhcp = not is_static

                    # CRITICAL Domain Rule: Never classify static or known provider IPs as router default!
                    is_router_default = False
                    if not is_static:
                        if not dns_servers:
                            is_router_default = True
                        elif all(s in gateway_ips for s in dns_servers):
                            is_router_default = True
                        elif len(dns_servers) == 1 and (dns_servers[0].startswith("192.168.") or dns_servers[0] in gateway_ips):
                            if not identify_dns_provider(dns_servers):
                                is_router_default = True

                    dns_configs[iface_name] = {
                        "servers": dns_servers,
                        "static_servers": static_dns,
                        "dhcp_servers": dhcp_dns,
                        "ipv6_servers": [],
                        "static_ipv6_servers": [],
                        "is_static": is_static,
                        "is_dhcp": is_dhcp,
                        "is_router_default": is_router_default,
                        "ips": iface_ips,
                        "gateways": gateway_ips,
                    }

                    if local_active_ip and local_active_ip in iface_ips:
                        primary_name = iface_name

        # 3. Parse IPv6 DNS servers via netsh interface ipv6 show dnsservers
        res_v6 = self._run_cmd(["netsh", "interface", "ipv6", "show", "dnsservers"])
        if res_v6.returncode == 0:
            sections_v6 = re.split(r'Configuration for interface "([^"]+)"', res_v6.stdout)
            if len(sections_v6) > 1:
                for i in range(1, len(sections_v6), 2):
                    iface_name = sections_v6[i].strip()
                    iface_body = sections_v6[i + 1]

                    static_v6: List[str] = []
                    dhcp_v6: List[str] = []
                    mode_v6: Optional[str] = None

                    for line in iface_body.splitlines():
                        lower_line = line.lower()
                        if "statically configured" in lower_line or "statisch konfigurierte" in lower_line:
                            mode_v6 = "static"
                            for ip in _extract_ipv6_tokens(line):
                                if ip not in static_v6:
                                    static_v6.append(ip)
                            continue
                        elif "dhcp" in lower_line or "router advertisement" in lower_line or "ra" in lower_line:
                            mode_v6 = "dhcp"
                            for ip in _extract_ipv6_tokens(line):
                                if ip not in dhcp_v6:
                                    dhcp_v6.append(ip)
                            continue

                        if mode_v6:
                            if ":" in line and ("interface" in lower_line or "register" in lower_line):
                                mode_v6 = None
                            else:
                                for ip in _extract_ipv6_tokens(line):
                                    if mode_v6 == "static" and ip not in static_v6:
                                        static_v6.append(ip)
                                    elif mode_v6 == "dhcp" and ip not in dhcp_v6:
                                        dhcp_v6.append(ip)

                    all_v6 = static_v6 if static_v6 else dhcp_v6
                    if iface_name in dns_configs:
                        dns_configs[iface_name]["ipv6_servers"] = all_v6
                        dns_configs[iface_name]["static_ipv6_servers"] = static_v6

        # 4. Discover interfaces using 2+ whitespace splitting for multi-word localized states
        res_show = self._run_cmd(["netsh", "interface", "show", "interface"])
        if res_show.returncode == 0:
            lines = res_show.stdout.splitlines()
            start_idx = 0
            for idx, line in enumerate(lines):
                if "---" in line:
                    start_idx = idx + 1
                    break

            for line in lines[start_idx:]:
                line = line.strip()
                if not line:
                    continue
                # Split on 2 or more consecutive spaces to preserve multi-word fields
                parts = re.split(r"\s{2,}", line)
                if len(parts) >= 4:
                    admin_state = parts[0].strip()
                    state_raw = parts[1].strip()
                    iface_type = parts[2].strip()
                    name = parts[3].strip()

                    # Normalize connection state
                    lower_state = state_raw.lower()
                    disconnected_keywords = ("disconnected", "not connected", "nicht verbunden", "déconnecté", "отключено")
                    connected_keywords = ("connected", "verbunden", "connecté", "подключено")

                    if any(dk in lower_state for dk in disconnected_keywords):
                        is_conn = False
                    else:
                        is_conn = any(ck in lower_state for ck in connected_keywords)

                    # Also if adapter has an active IPv4 in dns_configs, treat as Connected
                    if not is_conn and name in dns_configs and dns_configs[name]["ips"]:
                        is_conn = True

                    state = "Connected" if is_conn else "Disconnected"

                    # Normalize adapter type
                    type_lower = iface_type.lower()
                    norm_type = "Wireless" if "wireless" in type_lower or "wi-fi" in type_lower or "drahtlos" in type_lower else ("VPN" if "vpn" in type_lower or "wireguard" in type_lower or "tap" in type_lower else "Dedicated")

                    adapters.append({
                        "name": name,
                        "admin_state": admin_state,
                        "state": state,
                        "type": norm_type,
                    })

        # 5. Determine primary adapter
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
                primary_name = adapters[0]["name"]

        return adapters, primary_name, dns_configs

    def get_current_dns(self, adapter_name: str) -> Dict[str, Any]:
        """Queries DNS configuration for a single adapter."""
        _, _, dns_configs = self.get_all_adapters_and_config()
        if adapter_name in dns_configs:
            return dns_configs[adapter_name]

        # Fallback direct netsh query
        dns_info: Dict[str, Any] = {
            "servers": [],
            "static_servers": [],
            "dhcp_servers": [],
            "ipv6_servers": [],
            "static_ipv6_servers": [],
            "is_static": False,
            "is_dhcp": True,
            "is_router_default": True,
            "ips": [],
            "gateways": [],
        }
        res = self._run_cmd(["netsh", "interface", "ipv4", "show", "dnsservers", f"name={adapter_name}"])
        if res.returncode == 0:
            out = res.stdout
            is_static = "statically configured" in out.lower() or "statisch" in out.lower()
            servers = []
            for ip in IPV4_PATTERN.findall(out):
                if not ip.startswith("0.") and not ip.startswith("255.") and ip not in servers:
                    servers.append(ip)

            dns_info["servers"] = servers
            dns_info["is_static"] = is_static
            dns_info["is_dhcp"] = not is_static
            dns_info["is_router_default"] = not is_static and (len(servers) == 0 or (len(servers) == 1 and servers[0].startswith("192.168.")))

        # Also probe IPv6
        res_v6 = self._run_cmd(["netsh", "interface", "ipv6", "show", "dnsservers", f"name={adapter_name}"])
        if res_v6.returncode == 0:
            v6_servers = _extract_ipv6_tokens(res_v6.stdout)
            dns_info["ipv6_servers"] = v6_servers

        return dns_info

    def has_ipv6_enabled(self, adapter_name: str) -> bool:
        """Checks if IPv6 protocol is active on the adapter."""
        res = self._run_cmd(["netsh", "interface", "ipv6", "show", "interface", f"name={adapter_name}"])
        return res.returncode == 0

    def set_dns(
        self,
        adapter_name: str,
        dns1: str,
        dns2: Optional[str] = None,
        ipv6_1: Optional[str] = None,
        ipv6_2: Optional[str] = None,
        ipv6_mode: str = "dual_stack",
        doh_url: Optional[str] = None,
        dot_host: Optional[str] = None,
        enable_encrypted: bool = False,
        dry_run: bool = False,
    ) -> Tuple[bool, str]:
        """
        Sets primary & secondary IPv4 DNS, optional dual-stack IPv6 DNS,
        and configures Windows 11 native DoH encryption when requested.
        """
        # Validate inputs
        if not is_valid_ipv4(dns1):
            return False, f"Invalid primary IPv4 DNS address: {dns1}"
        if dns2 and not is_valid_ipv4(dns2):
            return False, f"Invalid secondary IPv4 DNS address: {dns2}"
        if ipv6_1 and not is_valid_ipv6(ipv6_1):
            return False, f"Invalid primary IPv6 DNS address: {ipv6_1}"
        if ipv6_2 and not is_valid_ipv6(ipv6_2):
            return False, f"Invalid secondary IPv6 DNS address: {ipv6_2}"

        # 1. Set static primary IPv4 DNS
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
        res1 = self._run_cmd(cmd_primary, dry_run=dry_run)
        if res1.returncode != 0:
            return False, f"Failed to set primary DNS: {res1.stderr or res1.stdout}"

        # 2. Add static secondary IPv4 DNS if provided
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
            res2 = self._run_cmd(cmd_secondary, dry_run=dry_run)
            if res2.returncode != 0:
                return False, f"Primary DNS set, but failed to set secondary DNS: {res2.stderr or res2.stdout}"

        warning_note = ""

        # 3. Handle IPv6 DNS configuration / leak prevention
        if ipv6_1 and ipv6_mode != "preserve" and self.has_ipv6_enabled(adapter_name):
            cmd_v6_p = [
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
            self._run_cmd(cmd_v6_p, dry_run=dry_run)
            if ipv6_2 and ipv6_2.strip():
                cmd_v6_s = [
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
                self._run_cmd(cmd_v6_s, dry_run=dry_run)
        elif not ipv6_1 and ipv6_mode == "clear_on_ipv4_only":
            # Clear IPv6 to prevent stale IPv6 leak overriding newly selected IPv4 provider
            cmd_v6_clear = [
                "netsh",
                "interface",
                "ipv6",
                "set",
                "dnsservers",
                f"name={adapter_name}",
                "source=dhcp",
            ]
            self._run_cmd(cmd_v6_clear, dry_run=dry_run)

        # 4. Windows 11 Native DoH Encryption (Feature #7)
        if enable_encrypted and doh_url:
            doh_cmd1 = [
                "netsh",
                "dns",
                "add",
                "encryption",
                f"server={dns1}",
                f"dohtemplate={doh_url}",
                "autoupgrade=yes",
                "udpfallback=no",
            ]
            doh_res1 = self._run_cmd(doh_cmd1, dry_run=dry_run)
            if doh_res1.returncode != 0:
                warning_note = " (Note: Windows 11 required for native netsh DoH encryption)."
            elif dns2:
                doh_cmd2 = [
                    "netsh",
                    "dns",
                    "add",
                    "encryption",
                    f"server={dns2}",
                    f"dohtemplate={doh_url}",
                    "autoupgrade=yes",
                    "udpfallback=no",
                ]
                self._run_cmd(doh_cmd2, dry_run=dry_run)

        # 5. Flush resolver cache
        self.flush_dns_cache(dry_run=dry_run)
        msg = f"Successfully set DNS to {dns1}" + (f", {dns2}" if dns2 else "") + warning_note
        return True, msg

    def clear_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets adapter IPv4 and IPv6 DNS to automatic (DHCP)."""
        cmd_v4 = [
            "netsh",
            "interface",
            "ipv4",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=dhcp",
        ]
        res_v4 = self._run_cmd(cmd_v4, dry_run=dry_run)
        if res_v4.returncode != 0:
            return False, f"Failed to reset IPv4 DNS: {res_v4.stderr or res_v4.stdout}"

        cmd_v6 = [
            "netsh",
            "interface",
            "ipv6",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=dhcp",
        ]
        self._run_cmd(cmd_v6, dry_run=dry_run)
        self.flush_dns_cache(dry_run=dry_run)
        return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."

    def flush_dns_cache(self, dry_run: bool = False) -> Tuple[bool, str]:
        """Flushes DNS cache via Win32 API with ipconfig /flushdns fallback."""
        if dry_run:
            return True, "[DRY-RUN] Flushed Windows DNS resolver cache."

        try:
            if hasattr(ctypes, "windll") and hasattr(ctypes.windll, "dnsapi"):
                ret = ctypes.windll.dnsapi.DnsFlushResolverCache()
                if ret != 0:
                    return True, "DNS resolver cache flushed successfully."
        except Exception:
            pass

        res = self._run_cmd(["ipconfig", "/flushdns"], dry_run=dry_run)
        if res.returncode == 0:
            return True, "DNS resolver cache flushed successfully."
        return False, res.stderr or res.stdout
