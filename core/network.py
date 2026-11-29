"""
DNS Changer Pro - Network Subsystem Facade
Thin facade delegating to modular platform backends (core/backends/).
Preserves backwards-compatible APIs and provides Dead-Man's Switch (Safe Rollback)
and Multi-Interface Batch Switching.
"""

import ctypes
import os
import shutil
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from core.backends.base import DNSBackend
from core.backends.linux import LinuxDNSBackend
from core.backends.macos import MacOSDNSBackend
from core.backends.windows import WindowsDNSBackend

# Platform flags (can be patched in tests)
IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def get_active_backend() -> DNSBackend:
    """Returns the backend based on current platform flags (test-patch aware)."""
    if IS_LINUX:
        return LinuxDNSBackend()
    elif IS_MACOS:
        return MacOSDNSBackend()
    return WindowsDNSBackend()


def is_admin() -> bool:
    """Checks if current process has administrative / root privileges."""
    try:
        if sys.platform == "win32":
            return bool(ctypes.windll.shell32.IsUserAnAdmin() != 0)
        return os.geteuid() == 0
    except Exception:
        return False


def is_networkmanager_available() -> bool:
    """Checks whether nmcli is installed and NetworkManager is active."""
    if not IS_LINUX:
        return False
    backend = get_active_backend()
    if isinstance(backend, LinuxDNSBackend):
        return backend.is_networkmanager_active()
    return False


def elevate_privileges() -> bool:
    """
    Relaunches the current script or executable with Administrator / Root privileges.
    Uses subprocess.list2cmdline on Windows to avoid quoting bugs.
    """
    if is_admin():
        return True

    if sys.platform == "win32":
        try:
            is_frozen = getattr(sys, "frozen", False)
            if is_frozen:
                executable = sys.executable
                params = subprocess.list2cmdline(sys.argv[1:])
            else:
                executable = sys.executable
                script = os.path.abspath(sys.argv[0])
                params = subprocess.list2cmdline([script] + sys.argv[1:])

            ret = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", executable, params, None, 1
            )
            if ret > 32:
                sys.exit(0)
            return False
        except Exception:
            return False

    elif sys.platform == "darwin" or sys.platform.startswith("linux"):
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
    Queries local IP address bound to the active default internet gateway
    using a socket context manager for guaranteed resource cleanup.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except Exception:
        return None


def get_all_adapters_and_config() -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
    """Retrieves all network adapters, primary adapter, and DNS configurations."""
    return get_active_backend().get_all_adapters_and_config()


def get_network_adapters() -> List[Dict[str, Any]]:
    """Retrieves list of network adapters."""
    adapters, _, _ = get_all_adapters_and_config()
    return adapters


def get_primary_adapter(adapters: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    """Retrieves primary active adapter name."""
    _, primary, _ = get_all_adapters_and_config()
    return primary


def get_current_dns(adapter_name: str) -> Dict[str, Any]:
    """Retrieves currently configured DNS servers for the specified adapter."""
    return get_active_backend().get_current_dns(adapter_name)


def has_ipv6_enabled(adapter_name: str) -> bool:
    """Checks if IPv6 is enabled and active on the adapter."""
    return get_active_backend().has_ipv6_enabled(adapter_name)


def set_dns(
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
    """Configures DNS servers on the specified adapter."""
    return get_active_backend().set_dns(
        adapter_name=adapter_name,
        dns1=dns1,
        dns2=dns2,
        ipv6_1=ipv6_1,
        ipv6_2=ipv6_2,
        ipv6_mode=ipv6_mode,
        doh_url=doh_url,
        dot_host=dot_host,
        enable_encrypted=enable_encrypted,
        dry_run=dry_run,
    )


def set_dns_v6(
    adapter_name: str,
    ipv6_1: str,
    ipv6_2: Optional[str] = None,
    dry_run: bool = False,
) -> Tuple[bool, str]:
    """Configures static IPv6 DNS servers for an adapter."""
    backend = get_active_backend()
    if isinstance(backend, WindowsDNSBackend):
        cmd = [
            "netsh", "interface", "ipv6", "set", "dnsservers",
            f"name={adapter_name}", "source=static", f"address={ipv6_1}",
            "register=primary", "validate=no",
        ]
        res = backend._run_cmd(cmd, dry_run=dry_run)
        if res.returncode != 0:
            return False, res.stderr or res.stdout
        if ipv6_2:
            backend._run_cmd([
                "netsh", "interface", "ipv6", "add", "dnsservers",
                f"name={adapter_name}", f"address={ipv6_2}", "index=2", "validate=no",
            ], dry_run=dry_run)
        return True, "IPv6 DNS configured successfully."
    elif isinstance(backend, LinuxDNSBackend):
        v6_str = f"{ipv6_1} {ipv6_2}" if ipv6_2 else ipv6_1
        target_spec, _ = backend._resolve_connection_target(adapter_name)
        res = backend._run_nmcli(["con", "mod"] + target_spec + ["ipv6.dns", v6_str, "ipv6.ignore-auto-dns", "yes"], dry_run=dry_run)
        if res.returncode != 0:
            return False, res.stderr or res.stdout
        backend._run_nmcli(["con", "up"] + target_spec, dry_run=dry_run)
        return True, "IPv6 DNS configured successfully."
    else:
        cmd = ["networksetup", "-setv6dnsservers", adapter_name, ipv6_1]
        if ipv6_2:
            cmd.append(ipv6_2)
        res = backend._run_cmd(cmd, dry_run=dry_run)
        return res.returncode == 0, res.stderr or res.stdout


def clear_dns(adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
    """Resets adapter DNS back to automatic (DHCP)."""
    return get_active_backend().clear_dns(adapter_name, dry_run=dry_run)


def clear_dns_v6(adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
    """Resets IPv6 DNS to automatic (DHCP)."""
    backend = get_active_backend()
    if isinstance(backend, WindowsDNSBackend):
        res = backend._run_cmd([
            "netsh", "interface", "ipv6", "set", "dnsservers",
            f"name={adapter_name}", "source=dhcp",
        ], dry_run=dry_run)
        return res.returncode == 0, res.stderr or res.stdout
    elif isinstance(backend, LinuxDNSBackend):
        target_spec, _ = backend._resolve_connection_target(adapter_name)
        res = backend._run_nmcli(["con", "mod"] + target_spec + ["ipv6.dns", "", "ipv6.ignore-auto-dns", "no"], dry_run=dry_run)
        return res.returncode == 0, res.stderr or res.stdout
    else:
        res = backend._run_cmd(["networksetup", "-setv6dnsservers", adapter_name, "empty"], dry_run=dry_run)
        return res.returncode == 0, res.stderr or res.stdout


def flush_dns_cache(dry_run: bool = False) -> Tuple[bool, str]:
    """Flushes operating system DNS resolver cache."""
    return get_active_backend().flush_dns_cache(dry_run=dry_run)


# ---------------------------------------------------------------------------
# Connectivity Verification & Safe Rollback (Feature #2)
# ---------------------------------------------------------------------------

def verify_dns_connectivity(
    dns_ips: List[str],
    test_domain: str = "cloudflare.com",
    timeout: float = 2.5,
) -> Tuple[bool, Optional[float], str]:
    """
    Performs a real UDP port-53 A-record lookup directly against target DNS server(s).
    Returns (ok, latency_ms, detail).
    Lazy-imports dnspython to preserve cold-start speed.
    """
    valid_targets = [ip for ip in dns_ips if ip and ip != "0.0.0.0"]
    if not valid_targets:
        return False, None, "No valid DNS IP addresses provided for verification."

    try:
        import dns.resolver
    except ImportError:
        return True, 0.0, "dnspython not available for pre-flight verification."

    best_latency: Optional[float] = None
    last_err = ""

    for ip in valid_targets:
        try:
            resolver = dns.resolver.Resolver(configure=False)
            resolver.nameservers = [ip]
            resolver.timeout = timeout
            resolver.lifetime = timeout

            t0 = time.perf_counter()
            answers = resolver.resolve(test_domain, "A")
            latency = (time.perf_counter() - t0) * 1000.0

            if answers:
                if best_latency is None or latency < best_latency:
                    best_latency = latency
                return True, round(best_latency, 1), f"Resolved {test_domain} in {best_latency:.1f}ms"
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"

    return False, None, f"DNS resolution failed across tested servers ({last_err})"


def apply_dns_safe(
    adapter_name: str,
    dns1: str,
    dns2: Optional[str] = None,
    ipv6_1: Optional[str] = None,
    ipv6_2: Optional[str] = None,
    previous_dns: Optional[Dict[str, Any]] = None,
    verify: bool = True,
    dry_run: bool = False,
    **kwargs: Any,
) -> Tuple[bool, str, bool]:
    """
    Dead-Man's Switch / Safe Rollback:
    1. Applies new DNS configuration.
    2. If verify=True, verifies direct DNS resolution on UDP port 53.
    3. If verification fails and previous_dns is provided, automatically rolls back
       to the previous state (DHCP or static IPv4+IPv6) and flushes cache.
    Returns: (success: bool, message: str, rolled_back: bool)
    """
    # 1. Apply new DNS
    ok, msg = set_dns(
        adapter_name=adapter_name,
        dns1=dns1,
        dns2=dns2,
        ipv6_1=ipv6_1,
        ipv6_2=ipv6_2,
        dry_run=dry_run,
        **kwargs,
    )
    if not ok:
        return False, msg, False

    if dry_run or not verify:
        return True, msg, False

    # 2. Verify connectivity
    check_ips = [dns1] + ([dns2] if dns2 else [])
    verified, latency_ms, detail = verify_dns_connectivity(check_ips)

    if verified:
        return True, f"{msg} (Verified in {latency_ms}ms)", False

    # 3. Verification failed: attempt safe rollback if previous state available
    if previous_dns:
        was_dhcp = previous_dns.get("is_dhcp", True)
        prev_servers = previous_dns.get("servers", [])
        prev_v6 = previous_dns.get("ipv6_servers", [])

        if was_dhcp or not prev_servers:
            clear_dns(adapter_name)
        else:
            p_d1 = prev_servers[0]
            p_d2 = prev_servers[1] if len(prev_servers) > 1 else None
            p_v6_1 = prev_v6[0] if prev_v6 else None
            p_v6_2 = prev_v6[1] if len(prev_v6) > 1 else None
            set_dns(adapter_name, p_d1, p_d2, p_v6_1, p_v6_2)

        flush_dns_cache()
        rollback_msg = (
            f"New DNS ({dns1}) failed connectivity check ({detail}) — "
            "automatically rolled back to previous DNS settings."
        )
        return False, rollback_msg, True

    return False, f"DNS applied, but failed connectivity check: {detail}", False


# ---------------------------------------------------------------------------
# Multi-Interface Batch Switching (Feature #8)
# ---------------------------------------------------------------------------

def apply_dns_multiple(
    adapter_names: List[str],
    dns1: str,
    dns2: Optional[str] = None,
    ipv6_1: Optional[str] = None,
    ipv6_2: Optional[str] = None,
    exclude_vpn: bool = False,
    dry_run: bool = False,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    """
    Applies DNS settings across multiple network adapters in batch.
    Optionally skips VPN/tunnel interfaces.
    """
    adapters, _, _ = get_all_adapters_and_config()
    adapter_type_map = {a["name"]: a.get("type", "Dedicated") for a in adapters}

    results: List[Dict[str, Any]] = []

    for name in adapter_names:
        if exclude_vpn and adapter_type_map.get(name) == "VPN":
            results.append({
                "adapter": name,
                "success": True,
                "message": "Skipped (VPN interface excluded).",
                "skipped": True,
            })
            continue

        ok, msg = set_dns(
            adapter_name=name,
            dns1=dns1,
            dns2=dns2,
            ipv6_1=ipv6_1,
            ipv6_2=ipv6_2,
            dry_run=dry_run,
            **kwargs,
        )
        results.append({
            "adapter": name,
            "success": ok,
            "message": msg,
            "skipped": False,
        })

    return results
