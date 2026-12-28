"""
DNS Changer Pro - UI Display Components
Rich terminal rendering, responsive layouts, NO_COLOR/TTY safe,
dynamic OS banner, latency bars, and security reports.
"""

import os
import sys
from typing import Any, Dict, List, Optional

from rich.align import Align
from rich.box import ROUNDED, SIMPLE_HEAVY
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

import core

# Configure standard streams for UTF-8 support on Windows
if sys.platform == "win32":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if sys.stderr and hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# Initialize console without forcing terminal, respecting NO_COLOR, redirects, and pipes
console = Console()


def icon(unicode_str: str, ascii_str: str) -> str:
    """Returns unicode icon if console supports UTF-8, else returns clean ASCII fallback."""
    enc = getattr(console, "encoding", "") or sys.getdefaultencoding() or ""
    if "utf" in enc.lower():
        return unicode_str
    return ascii_str


def init_console_window(target_cols: int = 120, target_lines: int = 34):
    """
    Initializes terminal window geometry on legacy terminals.
    Skips resizing if running inside modern terminal environments (Windows Terminal, tmux, kitty, etc.).
    """
    modern_env_vars = (
        "WT_SESSION",
        "TERM_PROGRAM",
        "TMUX",
        "KITTY_WINDOW_ID",
        "ALACRITTY_LOG",
        "HYPRLAND_INSTANCE_SIGNATURE",
        "KONSOLE_VERSION",
        "GNOME_TERMINAL_SCREEN",
    )
    if any(var in os.environ for var in modern_env_vars):
        return

    if not sys.stdout.isatty():
        return

    if sys.platform == "win32":
        try:
            os.system(f"mode con: cols={target_cols} lines={target_lines}")
        except Exception:
            pass
        adjust_console_font(target_height=18)
    elif sys.platform == "darwin":
        try:
            sys.stdout.write(f"\x1b[8;{target_lines};{target_cols}t")
            sys.stdout.flush()
        except Exception:
            pass


def adjust_console_font(target_height: int = 18):
    """Slightly increases legacy Windows console font size for legibility."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        class COORD(ctypes.Structure):
            _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

        class CONSOLE_FONT_INFOEX(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_ulong),
                ("nFont", ctypes.c_ulong),
                ("dwFontSize", COORD),
                ("FontFamily", ctypes.c_uint),
                ("FontWeight", ctypes.c_uint),
                ("FaceName", ctypes.c_wchar * 32),
            ]

        STD_OUTPUT_HANDLE = -11
        handle = ctypes.windll.kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        font_info = CONSOLE_FONT_INFOEX()
        font_info.cbSize = ctypes.sizeof(CONSOLE_FONT_INFOEX)

        if ctypes.windll.kernel32.GetCurrentConsoleFontEx(handle, False, ctypes.byref(font_info)):
            font_info.dwFontSize.X = 0
            font_info.dwFontSize.Y = target_height
            ctypes.windll.kernel32.SetCurrentConsoleFontEx(handle, False, ctypes.byref(font_info))
    except Exception:
        pass


def clear_screen():
    """Clears the console screen cleanly via Rich."""
    console.clear()


def print_banner():
    """Renders the top branding banner dynamically showing active OS and version."""
    if sys.platform == "win32":
        os_label = "Windows Native"
    elif sys.platform == "darwin":
        os_label = "macOS Native"
    else:
        os_label = "Linux Native"

    banner_text = Text()
    banner_text.append(f"{icon('⚡', '[*]')} DNS CHANGER PRO v{core.__version__} {icon('⚡', '[*]')}", style="bold cyan")
    banner_text.append(f"   Cross-Platform DNS Switcher & Security Auditor • {os_label}", style="dim white")

    panel = Panel(
        Align.center(banner_text),
        box=ROUNDED,
        border_style="cyan",
        padding=(0, 1),
    )
    console.print(panel)


def print_status_card(
    adapter_name: str,
    current_dns: Dict[str, Any],
    provider_name: Optional[str] = None,
    is_elevated: bool = True,
    previous_dns: Optional[Dict[str, Any]] = None,
    history_depth: int = 0,
    active_ip: Optional[str] = None,
    ipv6_mode: str = "dual_stack",
):
    """
    Renders live system status panel displaying interface, privileges, IPv4/IPv6 DNS, and undo stack.
    """
    table = Table.grid(padding=(0, 3), expand=True)
    table.add_column(justify="left")
    table.add_column(justify="right")

    iface_icon = icon("📶", "[W]") if any(w in adapter_name.lower() for w in ("wi-fi", "wireless", "wlan")) else icon("🔌", "[E]")
    ip_display = f" ({active_ip})" if active_ip else ""
    adapter_str = f"{iface_icon} [bold cyan]{adapter_name}{ip_display}[/bold cyan]"

    # Normalize privilege display
    if is_elevated:
        admin_str = f"{icon('🛡️', '[+]')} [bold green]Root / Administrator[/bold green]"
    elif sys.platform.startswith("linux"):
        admin_str = f"{icon('🔑', '[*]')} [bold cyan]User (Polkit Managed)[/bold cyan]"
    else:
        admin_str = f"{icon('⚠️', '[!]')} [bold yellow]Standard User[/bold yellow]"

    table.add_row(
        f"[bold white]Interface:[/bold white] {adapter_str}",
        f"[bold white]Privileges:[/bold white] {admin_str}",
    )

    # IPv4 Configured DNS & Profile Name
    servers = current_dns.get("servers", [])
    is_router_default = current_dns.get("is_router_default", False)

    if not servers or (is_router_default and not provider_name):
        dns_display = "[italic yellow]Automatic (DHCP / Router Default)[/italic yellow]"
    else:
        dns_display = "  |  ".join(f"[bold green]{ip}[/bold green]" for ip in servers)

    profile_marker = icon("●", "*")
    profile_str = (
        f"{profile_marker} [bold magenta]{provider_name}[/bold magenta]"
        if provider_name
        else ("[dim]Router Default[/dim]" if is_router_default else "[dim]Custom Profile[/dim]")
    )
    table.add_row(
        f"[bold white]IPv4 DNS:[/bold white] {dns_display}",
        f"[bold white]Profile:[/bold white] {profile_str}",
    )

    # IPv6 DNS row
    ipv6_enabled = current_dns.get("ipv6_enabled", True)
    ipv6_servers = current_dns.get("ipv6_servers", [])
    is_v6_static = current_dns.get("is_v6_static", bool(current_dns.get("static_ipv6_servers")))
    mode_labels = {
        "dual_stack": "Dual-Stack",
        "clear_on_ipv4_only": "Clear on IPv4-Only",
        "preserve": "Preserve IPv6",
    }
    mode_label = mode_labels.get(ipv6_mode, ipv6_mode)

    if not ipv6_enabled:
        v6_str = "[dim yellow]Disabled / Unavailable on Adapter[/dim yellow]"
        v6_status_str = "[dim]IPv4 Only[/dim]"
    elif ipv6_servers:
        v6_color = "bold green" if is_v6_static else "dim green"
        v6_str = "  |  ".join(f"[{v6_color}]{ip}[/{v6_color}]" for ip in ipv6_servers[:2])
        v6_kind = "Static IPv6" if is_v6_static else "Auto / DHCPv6"
        v6_status_str = f"[dim cyan]{v6_kind} • {mode_label}[/dim cyan]"
    else:
        v6_str = "[italic yellow]Automatic (DHCPv6 / RA)[/italic yellow]"
        v6_status_str = f"[dim]{mode_label}[/dim]"
    table.add_row(
        f"[bold white]IPv6 DNS:[/bold white] {v6_str}",
        v6_status_str,
    )

    # Undo stack status row
    if previous_dns:
        prev_v4 = previous_dns.get("servers", [])
        prev_v6 = previous_dns.get("ipv6_servers", [])
        prev_parts: List[str] = []
        if prev_v4:
            prev_parts.append(", ".join(prev_v4))
        if prev_v6:
            prev_parts.append("IPv6: " + ", ".join(prev_v6[:2]))
        prev_str = " | ".join(prev_parts) if prev_parts else "Automatic (DHCP)"
        depth_info = f"{history_depth} in history • " if history_depth > 1 else ""
        table.add_row(
            f"[bold yellow]Previous DNS:[/bold yellow] [dim cyan]{prev_str}[/dim cyan]",
            f"[dim yellow]({depth_info}[U] Undo)[/dim yellow]",
        )

    panel = Panel(
        table,
        title=f"[bold yellow]{icon('📡', '[*]')} Live System Status[/bold yellow]",
        box=ROUNDED,
        border_style="blue",
        padding=(0, 1),
    )
    console.print(panel)


def print_quick_dns_grid(
    providers: List[Dict[str, Any]],
    favorites: Optional[List[str]] = None,
    active_provider_name: Optional[str] = None,
    filter_label: Optional[str] = None,
):
    """
    Renders DNS servers in a responsive grid.
    If terminal width >= 105: 2 columns (6 subcolumns).
    If terminal width < 105: crisp 1-column layout.
    Highlights active provider and displays pinned favorites at top.
    """
    if favorites is None:
        favorites = []

    width = console.size.width
    use_two_columns = width >= 105

    title_text = f"Available DNS Providers ({len(providers)})"
    if filter_label:
        title_text += f" • Filter: {filter_label} [G to change]"

    table = Table(
        title=title_text,
        box=ROUNDED,
        border_style="bright_blue",
        header_style="bold yellow",
        expand=True,
    )

    star_icon = icon("⭐", "*")
    active_icon = icon("●", ">")

    if use_two_columns:
        table.add_column("#", justify="right", style="bold cyan", no_wrap=True)
        table.add_column("Provider Name", style="bold white", no_wrap=True, ratio=3)
        table.add_column("Primary IP", style="green", no_wrap=True, ratio=2)
        table.add_column("#", justify="right", style="bold cyan", no_wrap=True)
        table.add_column("Provider Name", style="bold white", no_wrap=True, ratio=3)
        table.add_column("Primary IP", style="green", no_wrap=True, ratio=2)

        half = (len(providers) + 1) // 2
        for i in range(half):
            p1 = providers[i]
            idx1 = i + 1
            is_fav1 = p1["name"] in favorites
            is_act1 = active_provider_name and p1["name"].lower() == active_provider_name.lower()

            star1 = f"{star_icon} " if is_fav1 else ""
            act1 = f"[bold green]{active_icon} [/bold green]" if is_act1 else ""
            name1_style = "bold green" if is_act1 else ("bold white" if is_fav1 else "white")
            name1 = f"{act1}{star1}[{name1_style}]{p1['name']}[/{name1_style}]"

            idx2_num = i + half
            if idx2_num < len(providers):
                p2 = providers[idx2_num]
                idx2 = idx2_num + 1
                is_fav2 = p2["name"] in favorites
                is_act2 = active_provider_name and p2["name"].lower() == active_provider_name.lower()

                star2 = f"{star_icon} " if is_fav2 else ""
                act2 = f"[bold green]{active_icon} [/bold green]" if is_act2 else ""
                name2_style = "bold green" if is_act2 else ("bold white" if is_fav2 else "white")
                name2 = f"{act2}{star2}[{name2_style}]{p2['name']}[/{name2_style}]"

                table.add_row(
                    f"{idx1}.", name1, p1.get("dns1") or p1.get("ipv6_1", ""),
                    f"{idx2}.", name2, p2.get("dns1") or p2.get("ipv6_1", ""),
                )
            else:
                table.add_row(f"{idx1}.", name1, p1.get("dns1") or p1.get("ipv6_1", ""), "", "", "")
    else:
        # Compact 1-column layout for narrower terminals
        table.add_column("#", justify="right", style="bold cyan", width=4)
        table.add_column("Provider Name", style="bold white", no_wrap=True, ratio=3)
        table.add_column("Primary IP", style="green", no_wrap=True, ratio=2)
        table.add_column("Category / Badge", style="dim cyan", no_wrap=True, ratio=2)

        for i, p in enumerate(providers, 1):
            is_fav = p["name"] in favorites
            is_act = active_provider_name and p["name"].lower() == active_provider_name.lower()
            star = f"{star_icon} " if is_fav else ""
            act = f"[bold green]{active_icon} [/bold green]" if is_act else ""
            name_style = "bold green" if is_act else ("bold white" if is_fav else "white")
            name_str = f"{act}{star}[{name_style}]{p['name']}[/{name_style}]"
            badge_str = p.get("badge") or p.get("category", "")
            table.add_row(f"{i}.", name_str, p.get("dns1") or p.get("ipv6_1", ""), badge_str)

    console.print(table)

    # Clean 2-line grouped hotkey bar
    hotkey_table = Table.grid(expand=True, padding=(0, 2))
    hotkey_table.add_column(justify="center")

    line1 = Text()
    line1.append("0. Reset DHCP", style="bold green")
    line1.append("  •  ", style="dim white")
    line1.append("1-N / Name / IP: Apply", style="bold cyan")
    line1.append("  •  ", style="dim white")
    line1.append("[V] IPv6", style="bold cyan")
    line1.append("  •  ", style="dim white")
    line1.append("[U] Undo", style="bold yellow")
    line1.append("  •  ", style="dim white")
    line1.append("[B] Benchmark", style="bold cyan")
    line1.append("  •  ", style="dim white")
    line1.append("[L] Leak Test", style="bold magenta")
    line1.append("  •  ", style="dim white")
    line1.append("[W] Watch", style="bold cyan")

    line2 = Text()
    line2.append("[P] Fav Pin", style="bold yellow")
    line2.append("  •  ", style="dim white")
    line2.append("[G] Filter", style="bold green")
    line2.append("  •  ", style="dim white")
    line2.append("[M] Custom Profiles", style="bold cyan")
    line2.append("  •  ", style="dim white")
    line2.append("[S] Adapter", style="bold cyan")
    line2.append("  •  ", style="dim white")
    line2.append("[F] Flush", style="bold cyan")
    line2.append("  •  ", style="dim white")
    line2.append("[O] Settings", style="bold yellow")
    line2.append("  •  ", style="dim white")
    line2.append("[T] TUI", style="bold magenta")
    line2.append("  •  ", style="dim white")
    line2.append("[Q] Exit", style="bold red")

    hotkey_table.add_row(line1)
    hotkey_table.add_row(line2)

    console.print(
        Panel(
            hotkey_table,
            box=SIMPLE_HEAVY,
            border_style="yellow",
            padding=(0, 1),
        )
    )


def print_current_dns_inspector(
    adapter_name: str,
    current_dns: Dict[str, Any],
    match_info: Optional[Dict[str, Any]],
):
    """Renders details card for current active DNS and preset match."""
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold white", justify="right")
    table.add_column()

    iface_icon = icon("📶", "[W]") if "wi-fi" in adapter_name.lower() or "wireless" in adapter_name.lower() else icon("🔌", "[E]")
    table.add_row("Network Adapter:", f"{iface_icon} [bold cyan]{adapter_name}[/bold cyan]")

    servers = current_dns.get("servers", [])
    ipv6_servers = current_dns.get("ipv6_servers", [])
    ipv6_enabled = current_dns.get("ipv6_enabled", True)
    is_v6_static = current_dns.get("is_v6_static", bool(current_dns.get("static_ipv6_servers")))
    is_router_default = current_dns.get("is_router_default", False)
    is_static = current_dns.get("is_static", False)

    if match_info:
        dns_str = "  |  ".join(f"[bold green]{ip}[/bold green]" for ip in servers) if servers else "[italic yellow]Automatic (DHCP)[/italic yellow]"
        table.add_row("DNS Configuration:", "[bold green]Active DNS Profile[/bold green]")
        table.add_row("IPv4 Server(s):", dns_str)
        if not ipv6_enabled:
            table.add_row("IPv6 Server(s):", "[dim yellow]Disabled / Unavailable on Adapter[/dim yellow]")
        elif ipv6_servers:
            v6_label = "Static" if is_v6_static else "Auto / DHCPv6"
            table.add_row("IPv6 Server(s):", "  |  ".join(f"[bold green]{ip}[/bold green]" for ip in ipv6_servers) + f" [dim]({v6_label})[/dim]")
        else:
            table.add_row("IPv6 Server(s):", "[dim]Automatic (DHCPv6 / RA)[/dim]")
        table.add_row("Provider Name:", f"{icon('✨', '[*]')} [bold magenta]{match_info['name']}[/bold magenta]")
        table.add_row("Preset Number:", f"[bold yellow]Preset #{match_info['index']}[/bold yellow]")
        table.add_row("Category:", f"[cyan]{match_info.get('category', 'General')}[/cyan]")
        if match_info.get("badge"):
            table.add_row("Badge:", f"[dim cyan]{match_info['badge']}[/dim cyan]")
        if match_info.get("desc"):
            table.add_row("Description:", f"[dim white]{match_info['desc']}[/dim white]")
    elif (not servers or is_router_default) and not ipv6_servers:
        table.add_row("DNS Configuration:", "[italic yellow]Automatic (DHCP / Router Default)[/italic yellow]")
        table.add_row("IPv4 Server(s):", "[dim]Assigned automatically by local router/gateway[/dim]")
        table.add_row("IPv6 Server(s):", "[dim yellow]Disabled / Unavailable[/dim yellow]" if not ipv6_enabled else "[dim]Automatic (DHCPv6 / RA)[/dim]")
        table.add_row("Matching Preset:", "[dim]None (Default DHCP)[/dim]")
    else:
        dns_str = "  |  ".join(f"[bold green]{ip}[/bold green]" for ip in servers) if servers else "[italic yellow]Automatic (DHCP)[/italic yellow]"
        config_type = "Static DNS" if (is_static or is_v6_static) else "DHCP Assigned DNS"
        table.add_row("DNS Configuration:", f"[bold green]{config_type}[/bold green]")
        table.add_row("IPv4 Server(s):", dns_str)
        if not ipv6_enabled:
            table.add_row("IPv6 Server(s):", "[dim yellow]Disabled / Unavailable on Adapter[/dim yellow]")
        elif ipv6_servers:
            table.add_row("IPv6 Server(s):", "  |  ".join(f"[bold green]{ip}[/bold green]" for ip in ipv6_servers))
        else:
            table.add_row("IPv6 Server(s):", "[dim]Automatic (DHCPv6 / RA)[/dim]")
        table.add_row("Matching Preset:", "[dim yellow]Custom / Unrecognized Provider[/dim yellow]")

    console.print()
    console.print(
        Panel(
            table,
            title=f"[bold yellow]{icon('🔍', '[*]')} Active DNS Configuration Inspector[/bold yellow]",
            box=ROUNDED,
            border_style="cyan",
            padding=(1, 2),
        )
    )
    console.print()


def _format_latency_bar(latency: Optional[float], max_lat: float = 200.0, bar_width: int = 10) -> str:
    """Renders a color-coded visual latency bar (████░░░░░░)."""
    if latency is None:
        return "[dim red]" + "░" * bar_width + "[/dim red]"

    ratio = min(1.0, max(0.05, latency / max_lat))
    filled = int(round(ratio * bar_width))
    empty = bar_width - filled

    if latency < 45.0:
        bar_color = "green"
    elif latency < 100.0:
        bar_color = "yellow"
    else:
        bar_color = "red"

    return f"[{bar_color}]{'█' * filled}[/{bar_color}][dim]{'░' * empty}[/dim]"


def print_benchmark_table(results: List[Dict[str, Any]]):
    """
    Displays DNS benchmark results with latency bars, packet loss percentage, and fastest highlight.
    """
    table = Table(
        title=f"{icon('🚀', '[*]')} DNS Query Benchmark Results (Fastest to Slowest)",
        box=ROUNDED,
        border_style="cyan",
        header_style="bold magenta",
        title_style="bold yellow",
    )

    table.add_column("#", justify="center", style="dim", width=4)
    table.add_column("Status", justify="center", width=12)
    table.add_column("Provider Name", style="bold white", no_wrap=True)
    table.add_column("Category", style="cyan", no_wrap=True)
    table.add_column("Latency Bar", justify="center", width=12)
    table.add_column("Loss", justify="right", width=6)
    table.add_column("Latency", justify="right", width=10)

    for i, res in enumerate(results, 1):
        status = res.get("status", "timeout")
        latency = res.get("latency")
        loss = res.get("packet_loss_pct", 100.0)
        loss_str = f"{int(loss)}%"

        if i == 1 and status == "ok":
            badge = f"[bold green]{icon('👑', '#1')} FASTEST[/bold green]"
        elif status == "ok" and latency is not None:
            if latency < 45:
                badge = f"[bold green]{icon('⚡', '[F]')} FAST[/bold green]"
            elif latency < 100:
                badge = f"[bold yellow]{icon('✔', '[OK]')} OK[/bold yellow]"
            else:
                badge = f"[bold red]{icon('⚠', '[S]')} SLOW[/bold red]"
        else:
            badge = f"[dim red]{icon('✖', '[X]')} FAIL[/dim red]"

        lat_str = f"{latency:.1f} ms" if latency is not None else "[dim red]Timed out[/dim red]"
        bar_str = _format_latency_bar(latency)

        table.add_row(
            str(i),
            badge,
            res["name"],
            res.get("category", "General"),
            bar_str,
            loss_str,
            lat_str,
        )

    console.print()
    console.print(table)
    console.print()


def print_leak_test_report(report: Dict[str, Any]):
    """
    Displays the DNS leak, hijack, and tampering audit security report.
    Handles all 5 states: SECURE, WARNING, LEAK_RISK, UNREACHABLE, COMPROMISED.
    """
    score = report.get("security_score", "SECURE")
    if score == "SECURE":
        badge = f"{icon('🛡️', '[OK]')} [bold green]SECURE (Clean & Untampered)[/bold green]"
        border_color = "green"
    elif score == "WARNING":
        badge = f"{icon('⚠️', '[!]')} [bold yellow]WARNING (NXDOMAIN Hijacking Detected)[/bold yellow]"
        border_color = "yellow"
    elif score == "LEAK_RISK":
        badge = f"{icon('⚠️', '[!]')} [bold yellow]LEAK RISK (Resolver Mismatch / IPv6 Risk)[/bold yellow]"
        border_color = "yellow"
    elif score == "UNREACHABLE":
        badge = f"{icon('⚠️', '[?]')} [bold yellow]UNREACHABLE (DNS Server Did Not Respond)[/bold yellow]"
        border_color = "yellow"
    else:  # COMPROMISED
        badge = f"{icon('🔴', '[!]')} [bold red]COMPROMISED (DNS Interception / Tampering Detected)[/bold red]"
        border_color = "red"

    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold white", justify="right")
    table.add_column()

    table.add_row("Target Adapter:", f"[bold cyan]{report['adapter']}[/bold cyan]")
    servers_str = ", ".join(report.get("configured_dns", [])) or "None / DHCP"
    table.add_row("Configured IPv4 DNS:", f"[bold green]{servers_str}[/bold green]")
    v6_servers = report.get("ipv6_dns", [])
    if v6_servers:
        table.add_row("Configured IPv6 DNS:", f"[dim green]{', '.join(v6_servers)}[/dim green]")
    table.add_row("Security Posture:", badge)

    resp_str = f"[bold green]{icon('✔', '[OK]')} Responsive[/bold green]" if report.get("resolver_responsive") else f"[bold red]{icon('✖', '[X]')} No Response[/bold red]"
    table.add_row("Resolver Health:", resp_str)

    # Egress Resolver Identification
    cfg_egress = report.get("configured_resolver_egress") or "Unresolved"
    sys_egress = report.get("system_resolver_egress") or "Unresolved"
    table.add_row("Configured Resolver Egress:", f"[cyan]{cfg_egress}[/cyan]")
    table.add_row("OS System Resolver Egress:", f"[cyan]{sys_egress}[/cyan]")

    # NXDOMAIN status
    nx_status = report.get("nxdomain_status", "clean")
    if nx_status == "hijacked":
        nx_str = f"[bold red]{icon('✖', '[X]')} Hijacked! Injected: {', '.join(report.get('nxdomain_details') or [])}[/bold red]"
    elif nx_status == "unreachable":
        nx_str = f"[dim yellow]{icon('⚠️', '[?]')} Unreachable / Timed Out[/dim yellow]"
    else:
        nx_str = f"[bold green]{icon('✔', '[OK]')} Clean (Standard NXDOMAIN behavior)[/bold green]"
    table.add_row("NXDOMAIN Hijacking:", nx_str)

    # Domain tampering status
    tamper_status = report.get("tampering_status", "clean")
    if tamper_status == "tampered":
        tamper_str = f"[bold red]{icon('✖', '[X]')} Tampered! Known query results rewritten[/bold red]"
    elif tamper_status == "unreachable":
        tamper_str = f"[dim yellow]{icon('⚠️', '[?]')} Unreachable / Timed Out[/dim yellow]"
    else:
        tamper_str = f"[bold green]{icon('✔', '[OK]')} Clean (Authentic query signatures)[/bold green]"
    table.add_row("Query Tampering:", tamper_str)

    if report.get("warnings"):
        table.add_row("", "")
        table.add_row("[bold yellow]Security Warnings:[/bold yellow]", "")
        for w in report["warnings"]:
            table.add_row("•", f"[dim yellow]{w}[/dim yellow]")

    console.print()
    console.print(
        Panel(
            table,
            title=f"[bold cyan]{icon('🕵️', '[*]')} DNS Leak & Security Audit Report[/bold cyan]",
            box=ROUNDED,
            border_style=border_color,
            padding=(1, 2),
        )
    )
    console.print()


def print_success(message: str):
    """Prints a styled success alert."""
    console.print(f"\n[bold green]{icon('✔', '[OK]')} SUCCESS:[/bold green] {message}\n")


def print_error(message: str):
    """Prints a styled error alert."""
    console.print(f"\n[bold red]{icon('✖', '[ERR]')} ERROR:[/bold red] {message}\n")


def print_warning(message: str):
    """Prints a styled warning alert."""
    console.print(f"\n[bold yellow]{icon('⚠', '[!]')} WARNING:[/bold yellow] {message}\n")


def print_info(message: str):
    """Prints a styled info alert."""
    console.print(f"\n[bold cyan]{icon('ℹ', '[i]')} INFO:[/bold cyan] {message}\n")
