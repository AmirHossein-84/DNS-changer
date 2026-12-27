"""
DNS Changer Pro - macOS Network Backend
Manages network services, IPv4/IPv6 DNS, DHCP detection via scutil,
and cache flushing using networksetup and dscacheutil.
"""

import re
import socket
from typing import Any, Dict, List, Optional, Tuple

from core.backends.base import DNSBackend
from core.models import is_valid_ipv4, is_valid_ipv6
from core.storage import identify_dns_provider

IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


class MacOSDNSBackend(DNSBackend):
    """macOS backend using networksetup and scutil."""

    def _get_dhcp_dns_from_scutil(self) -> List[str]:
        """Parses scutil --dns to discover system DHCP/router DNS servers."""
        res = self._run_cmd(["scutil", "--dns"], timeout=3.0)
        dhcp_dns = []
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if "nameserver[" in line:
                    for ip in IPV4_PATTERN.findall(line):
                        if is_valid_ipv4(ip) and not ip.startswith("0.") and not ip.startswith("127.") and ip not in dhcp_dns:
                            dhcp_dns.append(ip)
        return dhcp_dns

    def get_all_adapters_and_config(
        self,
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
        """Discovers macOS network services, their DNS, and primary active service."""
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

        scutil_dhcp_dns = self._get_dhcp_dns_from_scutil()

        res = self._run_cmd(["networksetup", "-listallnetworkservices"], timeout=5.0)
        if res.returncode != 0:
            return adapters, primary_name, dns_configs

        service_names = []
        for line in res.stdout.splitlines():
            line_str = line.strip()
            if line_str and not line_str.startswith("*") and "An asterisk" not in line_str:
                service_names.append(line_str)

        for s_name in service_names:
            iface_ips: List[str] = []
            gateway_ips: List[str] = []
            is_connected = False

            # Query service network info
            info_res = self._run_cmd(["networksetup", "-getinfo", s_name], timeout=3.0)
            ipv6_enabled = True
            if info_res.returncode == 0:
                if "IPv6: Off" in info_res.stdout:
                    ipv6_enabled = False
                for line in info_res.stdout.splitlines():
                    if "IP address:" in line:
                        for ip in IPV4_PATTERN.findall(line):
                            if is_valid_ipv4(ip) and not ip.startswith("0.") and not ip.startswith("169.254."):
                                iface_ips.append(ip)
                                is_connected = True
                    elif "Router:" in line:
                        for g in IPV4_PATTERN.findall(line):
                            if is_valid_ipv4(g) and not g.startswith("0.") and g not in gateway_ips:
                                gateway_ips.append(g)

            # Query static IPv4 DNS servers
            dns_res = self._run_cmd(["networksetup", "-getdnsservers", s_name], timeout=3.0)
            static_dns: List[str] = []
            if dns_res.returncode == 0:
                out = dns_res.stdout.strip()
                if "There aren't any DNS Servers" not in out and out:
                    for line in out.splitlines():
                        for ip in IPV4_PATTERN.findall(line):
                            if is_valid_ipv4(ip) and ip not in static_dns:
                                static_dns.append(ip)

            # Query static IPv6 DNS servers
            v6_res = self._run_cmd(["networksetup", "-getv6dnsservers", s_name], timeout=3.0)
            static_v6: List[str] = []
            if v6_res.returncode == 0:
                out_v6 = v6_res.stdout.strip()
                if "There aren't any DNS Servers" not in out_v6 and out_v6:
                    for line in out_v6.splitlines():
                        token = line.strip()
                        if is_valid_ipv6(token) and token not in static_v6:
                            static_v6.append(token)

            is_static = bool(static_dns)
            is_dhcp = not is_static
            dhcp_servers = scutil_dhcp_dns if (is_dhcp and is_connected) else []
            effective_servers = static_dns if is_static else dhcp_servers

            # CRITICAL Domain Rule: Iranian private IPs (10.202.10.202, 172.29.2.100) are NEVER router default!
            is_router_default = False
            if not is_static:
                if not effective_servers:
                    is_router_default = True
                elif all(s in gateway_ips for s in effective_servers):
                    is_router_default = True
                elif len(effective_servers) == 1 and (effective_servers[0].startswith("192.168.") or effective_servers[0] in gateway_ips):
                    if not identify_dns_provider(effective_servers):
                        is_router_default = True

            dns_configs[s_name] = {
                "servers": effective_servers,
                "static_servers": static_dns,
                "dhcp_servers": dhcp_servers,
                "ipv6_servers": static_v6,
                "static_ipv6_servers": static_v6,
                "is_static": is_static,
                "is_dhcp": is_dhcp,
                "is_router_default": is_router_default,
                "is_v6_static": bool(static_v6),
                "ipv6_enabled": ipv6_enabled,
                "ips": iface_ips,
                "gateways": gateway_ips,
            }

            state_str = "Connected" if is_connected else "Disconnected"
            s_lower = s_name.lower()
            norm_type = (
                "Wireless" if "wi-fi" in s_lower or "airport" in s_lower
                else ("VPN" if "vpn" in s_lower or "wireguard" in s_lower or "tun" in s_lower else "Dedicated")
            )

            adapters.append({
                "name": s_name,
                "admin_state": "Enabled",
                "state": state_str,
                "type": norm_type,
            })

            if local_active_ip and local_active_ip in iface_ips:
                primary_name = s_name

        if not primary_name and adapters:
            for a in adapters:
                if a.get("state") == "Connected":
                    primary_name = a["name"]
                    break
            if not primary_name:
                primary_name = adapters[0]["name"]

        return adapters, primary_name, dns_configs

    def get_current_dns(self, adapter_name: str) -> Dict[str, Any]:
        """Queries DNS configuration for a single macOS network service."""
        _, _, dns_configs = self.get_all_adapters_and_config()
        if adapter_name in dns_configs:
            return dns_configs[adapter_name]

        dns_res = self._run_cmd(["networksetup", "-getdnsservers", adapter_name], timeout=3.0)
        static_dns: List[str] = []
        if dns_res.returncode == 0:
            out = dns_res.stdout.strip()
            if "There aren't any DNS Servers" not in out and out:
                for line in out.splitlines():
                    for ip in IPV4_PATTERN.findall(line):
                        if is_valid_ipv4(ip) and ip not in static_dns:
                            static_dns.append(ip)

        is_static = bool(static_dns)
        dhcp_servers = self._get_dhcp_dns_from_scutil() if not is_static else []
        servers = static_dns if is_static else dhcp_servers

        return {
            "servers": servers,
            "static_servers": static_dns,
            "dhcp_servers": dhcp_servers,
            "ipv6_servers": [],
            "static_ipv6_servers": [],
            "is_static": is_static,
            "is_dhcp": not is_static,
            "is_router_default": not servers,
            "ips": [],
            "gateways": [],
        }

    def has_ipv6_enabled(self, adapter_name: str) -> bool:
        """Checks if IPv6 protocol is active on the network service."""
        res = self._run_cmd(["networksetup", "-getinfo", adapter_name], timeout=3.0)
        if res.returncode == 0:
            return "IPv6: Off" not in res.stdout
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
        """Sets macOS IPv4 and/or IPv6 DNS servers, verifying return codes strictly."""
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

        if v4_1:
            cmd = ["networksetup", "-setdnsservers", adapter_name, v4_1]
            if v4_2:
                cmd.append(v4_2)

            res = self._run_cmd(cmd, dry_run=dry_run)
            if res.returncode != 0:
                return False, f"Failed to set macOS DNS: {res.stderr or res.stdout}"

        warning_note = ""
        v6_configured = False
        apply_v6 = bool(v6_1) and (not v4_1 or ipv6_mode != "preserve")

        # Handle IPv6 DNS configuration / leak prevention
        if apply_v6:
            if not dry_run and not self.has_ipv6_enabled(adapter_name):
                if not v4_1:
                    return False, f"IPv6 is disabled or unavailable on adapter '{adapter_name}'."
                warning_note = f" (IPv6 skipped: IPv6 disabled/unavailable on '{adapter_name}')."
            else:
                cmd_v6 = ["networksetup", "-setv6dnsservers", adapter_name, v6_1]
                if v6_2:
                    cmd_v6.append(v6_2)
                res_v6 = self._run_cmd(cmd_v6, dry_run=dry_run)
                if res_v6.returncode != 0:
                    err_v6 = (res_v6.stderr or res_v6.stdout or "Unknown error").strip()
                    if not v4_1:
                        return False, f"Failed to set macOS IPv6 DNS: {err_v6}"
                    warning_note = f" (IPv6 skipped: {err_v6})."
                else:
                    v6_configured = True
        elif not v6_1 and v4_1 and ipv6_mode == "clear_on_ipv4_only":
            self._run_cmd(["networksetup", "-setv6dnsservers", adapter_name, "empty"], dry_run=dry_run)

        self.flush_dns_cache(dry_run=dry_run)
        parts = []
        if v4_1:
            parts.append(f"IPv4: {v4_1}" + (f", {v4_2}" if v4_2 else ""))
        if v6_configured and v6_1:
            parts.append(f"IPv6: {v6_1}" + (f", {v6_2}" if v6_2 else ""))
        return True, f"Successfully set DNS ({' | '.join(parts)}){warning_note}"

    def clear_ipv6_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets macOS IPv6 DNS to automatic (DHCPv6/RA) without altering IPv4."""
        if not dry_run and not self.has_ipv6_enabled(adapter_name):
            return False, f"IPv6 is disabled or unavailable on adapter '{adapter_name}'."

        res = self._run_cmd(["networksetup", "-setv6dnsservers", adapter_name, "empty"], dry_run=dry_run)
        if res.returncode != 0:
            return False, f"Failed to clear IPv6 DNS: {res.stderr or res.stdout}"

        self.flush_dns_cache(dry_run=dry_run)
        return True, f"Successfully reset IPv6 DNS for '{adapter_name}' to Automatic (DHCPv6)."

    def clear_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets macOS IPv4 and IPv6 DNS to automatic (DHCP)."""
        res1 = self._run_cmd(["networksetup", "-setdnsservers", adapter_name, "empty"], dry_run=dry_run)
        if res1.returncode != 0:
            return False, f"Failed to clear DNS: {res1.stderr or res1.stdout}"

        res2 = self._run_cmd(["networksetup", "-setv6dnsservers", adapter_name, "empty"], dry_run=dry_run)
        if res2.returncode != 0:
            return False, f"Failed to clear IPv6 DNS: {res2.stderr or res2.stdout}"

        self.flush_dns_cache(dry_run=dry_run)
        return True, f"Successfully reset DNS for '{adapter_name}' to Automatic (DHCP)."

    def flush_dns_cache(self, dry_run: bool = False) -> Tuple[bool, str]:
        """Flushes macOS DNS cache via dscacheutil and mDNSResponder."""
        if dry_run:
            return True, "[DRY-RUN] Flushed macOS DNS resolver cache."

        self._run_cmd(["dscacheutil", "-flushcache"], dry_run=dry_run)
        self._run_cmd(["killall", "-HUP", "mDNSResponder"], dry_run=dry_run)
        return True, "macOS DNS resolver cache flushed successfully."
