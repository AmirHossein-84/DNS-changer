"""
DNS Changer Pro - Linux Network Backend
Manages network adapters, IPv4/IPv6 DNS, and cache flushing via
NetworkManager (nmcli) with UUID-based batching and live device reapply.
Automatically falls back to systemd-resolved (resolvectl) when NetworkManager is inactive.
"""

import json
import os
import re
import shutil
import socket
import subprocess
from typing import Any, Dict, List, Optional, Tuple

from core.backends.base import DNSBackend
from core.models import is_valid_ip, is_valid_ipv4, is_valid_ipv6
from core.storage import identify_dns_provider

IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


class LinuxDNSBackend(DNSBackend):
    """Linux backend supporting NetworkManager and systemd-resolved."""

    def is_networkmanager_active(self) -> bool:
        """Checks whether nmcli is installed and NetworkManager is running."""
        if not shutil.which("nmcli"):
            return False
        res = self._run_cmd(["nmcli", "general", "status"], timeout=2.0)
        return res.returncode == 0

    def _run_nmcli(
        self,
        args: List[str],
        timeout: float = 10.0,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        """
        Executes an nmcli command. If authorization fails and not root,
        attempts non-interactive 'sudo -n' to avoid hanging on a hidden password prompt.
        """
        cmd = ["nmcli"] + args
        if dry_run:
            return self._run_cmd(cmd, timeout=timeout, dry_run=True)

        res = self._run_cmd(cmd, timeout=timeout)
        if res.returncode == 0:
            return res

        err = (res.stderr or "").lower()
        perm_keywords = (
            "insufficient privileges",
            "not authorized",
            "permission denied",
            "authorization failed",
            "polkit",
        )
        if any(k in err for k in perm_keywords):
            # Try non-interactive sudo -n if available
            is_root = False
            try:
                is_root = (os.geteuid() == 0)
            except AttributeError:
                pass

            if not is_root and shutil.which("sudo"):
                sudo_cmd = ["sudo", "-n", "nmcli"] + args
                res_sudo = self._run_cmd(sudo_cmd, timeout=timeout)
                if res_sudo.returncode == 0:
                    return res_sudo

            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout="",
                stderr="Permission denied. Re-run with 'sudo' or configure NetworkManager Polkit permissions.",
            )
        return res

    def _resolve_connection_target(
        self, adapter_name: str
    ) -> Tuple[List[str], Optional[str]]:
        """
        Resolves adapter identifier (name, UUID, or device) to a target argument list
        and device name. Returns (["uuid", <uuid>] or [<adapter_name>], device_name).
        """
        res = self._run_cmd(
            ["nmcli", "-t", "-f", "UUID,NAME,DEVICE", "con", "show"],
            timeout=3.0,
        )
        if res.returncode == 0 and res.stdout.strip():
            target_lower = adapter_name.strip().lower()
            for line in res.stdout.splitlines():
                parts = line.strip().split(":")
                if len(parts) >= 3:
                    uuid_val = parts[0].strip()
                    device_val = parts[-1].strip()
                    name_val = ":".join(parts[1:-1]).replace(r"\:", ":").strip()

                    if target_lower in (uuid_val.lower(), name_val.lower(), device_val.lower()):
                        return ["uuid", uuid_val], (device_val if device_val and device_val != "--" else None)

        # Fallback to direct adapter name if UUID resolution wasn't available
        return [adapter_name], None

    # -----------------------------------------------------------------------
    # Adapter & DNS Discovery
    # -----------------------------------------------------------------------

    def get_all_adapters_and_config(
        self,
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
        """Discovers adapters and configuration using NetworkManager or systemd-resolved."""
        if self.is_networkmanager_active():
            return self._get_nm_adapters_and_config()
        return self._get_resolved_adapters_and_config()

    def _get_nm_adapters_and_config(
        self,
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
        """NetworkManager adapter & DNS discovery."""
        adapters: List[Dict[str, Any]] = []
        dns_configs: Dict[str, Dict[str, Any]] = {}
        primary_name: Optional[str] = None

        local_active_ip = None
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                local_active_ip = s.getsockname()[0]
        except Exception:
            pass

        # 1. Device properties
        devices: Dict[str, Dict[str, Any]] = {}
        dev_res = self._run_cmd(["nmcli", "dev", "show"], timeout=5.0)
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
                        "ipv6_dns": [],
                        "dhcp_dns": [],
                    }
                elif current_dev and current_dev in devices:
                    d = devices[current_dev]
                    if key == "GENERAL.TYPE":
                        d["type"] = val
                    elif key == "GENERAL.STATE":
                        d["state"] = val
                    elif key == "GENERAL.CONNECTION":
                        d["connection"] = val if val != "--" else ""
                    elif key.startswith("IP4.ADDRESS"):
                        ip = val.split("/")[0].strip()
                        if is_valid_ipv4(ip) and not ip.startswith("0.") and not ip.startswith("169.254."):
                            d["ips"].append(ip)
                    elif key == "IP4.GATEWAY":
                        if val != "--" and is_valid_ipv4(val) and not val.startswith("0.") and not val.startswith("255."):
                            d["gateways"].append(val)
                    elif key.startswith("IP4.DNS"):
                        if is_valid_ipv4(val) and not val.startswith("0.") and not val.startswith("255."):
                            d["dns"].append(val)
                    elif key.startswith("IP6.DNS"):
                        if is_valid_ipv6(val):
                            d["ipv6_dns"].append(val)
                    elif "domain_name_servers" in val:
                        for f in IPV4_PATTERN.findall(val):
                            if not f.startswith("0.") and not f.startswith("255.") and f not in d["dhcp_dns"]:
                                d["dhcp_dns"].append(f)

        # 2. Connection profiles
        con_res = self._run_cmd(
            ["nmcli", "-t", "-f", "UUID,NAME,DEVICE,TYPE,STATE,ACTIVE", "con", "show"],
            timeout=5.0,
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

            adapter_type = (
                "Wireless" if "wifi" in c_type or "802-11" in c_type
                else ("VPN" if "vpn" in c_type or "wireguard" in c_type or "tun" in c_type else "Dedicated")
            )

            # Query static DNS settings of connection profile
            static_dns: List[str] = []
            static_ipv6: List[str] = []
            is_static = False
            is_v6_static = False
            ipv6_enabled = True
            prop_res = self._run_cmd(
                [
                    "nmcli", "-t", "-f",
                    "ipv4.dns,ipv4.ignore-auto-dns,ipv6.dns,ipv6.ignore-auto-dns,ipv6.method",
                    "connection", "show", uuid,
                ],
                timeout=3.0,
            )
            if prop_res.returncode == 0:
                for p_line in prop_res.stdout.splitlines():
                    if p_line.startswith("ipv4.dns:"):
                        v = p_line.split(":", 1)[1].strip()
                        if v and v != "--":
                            for ip in IPV4_PATTERN.findall(v):
                                if is_valid_ipv4(ip) and ip not in static_dns:
                                    static_dns.append(ip)
                    elif p_line.startswith("ipv4.ignore-auto-dns:"):
                        v = p_line.split(":", 1)[1].strip().lower()
                        if v in ("yes", "true", "1"):
                            is_static = True
                    elif p_line.startswith("ipv6.dns:"):
                        v = p_line.split(":", 1)[1].strip()
                        if v and v != "--":
                            for token in re.split(r"[,\s]+", v):
                                if token and is_valid_ipv6(token) and token not in static_ipv6:
                                    static_ipv6.append(token)
                    elif p_line.startswith("ipv6.ignore-auto-dns:"):
                        v = p_line.split(":", 1)[1].strip().lower()
                        if v in ("yes", "true", "1"):
                            is_v6_static = True
                    elif p_line.startswith("ipv6.method:"):
                        v = p_line.split(":", 1)[1].strip().lower()
                        if v in ("disabled", "ignore"):
                            ipv6_enabled = False

            if static_dns:
                is_static = True
            if static_ipv6:
                is_v6_static = True

            iface_ips = []
            gateway_ips = []
            dhcp_dns = []
            dev_dns = []
            dev_ipv6 = []

            if c_device and c_device in devices:
                dev_info = devices[c_device]
                iface_ips = dev_info["ips"]
                gateway_ips = dev_info["gateways"]
                dhcp_dns = dev_info["dhcp_dns"]
                dev_dns = dev_info["dns"]
                dev_ipv6 = dev_info["ipv6_dns"]

            dns_servers = static_dns if (is_static and static_dns) else (dhcp_dns if dhcp_dns else (dev_dns if dev_dns else static_dns))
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

            all_ipv6_dns = static_ipv6 if static_ipv6 else dev_ipv6

            dns_configs[c_name] = {
                "servers": dns_servers,
                "static_servers": static_dns,
                "dhcp_servers": dhcp_dns,
                "ipv6_servers": all_ipv6_dns,
                "static_ipv6_servers": static_ipv6,
                "is_static": is_static,
                "is_dhcp": is_dhcp,
                "is_router_default": is_router_default,
                "is_v6_static": is_v6_static,
                "ipv6_enabled": ipv6_enabled,
                "ips": iface_ips,
                "gateways": gateway_ips,
            }

            adapters.append({
                "name": c_name,
                "admin_state": "Enabled",
                "state": state_str,
                "type": adapter_type,
                "uuid": uuid,
                "device": c_device,
            })

            if local_active_ip and local_active_ip in iface_ips:
                if not primary_name or adapter_type != "VPN":
                    primary_name = c_name

        # Primary fallback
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

    def _get_resolved_adapters_and_config(
        self,
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
        """Fallback adapter & DNS discovery using ip -j and resolvectl."""
        adapters: List[Dict[str, Any]] = []
        dns_configs: Dict[str, Dict[str, Any]] = {}
        primary_name: Optional[str] = None

        # 1. Discover links via ip -j addr
        ip_res = self._run_cmd(["ip", "-j", "addr", "show"], timeout=3.0)
        link_list = []
        if ip_res.returncode == 0:
            try:
                link_list = json.loads(ip_res.stdout)
            except Exception:
                pass

        # 2. Discover default route via ip -j route get 1.1.1.1
        route_res = self._run_cmd(["ip", "-j", "route", "get", "1.1.1.1"], timeout=3.0)
        primary_dev = None
        if route_res.returncode == 0:
            try:
                route_info = json.loads(route_res.stdout)
                if route_info and isinstance(route_info, list):
                    primary_dev = route_info[0].get("dev")
            except Exception:
                pass

        for link in link_list:
            ifname = link.get("ifname", "")
            if not ifname or ifname.startswith("lo") or ifname.startswith("docker") or ifname.startswith("veth"):
                continue

            flags = link.get("flags", [])
            operstate = link.get("operstate", "").upper()
            is_up = "UP" in flags or operstate == "UP"
            state_str = "Connected" if is_up else "Disconnected"

            norm_type = (
                "Wireless" if "wlan" in ifname or "wifi" in ifname
                else ("VPN" if "tun" in ifname or "wg" in ifname else "Dedicated")
            )

            ips = []
            for addr_info in link.get("addr_info", []):
                local_ip = addr_info.get("local")
                if local_ip and is_valid_ipv4(local_ip) and not local_ip.startswith("127."):
                    ips.append(local_ip)

            # Query resolvectl for this interface
            servers = []
            res_ctl = self._run_cmd(["resolvectl", "dns", ifname], timeout=3.0)
            if res_ctl.returncode == 0:
                for token in res_ctl.stdout.split():
                    if is_valid_ip(token) and token not in servers:
                        servers.append(token)

            ipv4_servers = [s for s in servers if is_valid_ipv4(s)]
            ipv6_servers = [s for s in servers if is_valid_ipv6(s)]

            dns_configs[ifname] = {
                "servers": ipv4_servers,
                "static_servers": ipv4_servers,
                "dhcp_servers": [],
                "ipv6_servers": ipv6_servers,
                "static_ipv6_servers": ipv6_servers,
                "is_static": bool(ipv4_servers),
                "is_dhcp": not bool(ipv4_servers),
                "is_router_default": not bool(ipv4_servers),
                "is_v6_static": bool(ipv6_servers),
                "ipv6_enabled": self.has_ipv6_enabled(ifname),
                "ips": ips,
                "gateways": [],
            }

            adapters.append({
                "name": ifname,
                "admin_state": "Enabled" if is_up else "Disabled",
                "state": state_str,
                "type": norm_type,
                "uuid": "",
                "device": ifname,
            })

            if primary_dev and ifname == primary_dev:
                primary_name = ifname

        if not primary_name and adapters:
            primary_name = adapters[0]["name"]

        return adapters, primary_name, dns_configs

    def get_current_dns(self, adapter_name: str) -> Dict[str, Any]:
        """Queries DNS configuration for a single adapter."""
        _, _, dns_configs = self.get_all_adapters_and_config()
        if adapter_name in dns_configs:
            return dns_configs[adapter_name]

        # NetworkManager fallback
        if self.is_networkmanager_active():
            res = self._run_cmd(
                ["nmcli", "-t", "-f", "ipv4.dns,ipv4.ignore-auto-dns,ipv6.dns", "connection", "show", adapter_name],
                timeout=3.0,
            )
            servers = []
            ipv6_servers = []
            is_static = False
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if line.startswith("ipv4.dns:"):
                        v = line.split(":", 1)[1].strip()
                        for ip in IPV4_PATTERN.findall(v):
                            if is_valid_ipv4(ip) and ip not in servers:
                                servers.append(ip)
                    elif line.startswith("ipv4.ignore-auto-dns:"):
                        is_static = line.split(":", 1)[1].strip().lower() in ("yes", "true", "1")
                    elif line.startswith("ipv6.dns:"):
                        v = line.split(":", 1)[1].strip()
                        for ip in re.split(r"[,\s]+", v):
                            if ip and is_valid_ipv6(ip) and ip not in ipv6_servers:
                                ipv6_servers.append(ip)

            return {
                "servers": servers,
                "static_servers": servers if is_static else [],
                "dhcp_servers": [],
                "ipv6_servers": ipv6_servers,
                "static_ipv6_servers": ipv6_servers if ipv6_servers else [],
                "is_static": is_static or bool(servers),
                "is_dhcp": not is_static,
                "is_router_default": not servers,
                "is_v6_static": bool(ipv6_servers),
                "ipv6_enabled": self.has_ipv6_enabled(adapter_name),
                "ips": [],
                "gateways": [],
            }

        # resolvectl fallback
        servers = []
        res_ctl = self._run_cmd(["resolvectl", "dns", adapter_name], timeout=3.0)
        if res_ctl.returncode == 0:
            for token in res_ctl.stdout.split():
                if is_valid_ip(token):
                    servers.append(token)
        return {
            "servers": [s for s in servers if is_valid_ipv4(s)],
            "static_servers": [s for s in servers if is_valid_ipv4(s)],
            "dhcp_servers": [],
            "ipv6_servers": [s for s in servers if is_valid_ipv6(s)],
            "static_ipv6_servers": [s for s in servers if is_valid_ipv6(s)],
            "is_static": bool(servers),
            "is_dhcp": not bool(servers),
            "is_router_default": not bool(servers),
            "ips": [],
            "gateways": [],
        }

    def has_ipv6_enabled(self, adapter_name: str) -> bool:
        """Checks if IPv6 protocol is active on the adapter."""
        if self.is_networkmanager_active():
            res = self._run_cmd(["nmcli", "-t", "-f", "ipv6.method", "connection", "show", adapter_name], timeout=2.0)
            if res.returncode == 0:
                val = res.stdout.strip().lower()
                val = val.split(":", 1)[-1].strip() if ":" in val else val
                return val not in ("disabled", "ignore")
            return True

        # Check via sysfs
        proc_v6 = f"/proc/sys/net/ipv6/conf/{adapter_name}/disable_ipv6"
        if os.path.exists(proc_v6):
            try:
                with open(proc_v6, "r") as f:
                    return f.read().strip() == "0"
            except Exception:
                pass
        return True

    def set_dns(
        self,
        adapter_name: str,
        dns1: Optional[str] = None,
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
        Configures IPv4 and/or IPv6 DNS in a single batch operation.
        Uses NetworkManager with live device reapply, falling back to resolvectl.
        """
        v4_1 = (dns1 or "").strip()
        v4_2 = (dns2 or "").strip()
        v6_1 = (ipv6_1 or "").strip()
        v6_2 = (ipv6_2 or "").strip()

        if not v4_1 and not v6_1:
            return False, "At least one IPv4 or IPv6 DNS address must be provided."

        if v4_1 and not is_valid_ipv4(v4_1):
            return False, f"Invalid primary IPv4 DNS address: {v4_1}"
        if v4_2 and not is_valid_ipv4(v4_2):
            return False, f"Invalid secondary IPv4 DNS address: {v4_2}"
        if v6_1 and not is_valid_ipv6(v6_1):
            return False, f"Invalid primary IPv6 DNS address: {v6_1}"
        if v6_2 and not is_valid_ipv6(v6_2):
            return False, f"Invalid secondary IPv6 DNS address: {v6_2}"

        warning_note = ""
        v6_configured = False
        apply_v6 = bool(v6_1) and (not v4_1 or ipv6_mode != "preserve")

        # ---------------- NetworkManager Branch ----------------
        if self.is_networkmanager_active():
            target_spec, device = self._resolve_connection_target(adapter_name)
            mod_args = ["con", "mod"] + target_spec

            if v4_1:
                dns_str = f"{v4_1} {v4_2}" if v4_2 else v4_1
                mod_args.extend(["ipv4.dns", dns_str, "ipv4.ignore-auto-dns", "yes"])

            if apply_v6:
                if not dry_run and not self.has_ipv6_enabled(adapter_name):
                    if not v4_1:
                        return False, f"IPv6 is disabled or unavailable on adapter '{adapter_name}'."
                    warning_note = f" (IPv6 skipped: IPv6 disabled/unavailable on '{adapter_name}')."
                else:
                    v6_str = f"{v6_1} {v6_2}" if v6_2 else v6_1
                    mod_args.extend(["ipv6.dns", v6_str, "ipv6.ignore-auto-dns", "yes"])
                    v6_configured = True
            elif not v6_1 and v4_1 and ipv6_mode == "clear_on_ipv4_only":
                mod_args.extend(["ipv6.dns", "", "ipv6.ignore-auto-dns", "no"])

            res = self._run_nmcli(mod_args, dry_run=dry_run)
            if res.returncode != 0:
                return False, f"Failed to set Linux DNS: {res.stderr or res.stdout}"

            # Apply changes live without dropping active links
            reapplied = False
            if device:
                reapply_res = self._run_nmcli(["device", "reapply", device], timeout=5.0, dry_run=dry_run)
                reapplied = (reapply_res.returncode == 0)

            if not reapplied:
                self._run_nmcli(["con", "up"] + target_spec, timeout=8.0, dry_run=dry_run)

            self.flush_dns_cache(dry_run=dry_run)
            parts = []
            if v4_1:
                parts.append(f"IPv4: {v4_1}" + (f", {v4_2}" if v4_2 else ""))
            if v6_configured and v6_1:
                parts.append(f"IPv6: {v6_1}" + (f", {v6_2}" if v6_2 else ""))
            return True, f"Successfully set DNS ({' | '.join(parts)}){warning_note}"

        # ---------------- resolvectl Branch ----------------
        if shutil.which("resolvectl"):
            dns_targets: List[str] = []
            if v4_1:
                dns_targets.append(v4_1)
                if v4_2:
                    dns_targets.append(v4_2)
            elif not dry_run:
                # Preserve existing IPv4 DNS when applying IPv6-only via resolvectl
                existing = self.get_current_dns(adapter_name)
                dns_targets.extend(existing.get("servers", []))

            if apply_v6:
                if not dry_run and not self.has_ipv6_enabled(adapter_name):
                    if not v4_1:
                        return False, f"IPv6 is disabled or unavailable on adapter '{adapter_name}'."
                    warning_note = f" (IPv6 skipped: IPv6 disabled/unavailable on '{adapter_name}')."
                else:
                    dns_targets.append(v6_1)
                    if v6_2:
                        dns_targets.append(v6_2)
                    v6_configured = True

            res = self._run_cmd(["resolvectl", "dns", adapter_name] + dns_targets, dry_run=dry_run)
            if res.returncode != 0:
                return False, f"resolvectl failed: {res.stderr or res.stdout}"

            if enable_encrypted:
                tls_mode = "yes" if dot_host else "opportunistic"
                self._run_cmd(["resolvectl", "dnsovertls", adapter_name, tls_mode], dry_run=dry_run)

            self.flush_dns_cache(dry_run=dry_run)
            parts = []
            if v4_1:
                parts.append(f"IPv4: {v4_1}" + (f", {v4_2}" if v4_2 else ""))
            if v6_configured and v6_1:
                parts.append(f"IPv6: {v6_1}" + (f", {v6_2}" if v6_2 else ""))
            return True, f"Successfully set DNS ({' | '.join(parts)}){warning_note}"

        return False, "Neither NetworkManager (nmcli) nor systemd-resolved (resolvectl) is available on this system."

    def clear_ipv6_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets adapter IPv6 DNS back to automatic (DHCPv6/RA) without altering IPv4."""
        if self.is_networkmanager_active():
            target_spec, device = self._resolve_connection_target(adapter_name)
            mod_args = ["con", "mod"] + target_spec + [
                "ipv6.dns", "",
                "ipv6.ignore-auto-dns", "no",
            ]
            res = self._run_nmcli(mod_args, dry_run=dry_run)
            if res.returncode != 0:
                return False, f"Failed to reset IPv6 DNS: {res.stderr or res.stdout}"

            reapplied = False
            if device:
                reapply_res = self._run_nmcli(["device", "reapply", device], timeout=5.0, dry_run=dry_run)
                reapplied = (reapply_res.returncode == 0)

            if not reapplied:
                self._run_nmcli(["con", "up"] + target_spec, timeout=8.0, dry_run=dry_run)

            self.flush_dns_cache(dry_run=dry_run)
            return True, f"Successfully reset IPv6 DNS for '{adapter_name}' to Automatic (DHCPv6)."

        if shutil.which("resolvectl"):
            existing_v4 = [] if dry_run else self.get_current_dns(adapter_name).get("servers", [])
            if existing_v4:
                res = self._run_cmd(["resolvectl", "dns", adapter_name] + existing_v4, dry_run=dry_run)
            else:
                res = self._run_cmd(["resolvectl", "revert", adapter_name], dry_run=dry_run)
            if res.returncode != 0:
                return False, f"resolvectl failed: {res.stderr or res.stdout}"
            self.flush_dns_cache(dry_run=dry_run)
            return True, f"Successfully reset IPv6 DNS for '{adapter_name}' to Automatic (DHCPv6)."

        return False, "Neither NetworkManager nor systemd-resolved is available."

    def clear_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets adapter DNS back to automatic (DHCP)."""
        if self.is_networkmanager_active():
            target_spec, device = self._resolve_connection_target(adapter_name)
            mod_args = ["con", "mod"] + target_spec + [
                "ipv4.dns", "",
                "ipv4.ignore-auto-dns", "no",
                "ipv6.dns", "",
                "ipv6.ignore-auto-dns", "no",
            ]
            res = self._run_nmcli(mod_args, dry_run=dry_run)
            if res.returncode != 0:
                return False, f"Failed to reset DNS: {res.stderr or res.stdout}"

            reapplied = False
            if device:
                reapply_res = self._run_nmcli(["device", "reapply", device], timeout=5.0, dry_run=dry_run)
                reapplied = (reapply_res.returncode == 0)

            if not reapplied:
                self._run_nmcli(["con", "up"] + target_spec, timeout=8.0, dry_run=dry_run)

            self.flush_dns_cache(dry_run=dry_run)
            return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."

        if shutil.which("resolvectl"):
            res = self._run_cmd(["resolvectl", "revert", adapter_name], dry_run=dry_run)
            if res.returncode != 0:
                return False, f"resolvectl revert failed: {res.stderr or res.stdout}"
            self.flush_dns_cache(dry_run=dry_run)
            return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."

        return False, "Neither NetworkManager nor systemd-resolved is available."

    def flush_dns_cache(self, dry_run: bool = False) -> Tuple[bool, str]:
        """Flushes DNS cache via resolvectl or systemd-resolve."""
        if dry_run:
            return True, "[DRY-RUN] Flushed Linux DNS resolver cache."

        if shutil.which("resolvectl"):
            res = self._run_cmd(["resolvectl", "flush-caches"], dry_run=dry_run)
            if res.returncode == 0:
                return True, "Linux DNS resolver cache flushed successfully."

        if shutil.which("systemd-resolve"):
            res = self._run_cmd(["systemd-resolve", "--flush-caches"], dry_run=dry_run)
            if res.returncode == 0:
                return True, "Linux DNS resolver cache flushed successfully."

        return True, "DNS cache flush requested."
