"""
DNS Changer Pro - Core Data Models and IP Validators
"""

import ipaddress
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class DNSProvider:
    name: str
    dns1: str = ""
    dns2: str = ""
    ipv6_1: str = ""
    ipv6_2: str = ""
    doh_url: str = ""
    dot_host: str = ""
    category: str = "General"
    tags: List[str] = field(default_factory=list)
    desc: str = ""
    badge: str = ""
    is_custom: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AdapterInfo:
    name: str
    admin_state: str
    state: str
    type: str
    uuid: str = ""
    device: str = ""
    interface_index: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DNSConfig:
    servers: List[str]
    static_servers: List[str]
    dhcp_servers: List[str]
    ipv6_servers: List[str]
    static_ipv6_servers: List[str]
    is_static: bool
    is_dhcp: bool
    is_router_default: bool
    ips: List[str]
    gateways: List[str]
    doh_enabled: bool = False
    ipv6_enabled: bool = True
    is_v6_static: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AppSettings:
    auto_exit_after_apply: bool = False
    ipv6_mode: str = "dual_stack"  # "dual_stack", "clear_on_ipv4_only", "preserve"
    safe_rollback: bool = True
    benchmark_domain: str = "cloudflare.com"
    watch_interval_sec: int = 30
    watch_failover_threshold_ms: float = 250.0
    tui_theme: str = "textual-dark"  # "textual-dark", "textual-light"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppSettings":
        valid_modes = {"dual_stack", "clear_on_ipv4_only", "preserve"}
        raw_mode = str(data.get("ipv6_mode", "dual_stack")).strip().lower()
        ipv6_mode = raw_mode if raw_mode in valid_modes else "dual_stack"

        raw_theme = str(data.get("tui_theme", "textual-dark")).strip().lower()
        if raw_theme in ("light", "textual-light"):
            tui_theme = "textual-light"
        elif raw_theme in ("dark", "textual-dark"):
            tui_theme = "textual-dark"
        else:
            tui_theme = "textual-dark"

        try:
            watch_interval_sec = int(data.get("watch_interval_sec", 30))
        except (ValueError, TypeError):
            watch_interval_sec = 30

        try:
            watch_failover_threshold_ms = float(data.get("watch_failover_threshold_ms", 250.0))
        except (ValueError, TypeError):
            watch_failover_threshold_ms = 250.0

        return cls(
            auto_exit_after_apply=bool(data.get("auto_exit_after_apply", False)),
            ipv6_mode=ipv6_mode,
            safe_rollback=bool(data.get("safe_rollback", True)),
            benchmark_domain=str(data.get("benchmark_domain", "cloudflare.com")).strip() or "cloudflare.com",
            watch_interval_sec=watch_interval_sec,
            watch_failover_threshold_ms=watch_failover_threshold_ms,
            tui_theme=tui_theme,
        )


def is_valid_ipv4(ip: str) -> bool:
    """Checks whether the given string is a valid IPv4 address."""
    if not ip or not isinstance(ip, str):
        return False
    try:
        ipaddress.IPv4Address(ip.strip())
        return True
    except (ValueError, AttributeError):
        return False


def is_valid_ipv6(ip: str) -> bool:
    """Checks whether the given string is a valid IPv6 address."""
    if not ip or not isinstance(ip, str):
        return False
    try:
        ipaddress.IPv6Address(ip.strip())
        return True
    except (ValueError, AttributeError):
        return False


def is_valid_ip(ip: str) -> bool:
    """Checks whether the given string is a valid IPv4 or IPv6 address."""
    return is_valid_ipv4(ip) or is_valid_ipv6(ip)
