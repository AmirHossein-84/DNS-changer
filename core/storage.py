"""
DNS Changer Pro - Storage & Configuration Management
Handles atomic configuration persistence, multi-step undo history,
favorites pinning, custom profiles, and cross-platform config directories.
"""

import difflib
import ipaddress
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import core
from core.models import AppSettings, DNSProvider, is_valid_ip, is_valid_ipv4, is_valid_ipv6

# Canonical list of all built-in DNS providers with categories, tags, and DoH/DoT metadata
CANONICAL_PROVIDERS: List[DNSProvider] = [
    # Anti-Sanction & Bypass (Iran)
    DNSProvider(
        name="Electro",
        dns1="78.157.42.100",
        dns2="78.157.42.101",
        category="Anti-Sanction & Bypass",
        tags=["anti-sanction", "bypass", "gaming", "iran"],
        desc="Bypass & anti-sanction gaming DNS",
        badge="🎮 Gaming / Bypass",
    ),
    DNSProvider(
        name="403 Online",
        dns1="10.202.10.202",
        dns2="10.202.10.102",
        category="Anti-Sanction & Bypass",
        tags=["anti-sanction", "bypass", "dev", "iran"],
        desc="Sanction-bypass for developers and services",
        badge="💻 Dev / Docker",
    ),
    DNSProvider(
        name="Radar Game",
        dns1="10.202.10.10",
        dns2="10.202.10.11",
        category="Anti-Sanction & Bypass",
        tags=["anti-sanction", "gaming", "bypass", "iran"],
        desc="Optimized for gaming & anti-sanction",
        badge="🎮 Gaming Low-Ping",
    ),
    DNSProvider(
        name="Bogzar DNS",
        dns1="185.55.226.26",
        dns2="185.55.225.25",
        category="Anti-Sanction & Bypass",
        tags=["anti-sanction", "bypass", "iran"],
        desc="Fast sanction bypass DNS",
        badge="⚡ Fast Bypass",
    ),
    DNSProvider(
        name="Gozar DNS",
        dns1="185.55.225.25",
        dns2="185.55.225.26",
        category="Anti-Sanction & Bypass",
        tags=["anti-sanction", "bypass", "iran"],
        desc="Iranian bypass DNS",
        badge="⚡ Bypass",
    ),
    DNSProvider(
        name="Host Iran",
        dns1="172.29.2.100",
        dns2="172.29.0.100",
        category="Anti-Sanction & Bypass",
        tags=["anti-sanction", "infra", "iran"],
        desc="Host Iran infrastructure DNS",
        badge="🏢 Local Infra",
    ),
    DNSProvider(
        name="Shatel DNS",
        dns1="85.15.1.15",
        dns2="85.15.1.14",
        category="Anti-Sanction & Bypass",
        tags=["isp", "iran"],
        desc="Shatel ISP DNS",
        badge="🌐 Shatel ISP",
    ),
    DNSProvider(
        name="Pishgaman DNS",
        dns1="5.202.100.100",
        dns2="5.202.100.101",
        category="Anti-Sanction & Bypass",
        tags=["isp", "iran"],
        desc="Pishgaman ISP DNS",
        badge="🌐 Pishgaman ISP",
    ),
    # Global & Fast
    DNSProvider(
        name="Cloudflare (1.1.1.1)",
        dns1="1.1.1.1",
        dns2="1.0.0.1",
        ipv6_1="2606:4700:4700::1111",
        ipv6_2="2606:4700:4700::1001",
        doh_url="https://cloudflare-dns.com/dns-query",
        dot_host="one.one.one.one",
        category="Global & Fast",
        tags=["global", "fast", "gaming", "privacy"],
        desc="Fastest privacy-first global DNS",
        badge="🌐 Ultra Fast",
    ),
    DNSProvider(
        name="Google Public DNS",
        dns1="8.8.8.8",
        dns2="8.8.4.4",
        ipv6_1="2001:4860:4860::8888",
        ipv6_2="2001:4860:4860::8844",
        doh_url="https://dns.google/dns-query",
        dot_host="dns.google",
        category="Global & Fast",
        tags=["global", "fast", "gaming", "reliable"],
        desc="Reliable & widely used global DNS",
        badge="🌐 Global High-Reliability",
    ),
    DNSProvider(
        name="OpenDNS (Cisco)",
        dns1="208.67.222.222",
        dns2="208.67.220.220",
        ipv6_1="2620:119:35::35",
        ipv6_2="2620:119:53::53",
        doh_url="https://doh.opendns.com/dns-query",
        dot_host="dns.opendns.com",
        category="Global & Fast",
        tags=["global", "enterprise", "reliable"],
        desc="Enterprise-grade reliability by Cisco",
        badge="🏢 Cisco Enterprise",
    ),
    DNSProvider(
        name="Alternate DNS",
        dns1="76.76.19.19",
        dns2="76.223.122.150",
        category="Global & Fast",
        tags=["adblock", "global"],
        desc="Ad-blocking alternative DNS",
        badge="🛡️ Ad-Block Global",
    ),
    DNSProvider(
        name="Verisign",
        dns1="64.6.64.6",
        dns2="64.6.65.6",
        category="Global & Fast",
        tags=["global", "reliable"],
        desc="High stability global DNS",
        badge="🌐 Stable Anycast",
    ),
    DNSProvider(
        name="Neustar UltraDNS",
        dns1="156.154.70.1",
        dns2="156.154.71.1",
        category="Global & Fast",
        tags=["global", "enterprise"],
        desc="Fast recursive enterprise DNS",
        badge="🏢 Neustar Cloud",
    ),
    DNSProvider(
        name="Comodo Secure",
        dns1="8.26.56.26",
        dns2="8.20.247.20",
        category="Global & Fast",
        tags=["security", "global"],
        desc="Security focused DNS",
        badge="🛡️ Threat Shield",
    ),
    DNSProvider(
        name="Yandex DNS",
        dns1="77.88.8.8",
        dns2="77.88.8.1",
        category="Global & Fast",
        tags=["global", "fast"],
        desc="Fast eastern European & CIS DNS",
        badge="🌐 Yandex Fast",
    ),
    DNSProvider(
        name="Dyn DNS",
        dns1="216.146.35.35",
        dns2="216.146.36.36",
        category="Global & Fast",
        tags=["global", "enterprise"],
        desc="Oracle Dyn public DNS",
        badge="🏢 Oracle Dyn",
    ),
    # Privacy & Security
    DNSProvider(
        name="Cloudflare Family (1.1.1.3)",
        dns1="1.1.1.3",
        dns2="1.0.0.3",
        ipv6_1="2606:4700:4700::1113",
        ipv6_2="2606:4700:4700::1003",
        doh_url="https://family.cloudflare-dns.com/dns-query",
        dot_host="family.cloudflare-dns.com",
        category="Privacy & Security",
        tags=["privacy", "security", "family", "malware-block"],
        desc="Blocks malware and adult content",
        badge="🛡️ Family Filter",
    ),
    DNSProvider(
        name="Quad9 (Malware Block)",
        dns1="9.9.9.9",
        dns2="149.112.112.112",
        ipv6_1="2620:fe::fe",
        ipv6_2="2620:fe::9",
        doh_url="https://dns.quad9.net/dns-query",
        dot_host="dns.quad9.net",
        category="Privacy & Security",
        tags=["privacy", "security", "gaming", "malware-block"],
        desc="Blocks malicious domains & preserves privacy",
        badge="🛡️ Malware Block",
    ),
    DNSProvider(
        name="AdGuard DNS (Default)",
        dns1="94.140.14.14",
        dns2="94.140.15.15",
        ipv6_1="2a10:50c0::ad1:ff",
        ipv6_2="2a10:50c0::ad2:ff",
        doh_url="https://dns.adguard-dns.com/dns-query",
        dot_host="dns.adguard-dns.com",
        category="Privacy & Security",
        tags=["privacy", "security", "adblock"],
        desc="Blocks ads, tracking & phishing",
        badge="🛡️ AdGuard Default",
    ),
    DNSProvider(
        name="AdGuard DNS (Legacy)",
        dns1="176.103.130.130",
        dns2="176.103.130.131",
        category="Privacy & Security",
        tags=["privacy", "adblock"],
        desc="AdGuard legacy server addresses",
        badge="🛡️ AdGuard Legacy",
    ),
    DNSProvider(
        name="CleanBrowsing (Security)",
        dns1="185.228.168.9",
        dns2="185.228.169.9",
        ipv6_1="2a0d:2a00:1::2",
        ipv6_2="2a0d:2a00:2::2",
        doh_url="https://doh.cleanbrowsing.org/doh/security-filter/",
        dot_host="security-filter-dns.cleanbrowsing.org",
        category="Privacy & Security",
        tags=["privacy", "security", "family"],
        desc="Blocks malware, phishing & malicious domains",
        badge="🛡️ Clean Browsing",
    ),
    DNSProvider(
        name="SafeDNS",
        dns1="195.46.39.39",
        dns2="195.46.39.40",
        category="Privacy & Security",
        tags=["privacy", "security"],
        desc="Cloud protection against cyber threats",
        badge="🛡️ Cloud Security",
    ),
    DNSProvider(
        name="DNS.Watch",
        dns1="84.200.69.80",
        dns2="84.200.70.40",
        ipv6_1="2001:1608:10:25::1c04:b12f",
        ipv6_2="2001:1608:10:25::9249:d69b",
        category="Privacy & Security",
        tags=["privacy", "no-logs"],
        desc="Uncensored, no-logging DNS in Germany",
        badge="🔒 No-Logs Privacy",
    ),
    DNSProvider(
        name="OpenNIC",
        dns1="46.151.208.154",
        dns2="128.199.248.105",
        category="Privacy & Security",
        tags=["privacy", "open"],
        desc="Decentralized, anti-censorship open DNS",
        badge="🌐 Open NIC",
    ),
]

# Backwards-compatible DEFAULT_CATEGORIES dictionary
DEFAULT_CATEGORIES: Dict[str, List[Dict[str, Any]]] = {}
for p in CANONICAL_PROVIDERS:
    DEFAULT_CATEGORIES.setdefault(p.category, []).append(p.to_dict())

# Also populate a "Gaming & Low Ping" virtual category for backwards compatibility
DEFAULT_CATEGORIES["Gaming & Low Ping"] = [
    p.to_dict() for p in CANONICAL_PROVIDERS if "gaming" in p.tags
]


def get_config_dir() -> Path:
    """
    Returns the OS-standard configuration directory.
    - Windows: %APPDATA%/DNS-Changer
    - macOS: ~/Library/Application Support/DNS-Changer
    - Linux: ~/.config/dns-changer (respecting XDG_CONFIG_HOME)
    Handles sudo runs on Linux/macOS to use the real user's home directory.
    """
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        config_dir = base / "DNS-Changer"
    elif sys.platform == "darwin":
        sudo_user = os.environ.get("SUDO_USER")
        if sudo_user:
            try:
                import pwd
                user_home = Path(pwd.getpwnam(sudo_user).pw_dir)
            except Exception:
                user_home = Path.home()
        else:
            user_home = Path.home()
        config_dir = user_home / "Library" / "Application Support" / "DNS-Changer"
    else:  # Linux / Unix
        sudo_user = os.environ.get("SUDO_USER")
        if sudo_user:
            try:
                import pwd
                user_home = Path(pwd.getpwnam(sudo_user).pw_dir)
            except Exception:
                user_home = Path.home()
        else:
            user_home = Path.home()
        xdg_config = os.environ.get("XDG_CONFIG_HOME")
        base = Path(xdg_config) if xdg_config else user_home / ".config"
        config_dir = base / "dns-changer"

    try:
        config_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return config_dir


def get_config_file_path() -> Path:
    """Returns the path to the primary config.json file."""
    return get_config_dir() / "config.json"


def _fix_ownership_if_sudo(filepath: Path) -> None:
    """If running under sudo on POSIX, chown the file to the real user."""
    if sys.platform != "win32" and "SUDO_UID" in os.environ and "SUDO_GID" in os.environ:
        try:
            uid = int(os.environ["SUDO_UID"])
            gid = int(os.environ["SUDO_GID"])
            os.chown(filepath, uid, gid)
        except Exception:
            pass


def _migrate_legacy_config(new_config_path: Path) -> None:
    """One-time migration from legacy dns_config.json located in repo root."""
    try:
        repo_root = Path(__file__).resolve().parent.parent
        legacy_path = repo_root / "dns_config.json"
        if legacy_path.exists() and not new_config_path.exists():
            with open(legacy_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            _write_config_raw(data)
    except Exception:
        pass


def _read_config_raw() -> Dict[str, Any]:
    """Reads configuration JSON from OS config dir with migration fallback."""
    config_path = get_config_file_path()
    if not config_path.exists():
        _migrate_legacy_config(config_path)

    if not config_path.exists():
        return {}

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _write_config_raw(data: Dict[str, Any]) -> bool:
    """
    Atomically writes config data using a temporary file + replace to prevent corruption.
    """
    config_dir = get_config_dir()
    config_path = config_dir / "config.json"
    try:
        config_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=str(config_dir), delete=False, encoding="utf-8") as tmp:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp_path = Path(tmp.name)

        # Atomic replace
        os.replace(tmp_path, config_path)
        _fix_ownership_if_sudo(config_path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Custom Profiles
# ---------------------------------------------------------------------------

def load_custom_dns() -> List[Dict[str, Any]]:
    """Loads user-created custom DNS servers from config file."""
    return _read_config_raw().get("custom_dns", [])


def save_custom_dns(custom_list: List[Dict[str, Any]]) -> bool:
    """Saves custom DNS servers to config file."""
    cfg = _read_config_raw()
    cfg["custom_dns"] = custom_list
    return _write_config_raw(cfg)


def _build_custom_profile(
    name: str,
    dns1: Optional[str] = None,
    dns2: Optional[str] = None,
    desc: str = "Custom DNS",
    ipv6_1: Optional[str] = None,
    ipv6_2: Optional[str] = None,
    doh_url: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Validates and normalizes a custom DNS profile supporting IPv4, IPv6, or dual-stack."""
    clean_name = (name or "").strip()
    if not clean_name:
        return None

    v4_1 = (dns1 or "").strip()
    v4_2 = (dns2 or "").strip()
    v6_1 = (ipv6_1 or "").strip()
    v6_2 = (ipv6_2 or "").strip()

    # Allow callers passing IPv6 into dns1/dns2 to be normalized into ipv6_1/ipv6_2
    if v4_1 and is_valid_ipv6(v4_1):
        if not v6_1:
            v6_1 = v4_1
            v4_1 = ""
            if v4_2 and is_valid_ipv6(v4_2) and not v6_2:
                v6_2 = v4_2
                v4_2 = ""
        else:
            return None

    if v4_1 and not is_valid_ipv4(v4_1):
        return None
    if v4_2 and not is_valid_ipv4(v4_2):
        return None
    if v6_1 and not is_valid_ipv6(v6_1):
        return None
    if v6_2 and not is_valid_ipv6(v6_2):
        return None

    if not v4_1 and not v6_1:
        return None

    if v6_1:
        v6_1 = str(ipaddress.IPv6Address(v6_1))
    if v6_2:
        v6_2 = str(ipaddress.IPv6Address(v6_2))

    return {
        "name": clean_name,
        "dns1": v4_1,
        "dns2": v4_2,
        "ipv6_1": v6_1,
        "ipv6_2": v6_2,
        "doh_url": (doh_url or "").strip(),
        "desc": (desc or "Custom DNS").strip() or "Custom DNS",
        "badge": "⭐ Custom Profile",
        "category": "Custom",
        "is_custom": True,
    }


def add_custom_dns(
    name: str,
    dns1: str = "",
    dns2: Optional[str] = None,
    desc: str = "Custom DNS",
    ipv6_1: Optional[str] = None,
    ipv6_2: Optional[str] = None,
    doh_url: Optional[str] = None,
) -> bool:
    """Adds or updates a custom DNS configuration (IPv4, IPv6, or dual-stack)."""
    profile = _build_custom_profile(
        name=name,
        dns1=dns1,
        dns2=dns2,
        desc=desc,
        ipv6_1=ipv6_1,
        ipv6_2=ipv6_2,
        doh_url=doh_url,
    )
    if not profile:
        return False

    customs = load_custom_dns()
    customs = [c for c in customs if c["name"].lower() != profile["name"].lower()]
    customs.append(profile)
    return save_custom_dns(customs)


def update_custom_dns(
    old_name: str,
    name: str,
    dns1: str = "",
    dns2: Optional[str] = None,
    desc: str = "Custom DNS",
    ipv6_1: Optional[str] = None,
    ipv6_2: Optional[str] = None,
    doh_url: Optional[str] = None,
) -> bool:
    """Updates an existing custom DNS configuration (IPv4, IPv6, or dual-stack)."""
    profile = _build_custom_profile(
        name=name,
        dns1=dns1,
        dns2=dns2,
        desc=desc,
        ipv6_1=ipv6_1,
        ipv6_2=ipv6_2,
        doh_url=doh_url,
    )
    if not profile:
        return False

    customs = load_custom_dns()
    updated = False
    new_list = []
    for c in customs:
        if c["name"].lower() == old_name.lower():
            new_list.append(profile)
            updated = True
        else:
            new_list.append(c)

    if not updated:
        return False
    return save_custom_dns(new_list)


def remove_custom_dns(name: str) -> bool:
    """Removes a custom DNS configuration by name."""
    customs = load_custom_dns()
    filtered = [c for c in customs if c["name"].lower() != name.lower()]
    if len(filtered) == len(customs):
        return False
    return save_custom_dns(filtered)


# ---------------------------------------------------------------------------
# Favorites & Recents
# ---------------------------------------------------------------------------

DEFAULT_FAVORITES = ["Electro", "Cloudflare (1.1.1.1)", "Quad9 (Malware Block)"]


def get_favorites() -> List[str]:
    """Retrieves list of pinned favorite provider names."""
    cfg = _read_config_raw()
    return cfg.get("favorites", DEFAULT_FAVORITES)


def toggle_favorite(provider_name: str) -> bool:
    """Toggles pinning a provider in favorites."""
    cfg = _read_config_raw()
    favs = cfg.get("favorites", list(DEFAULT_FAVORITES))
    if provider_name in favs:
        favs.remove(provider_name)
    else:
        favs.append(provider_name)
    cfg["favorites"] = favs
    return _write_config_raw(cfg)


def record_recent_provider(name: str) -> bool:
    """Records the last used provider name, keeping at most 5 unique entries."""
    if not name:
        return False
    cfg = _read_config_raw()
    recents = cfg.get("recent_providers", [])
    if name in recents:
        recents.remove(name)
    recents.insert(0, name)
    cfg["recent_providers"] = recents[:5]
    return _write_config_raw(cfg)


def get_recent_providers() -> List[str]:
    """Retrieves the list of recently used provider names (max 5)."""
    return _read_config_raw().get("recent_providers", [])


# ---------------------------------------------------------------------------
# Multi-Step Undo History Stack (Feature #1)
# ---------------------------------------------------------------------------

MAX_HISTORY_DEPTH = 10


def push_dns_history(adapter_name: str, dns_info: Dict[str, Any]) -> bool:
    """
    Pushes current DNS state onto the multi-step history stack (max 10 entries per adapter).
    Alias: save_previous_dns.
    """
    if not adapter_name:
        return False

    cfg = _read_config_raw()
    history_stacks = cfg.get("history_stacks", {})
    stack = history_stacks.get(adapter_name, [])

    entry = {
        "servers": list(dns_info.get("servers", [])),
        "static_servers": list(dns_info.get("static_servers", [])),
        "ipv6_servers": list(dns_info.get("ipv6_servers", [])),
        "static_ipv6_servers": list(dns_info.get("static_ipv6_servers", [])),
        "is_dhcp": bool(dns_info.get("is_dhcp", True)),
        "is_static": bool(dns_info.get("is_static", False)),
        "is_v6_static": bool(dns_info.get("is_v6_static", bool(dns_info.get("static_ipv6_servers")))),
        "timestamp": time.time(),
    }

    # Don't duplicate if identical to top of stack
    if (
        stack
        and stack[-1].get("servers") == entry["servers"]
        and stack[-1].get("ipv6_servers", []) == entry["ipv6_servers"]
        and stack[-1].get("is_dhcp") == entry["is_dhcp"]
        and stack[-1].get("is_v6_static", False) == entry["is_v6_static"]
    ):
        return True

    stack.append(entry)
    if len(stack) > MAX_HISTORY_DEPTH:
        stack = stack[-MAX_HISTORY_DEPTH:]

    history_stacks[adapter_name] = stack
    cfg["history_stacks"] = history_stacks

    # Maintain legacy single-item history dict for backward compatibility
    cfg.setdefault("history", {})[adapter_name] = entry
    return _write_config_raw(cfg)


def save_previous_dns(adapter_name: str, dns_info: Dict[str, Any]) -> bool:
    """Backwards-compatible wrapper around push_dns_history."""
    return push_dns_history(adapter_name, dns_info)


def pop_dns_history(adapter_name: str) -> Optional[Dict[str, Any]]:
    """
    Pops and returns the previous DNS state from the stack.
    Allows repeated Undo to walk backward through history.
    """
    cfg = _read_config_raw()
    history_stacks = cfg.get("history_stacks", {})
    stack = history_stacks.get(adapter_name, [])

    if not stack:
        # Check legacy single-dict history
        legacy = cfg.get("history", {}).get(adapter_name)
        if legacy:
            del cfg["history"][adapter_name]
            _write_config_raw(cfg)
            return legacy
        return None

    entry = stack.pop()
    history_stacks[adapter_name] = stack
    cfg["history_stacks"] = history_stacks

    # Update legacy history pointer to new top of stack
    if stack:
        cfg.setdefault("history", {})[adapter_name] = stack[-1]
    elif adapter_name in cfg.get("history", {}):
        del cfg["history"][adapter_name]

    _write_config_raw(cfg)
    return entry


def get_previous_dns(adapter_name: str) -> Optional[Dict[str, Any]]:
    """Peeks at the top entry of the history stack without popping."""
    cfg = _read_config_raw()
    history_stacks = cfg.get("history_stacks", {})
    stack = history_stacks.get(adapter_name, [])
    if stack:
        return stack[-1]
    return cfg.get("history", {}).get(adapter_name)


def get_history_stack(adapter_name: str) -> List[Dict[str, Any]]:
    """Returns the full history stack for the adapter."""
    cfg = _read_config_raw()
    return list(cfg.get("history_stacks", {}).get(adapter_name, []))


# ---------------------------------------------------------------------------
# Provider Retrieval & Pinning
# ---------------------------------------------------------------------------

def get_all_providers(
    category: Optional[str] = None,
    pin_favorites: bool = True,
) -> List[Dict[str, Any]]:
    """
    Returns all DNS providers (custom + built-in).
    When pin_favorites=True, pinned favorite providers appear first at indices 0..k-1,
    followed by custom profiles, followed by the remaining providers.
    Supports filtering by category or tag.
    """
    all_items: List[Dict[str, Any]] = []
    seen = set()

    # 1. Load custom providers
    for c in load_custom_dns():
        key = (c.get("dns1", ""), c.get("dns2", ""), c.get("ipv6_1", ""), c.get("ipv6_2", ""))
        if key not in seen:
            seen.add(key)
            item = dict(c)
            item["category"] = "Custom"
            item["is_custom"] = True
            all_items.append(item)

    # 2. Add canonical providers
    for p in CANONICAL_PROVIDERS:
        key = (p.dns1, p.dns2, p.ipv6_1, p.ipv6_2)
        if key not in seen:
            seen.add(key)
            all_items.append(p.to_dict())

    # Filter if requested
    if category:
        cat_lower = category.strip().lower()
        if cat_lower == "custom":
            all_items = [p for p in all_items if p.get("is_custom") or p.get("category", "").lower() == "custom"]
        elif cat_lower == "favorites" or cat_lower == "pinned favorites":
            favs = set(get_favorites())
            all_items = [p for p in all_items if p["name"] in favs]
        elif cat_lower == "recently used" or cat_lower == "recents":
            recents = get_recent_providers()
            recent_map = {name: idx for idx, name in enumerate(recents)}
            all_items = [p for p in all_items if p["name"] in recent_map]
            all_items.sort(key=lambda x: recent_map.get(x["name"], 999))
        else:
            all_items = [
                p for p in all_items
                if p.get("category", "").lower() == cat_lower
                or any(t.lower() == cat_lower for t in p.get("tags", []))
                or (cat_lower in ("gaming", "gaming & low ping") and ("gaming" in p.get("tags", []) or "gaming" in p.get("category", "").lower()))
            ]

    if not pin_favorites or category in ("favorites", "pinned favorites", "recently used", "recents"):
        return all_items

    # Sort favorites to top, preserving favorite list order
    favs = get_favorites()
    fav_order = {name: idx for idx, name in enumerate(favs)}

    pinned: List[Dict[str, Any]] = []
    unpinned_custom: List[Dict[str, Any]] = []
    unpinned_default: List[Dict[str, Any]] = []

    for item in all_items:
        name = item["name"]
        if name in fav_order:
            pinned.append(item)
        elif item.get("is_custom"):
            unpinned_custom.append(item)
        else:
            unpinned_default.append(item)

    pinned.sort(key=lambda x: fav_order.get(x["name"], 999))
    return pinned + unpinned_custom + unpinned_default


def get_categories() -> List[str]:
    """Returns unique category names, including Custom if user has custom profiles."""
    cats = [
        "Anti-Sanction & Bypass",
        "Global & Fast",
        "Privacy & Security",
        "Gaming & Low Ping",
    ]
    if load_custom_dns():
        cats.insert(0, "Custom")
    return cats


def get_providers_by_category(category_or_tag: str) -> List[Dict[str, Any]]:
    """
    Returns providers matching the specified category name or tag.
    Cross-matches both category and tags (e.g. 'gaming' returns all gaming-tagged providers).
    """
    return get_all_providers(category=category_or_tag, pin_favorites=False)


# ---------------------------------------------------------------------------
# Matching & Search
# ---------------------------------------------------------------------------

def _normalize_ipv6_list(ips: Optional[List[str]]) -> List[str]:
    """Normalizes valid IPv6 strings to compressed canonical form."""
    out: List[str] = []
    for raw in ips or []:
        token = (raw or "").strip()
        if token and is_valid_ipv6(token):
            out.append(str(ipaddress.IPv6Address(token)))
    return out


def match_dns_provider_details(
    dns_ips: List[str],
    providers: Optional[List[Dict[str, Any]]] = None,
    ipv6_ips: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Given active IPv4 (and optional IPv6) DNS IPs, finds the matching provider and returns
    full details including preset index.
    Accurately recognizes Iranian private-IP DNS (10.202.10.202, 172.29.2.100, etc.).
    """
    if providers is None:
        providers = get_all_providers(pin_favorites=False)

    if dns_ips:
        primary_ip = dns_ips[0].strip()
        secondary_ip = dns_ips[1].strip() if len(dns_ips) > 1 else None

        # 1. Exact IPv4 match (both primary & secondary)
        for i, p in enumerate(providers, 1):
            p_d1 = p.get("dns1", "").strip()
            p_d2 = p.get("dns2", "").strip()
            if p_d1 and secondary_ip and p_d2 and primary_ip == p_d1 and secondary_ip == p_d2:
                res = dict(p)
                res["index"] = i
                return res

        # 2. Match primary IPv4 DNS
        for i, p in enumerate(providers, 1):
            p_d1 = p.get("dns1", "").strip()
            if p_d1 and primary_ip == p_d1:
                res = dict(p)
                res["index"] = i
                return res

    # 3. Fallback to IPv6 match (e.g. IPv6-only or IPv6-matched profile)
    norm_v6 = _normalize_ipv6_list(ipv6_ips)
    if norm_v6:
        v6_1 = norm_v6[0]
        v6_2 = norm_v6[1] if len(norm_v6) > 1 else None

        for i, p in enumerate(providers, 1):
            p_v6_1 = str(ipaddress.IPv6Address(p["ipv6_1"])) if p.get("ipv6_1") and is_valid_ipv6(p["ipv6_1"]) else ""
            p_v6_2 = str(ipaddress.IPv6Address(p["ipv6_2"])) if p.get("ipv6_2") and is_valid_ipv6(p["ipv6_2"]) else ""
            if p_v6_1 and v6_2 and p_v6_2 and v6_1 == p_v6_1 and v6_2 == p_v6_2:
                res = dict(p)
                res["index"] = i
                return res

        for i, p in enumerate(providers, 1):
            p_v6_1 = str(ipaddress.IPv6Address(p["ipv6_1"])) if p.get("ipv6_1") and is_valid_ipv6(p["ipv6_1"]) else ""
            if p_v6_1 and v6_1 == p_v6_1:
                res = dict(p)
                res["index"] = i
                return res

    return None


def identify_dns_provider(
    dns_ips: List[str],
    ipv6_ips: Optional[List[str]] = None,
) -> Optional[str]:
    """Given active DNS IPs, returns matching provider name if known."""
    details = match_dns_provider_details(dns_ips, ipv6_ips=ipv6_ips)
    return details["name"] if details else None


def find_provider_by_query(
    query: str,
    providers: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Resolves user CLI or search query to a DNS provider dict:
    - Number index (e.g. '1' -> 1st provider in current list)
    - Custom IP input ('1.1.1.1', '1.1.1.1,1.0.0.1', IPv6)
    - Name exact, prefix, substring, or fuzzy match
    Strictly validates IP addresses; rejects invalid IPs (e.g. 999.999.999.999).
    """
    if not query:
        return None

    q = query.strip()
    if providers is None:
        providers = get_all_providers()

    # Case 1: Numeric index
    if q.isdigit():
        idx = int(q)
        if 1 <= idx <= len(providers):
            return providers[idx - 1]
        return None

    # Case 2: Custom IP format (IPv4, IPv6, or mixed dual-stack)
    # Check if query contains IP tokens (split by comma, space, semicolon)
    raw_tokens = [t.strip() for t in re.split(r"[,;\s]+", q) if t.strip()]
    if raw_tokens and any("." in t or ":" in t for t in raw_tokens):
        # Every token must be a valid IP address
        if all(is_valid_ip(t) for t in raw_tokens):
            v4_tokens = [t for t in raw_tokens if is_valid_ipv4(t)]
            v6_tokens = [str(ipaddress.IPv6Address(t)) for t in raw_tokens if is_valid_ipv6(t)]
            dns1 = v4_tokens[0] if v4_tokens else ""
            dns2 = v4_tokens[1] if len(v4_tokens) > 1 else ""
            ipv6_1 = v6_tokens[0] if v6_tokens else ""
            ipv6_2 = v6_tokens[1] if len(v6_tokens) > 1 else ""
            label_ip = dns1 or ipv6_1
            return {
                "name": f"Custom ({label_ip})",
                "dns1": dns1,
                "dns2": dns2,
                "ipv6_1": ipv6_1,
                "ipv6_2": ipv6_2,
                "desc": "User-specified custom DNS",
                "badge": "⚡ CLI Custom",
                "category": "Custom",
                "is_custom": True,
            }
        else:
            # Query looked like an IP address but contained invalid octets/format
            return None

    # Case 3: Name exact match (case-insensitive)
    q_lower = q.lower()
    for p in providers:
        if p["name"].lower() == q_lower:
            return p

    # Case 4: Name prefix match
    for p in providers:
        if p["name"].lower().startswith(q_lower):
            return p

    # Case 5: Name substring match
    for p in providers:
        if q_lower in p["name"].lower():
            return p

    # Case 6: Fuzzy matching with difflib
    name_map = {p["name"].lower(): p for p in providers}
    matches = difflib.get_close_matches(q_lower, list(name_map.keys()), n=1, cutoff=0.6)
    if matches:
        return name_map[matches[0]]

    return None


# ---------------------------------------------------------------------------
# Settings & Import / Export (Features #6 & #10)
# ---------------------------------------------------------------------------

def load_settings() -> AppSettings:
    """Loads application settings from storage."""
    cfg = _read_config_raw()
    raw = cfg.get("settings", {})
    return AppSettings.from_dict(raw)


def save_settings(settings: AppSettings) -> bool:
    """Persists application settings to storage."""
    cfg = _read_config_raw()
    cfg["settings"] = settings.to_dict()
    return _write_config_raw(cfg)


def export_profiles(filepath: str) -> Tuple[bool, str]:
    """
    Exports custom DNS profiles, pinned favorites, and settings to a JSON file.
    """
    try:
        dest = Path(filepath)
        dest.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": core.__version__,
            "exported_at": time.time(),
            "custom_dns": load_custom_dns(),
            "favorites": get_favorites(),
            "settings": load_settings().to_dict(),
        }
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        return True, f"Successfully exported {len(payload['custom_dns'])} profiles to {dest}"
    except Exception as e:
        return False, f"Failed to export profiles: {e}"


def import_profiles(filepath: str, merge: bool = True) -> Tuple[bool, str]:
    """
    Imports custom DNS profiles from a JSON file with strict schema & IP validation.
    """
    try:
        src = Path(filepath)
        if not src.exists():
            return False, f"Import file does not exist: {src}"

        with open(src, "r", encoding="utf-8") as f:
            payload = json.load(f)

        if not isinstance(payload, dict):
            return False, "Invalid import format: JSON root must be an object."

        customs = payload.get("custom_dns", [])
        if not isinstance(customs, list):
            return False, "Invalid import format: 'custom_dns' must be a list."

        validated_customs: List[Dict[str, Any]] = []
        for idx, item in enumerate(customs):
            if not isinstance(item, dict):
                return False, f"Invalid profile at index {idx}: must be a dictionary."
            name = str(item.get("name", "")).strip()
            dns1 = str(item.get("dns1", "")).strip()
            dns2 = str(item.get("dns2", "")).strip()
            ipv6_1 = str(item.get("ipv6_1", "")).strip()
            ipv6_2 = str(item.get("ipv6_2", "")).strip()

            if not name:
                return False, f"Profile at index {idx} has an empty name."
            if dns1 and not is_valid_ip(dns1):
                return False, f"Profile '{name}' has invalid primary DNS IP: {dns1}"
            if dns2 and not is_valid_ip(dns2):
                return False, f"Profile '{name}' has invalid secondary DNS IP: {dns2}"
            if ipv6_1 and not is_valid_ipv6(ipv6_1):
                return False, f"Profile '{name}' has invalid IPv6 primary IP: {ipv6_1}"
            if ipv6_2 and not is_valid_ipv6(ipv6_2):
                return False, f"Profile '{name}' has invalid IPv6 secondary IP: {ipv6_2}"

            profile = _build_custom_profile(
                name=name,
                dns1=dns1,
                dns2=dns2,
                desc=str(item.get("desc", "Custom DNS")).strip(),
                ipv6_1=ipv6_1,
                ipv6_2=ipv6_2,
                doh_url=str(item.get("doh_url", "")).strip(),
            )
            if not profile:
                return False, f"Profile '{name}' must provide at least one valid IPv4 or IPv6 DNS IP."

            validated_customs.append(profile)

        existing_customs = load_custom_dns() if merge else []
        seen_names = {c["name"].lower() for c in validated_customs}
        merged = validated_customs + [c for c in existing_customs if c["name"].lower() not in seen_names]
        save_custom_dns(merged)

        # Import favorites and settings if present
        if "favorites" in payload and isinstance(payload["favorites"], list):
            cfg = _read_config_raw()
            cfg["favorites"] = [str(x) for x in payload["favorites"]]
            _write_config_raw(cfg)

        if "settings" in payload and isinstance(payload["settings"], dict):
            save_settings(AppSettings.from_dict(payload["settings"]))

        return True, f"Successfully imported {len(validated_customs)} custom DNS profile(s)."
    except Exception as e:
        return False, f"Failed to import profiles: {e}"
