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
# Windows assigns deprecated site-local fec0:0:0:ffff::1..3 as placeholder IPv6 DNS when unconfigured
_WINDOWS_PLACEHOLDER_IPV6 = {
    "fec0:0:0:ffff::1",
    "fec0:0:0:ffff::2",
    "fec0:0:0:ffff::3",
}


def _extract_ipv6_tokens(text: str) -> List[str]:
    """Extracts valid IPv6 addresses from text using stdlib ipaddress."""
    valid_ips = []
    # Match potential hexadecimal IPv6 candidates (with colons)
    candidates = re.findall(r"(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}", text)
    for c in candidates:
        candidate = c.strip(":").strip("[]")
        if not candidate:
            continue
        try:
            addr = ipaddress.IPv6Address(candidate)
            ip_str = str(addr)
            if (
                not addr.is_unspecified
                and not addr.is_loopback
                and ip_str not in _WINDOWS_PLACEHOLDER_IPV6
                and ip_str not in valid_ips
            ):
                valid_ips.append(ip_str)
        except ValueError:
            continue
    return valid_ips


def _is_ipv6_continuation_line(line: str) -> bool:
    """Returns True if line looks like a bare IPv6 continuation line rather than a property label."""
    return bool(re.match(r"^\s*[0-9a-fA-F:]+(?:%[^\s]+)?\s*$", line))


def _parse_ipv6_dns_section(body: str) -> Tuple[List[str], List[str]]:
    """Parses netsh interface ipv6 show dnsservers output into (static_v6, dhcp_v6)."""
    static_v6: List[str] = []
    dhcp_v6: List[str] = []
    mode_v6: Optional[str] = None

    for line in body.splitlines():
        lower_line = line.lower()
        if "statically configured" in lower_line or "statisch konfigurierte" in lower_line:
            mode_v6 = "static"
            for ip in _extract_ipv6_tokens(line):
                if ip not in static_v6:
                    static_v6.append(ip)
            continue
        elif (
            "dhcp" in lower_line
            or "router advertisement" in lower_line
            or bool(re.search(r"\bra\b", lower_line))
        ):
            mode_v6 = "dhcp"
            for ip in _extract_ipv6_tokens(line):
                if ip not in dhcp_v6:
                    dhcp_v6.append(ip)
            continue

        if mode_v6:
            if ":" in line and not _is_ipv6_continuation_line(line):
                mode_v6 = None
            else:
                for ip in _extract_ipv6_tokens(line):
                    if mode_v6 == "static" and ip not in static_v6:
                        static_v6.append(ip)
                    elif mode_v6 == "dhcp" and ip not in dhcp_v6:
                        dhcp_v6.append(ip)

    return static_v6, dhcp_v6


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
                        "is_v6_static": False,
                        "ipv6_enabled": True,
                        "ips": iface_ips,
                        "gateways": gateway_ips,
                    }

                    if local_active_ip and local_active_ip in iface_ips:
                        primary_name = iface_name

        # 3. Discover IPv6-capable interfaces via netsh interface ipv6 show interfaces
        ipv6_enabled_ifaces: Optional[set] = None
        res_v6_ifaces = self._run_cmd(["netsh", "interface", "ipv6", "show", "interfaces"])
        if res_v6_ifaces.returncode == 0 and res_v6_ifaces.stdout.strip():
            ipv6_enabled_ifaces = set()
            lines_v6 = res_v6_ifaces.stdout.splitlines()
            start_v6 = 0
            for idx, line in enumerate(lines_v6):
                if "---" in line:
                    start_v6 = idx + 1
                    break
            for line in lines_v6[start_v6:]:
                stripped = line.strip()
                if not stripped:
                    continue
                parts = re.split(r"\s{2,}", stripped)
                if len(parts) >= 5:
                    ipv6_enabled_ifaces.add(parts[-1].strip())

        if ipv6_enabled_ifaces is not None:
            for iface_name, cfg in dns_configs.items():
                cfg["ipv6_enabled"] = iface_name in ipv6_enabled_ifaces

        # 4. Parse IPv6 DNS servers via netsh interface ipv6 show dnsservers
        res_v6 = self._run_cmd(["netsh", "interface", "ipv6", "show", "dnsservers"])
        if res_v6.returncode == 0:
            sections_v6 = re.split(r'Configuration for interface "([^"]+)"', res_v6.stdout)
            if len(sections_v6) > 1:
                for i in range(1, len(sections_v6), 2):
                    iface_name = sections_v6[i].strip()
                    iface_body = sections_v6[i + 1]
                    static_v6, dhcp_v6 = _parse_ipv6_dns_section(iface_body)
                    all_v6 = static_v6 if static_v6 else dhcp_v6
                    if iface_name in dns_configs:
                        dns_configs[iface_name]["ipv6_servers"] = all_v6
                        dns_configs[iface_name]["static_ipv6_servers"] = static_v6
                        dns_configs[iface_name]["is_v6_static"] = bool(static_v6)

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
            "is_v6_static": False,
            "ipv6_enabled": self.has_ipv6_enabled(adapter_name),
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
            dns_info["static_servers"] = servers if is_static else []
            dns_info["dhcp_servers"] = [] if is_static else servers
            dns_info["is_static"] = is_static
            dns_info["is_dhcp"] = not is_static
            dns_info["is_router_default"] = not is_static and (len(servers) == 0 or (len(servers) == 1 and servers[0].startswith("192.168.")))

        # Also probe IPv6
        res_v6 = self._run_cmd(["netsh", "interface", "ipv6", "show", "dnsservers", f"name={adapter_name}"])
        if res_v6.returncode == 0:
            static_v6, dhcp_v6 = _parse_ipv6_dns_section(res_v6.stdout)
            dns_info["static_ipv6_servers"] = static_v6
            dns_info["ipv6_servers"] = static_v6 if static_v6 else dhcp_v6
            dns_info["is_v6_static"] = bool(static_v6)

        return dns_info

    def has_ipv6_enabled(self, adapter_name: str) -> bool:
        """Checks if IPv6 protocol is bound/enabled on the adapter."""
        res = self._run_cmd(["netsh", "interface", "ipv6", "show", "interfaces", f"interface={adapter_name}"])
        return res.returncode == 0

    def _add_doh_encryption(self, server_ip: str, doh_url: str, dry_run: bool) -> bool:
        """Registers native Windows 11 DoH template for a DNS server IP."""
        cmd = [
            "netsh",
            "dns",
            "add",
            "encryption",
            f"server={server_ip}",
            f"dohtemplate={doh_url}",
            "autoupgrade=yes",
            "udpfallback=no",
        ]
        res = self._run_cmd(cmd, dry_run=dry_run)
        return res.returncode == 0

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
        Sets IPv4 and/or IPv6 DNS servers, handling unavailable IPv6 gracefully,
        and configures Windows 11 native DoH encryption when requested.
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

        # 1. Configure IPv4 DNS if provided
        if v4_1:
            cmd_primary = [
                "netsh",
                "interface",
                "ipv4",
                "set",
                "dnsservers",
                f"name={adapter_name}",
                "source=static",
                f"address={v4_1}",
                "register=primary",
                "validate=no",
            ]
            res1 = self._run_cmd(cmd_primary, dry_run=dry_run)
            if res1.returncode != 0:
                return False, f"Failed to set primary DNS: {res1.stderr or res1.stdout}"

            if v4_2:
                cmd_secondary = [
                    "netsh",
                    "interface",
                    "ipv4",
                    "add",
                    "dnsservers",
                    f"name={adapter_name}",
                    f"address={v4_2}",
                    "index=2",
                    "validate=no",
                ]
                res2 = self._run_cmd(cmd_secondary, dry_run=dry_run)
                if res2.returncode != 0:
                    return False, f"Primary DNS set, but failed to set secondary DNS: {res2.stderr or res2.stdout}"

        warning_note = ""
        v6_configured = False

        # 2. Configure IPv6 DNS / leak prevention
        apply_v6 = bool(v6_1) and (not v4_1 or ipv6_mode != "preserve")
        if apply_v6:
            if not dry_run and not self.has_ipv6_enabled(adapter_name):
                if not v4_1:
                    return False, f"IPv6 is disabled or unavailable on adapter '{adapter_name}'."
                warning_note += f" (IPv6 skipped: IPv6 disabled/unavailable on '{adapter_name}')."
            else:
                cmd_v6_p = [
                    "netsh",
                    "interface",
                    "ipv6",
                    "set",
                    "dnsservers",
                    f"name={adapter_name}",
                    "source=static",
                    f"address={v6_1}",
                    "register=primary",
                    "validate=no",
                ]
                res_v6_1 = self._run_cmd(cmd_v6_p, dry_run=dry_run)
                if res_v6_1.returncode != 0:
                    err_v6 = (res_v6_1.stderr or res_v6_1.stdout or "Unknown error").strip()
                    if not v4_1:
                        return False, f"Failed to set primary IPv6 DNS: {err_v6}"
                    warning_note += f" (IPv6 skipped: {err_v6})."
                else:
                    v6_configured = True
                    if v6_2:
                        cmd_v6_s = [
                            "netsh",
                            "interface",
                            "ipv6",
                            "add",
                            "dnsservers",
                            f"name={adapter_name}",
                            f"address={v6_2}",
                            "index=2",
                            "validate=no",
                        ]
                        res_v6_2 = self._run_cmd(cmd_v6_s, dry_run=dry_run)
                        if res_v6_2.returncode != 0:
                            err_v6_2 = (res_v6_2.stderr or res_v6_2.stdout or "Unknown error").strip()
                            if not v4_1:
                                return False, f"Primary IPv6 DNS set, but failed to set secondary IPv6 DNS: {err_v6_2}"
                            warning_note += f" (Secondary IPv6 DNS warning: {err_v6_2})."
        elif not v6_1 and v4_1 and ipv6_mode == "clear_on_ipv4_only":
            # Clear IPv6 to prevent stale IPv6 leak overriding newly selected IPv4 provider
            self._run_cmd([
                "netsh",
                "interface",
                "ipv6",
                "set",
                "dnsservers",
                f"name={adapter_name}",
                "source=dhcp",
            ], dry_run=dry_run)

        # 3. Windows 11 Native DoH Encryption
        if enable_encrypted and doh_url:
            doh_ok = True
            if v4_1:
                doh_ok = self._add_doh_encryption(v4_1, doh_url, dry_run=dry_run)
                if not doh_ok:
                    warning_note += " (Note: Windows 11 required for native netsh DoH encryption)."
                elif v4_2:
                    self._add_doh_encryption(v4_2, doh_url, dry_run=dry_run)
            if v6_configured and v6_1 and doh_ok:
                v6_doh_ok = self._add_doh_encryption(v6_1, doh_url, dry_run=dry_run)
                if not v6_doh_ok and not v4_1:
                    warning_note += " (Note: Windows 11 required for native netsh DoH encryption)."
                elif v6_doh_ok and v6_2:
                    self._add_doh_encryption(v6_2, doh_url, dry_run=dry_run)

        # 4. Flush resolver cache
        self.flush_dns_cache(dry_run=dry_run)

        parts: List[str] = []
        if v4_1:
            parts.append(f"IPv4: {v4_1}" + (f", {v4_2}" if v4_2 else ""))
        if v6_configured and v6_1:
            parts.append(f"IPv6: {v6_1}" + (f", {v6_2}" if v6_2 else ""))
        summary = " | ".join(parts) if parts else f"{v4_1 or v6_1}"
        return True, f"Successfully set DNS ({summary}){warning_note}"

    def clear_ipv6_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets adapter IPv6 DNS to automatic (DHCPv6/RA) without altering IPv4."""
        if not dry_run and not self.has_ipv6_enabled(adapter_name):
            return False, f"IPv6 is disabled or unavailable on adapter '{adapter_name}'."

        cmd_v6 = [
            "netsh",
            "interface",
            "ipv6",
            "set",
            "dnsservers",
            f"name={adapter_name}",
            "source=dhcp",
        ]
        res_v6 = self._run_cmd(cmd_v6, dry_run=dry_run)
        if res_v6.returncode != 0:
            return False, f"Failed to reset IPv6 DNS: {res_v6.stderr or res_v6.stdout}"

        self.flush_dns_cache(dry_run=dry_run)
        return True, f"Successfully reset IPv6 DNS for '{adapter_name}' to Automatic (DHCPv6)."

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
