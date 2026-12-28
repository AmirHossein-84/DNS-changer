"""
DNS Changer Pro - Command-Line Interface (CLI)
Strict argument parsing, headless automation, machine-readable JSON,
Dead-Man's switch safe rollback, and shell completions.
"""

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

import core
from core import benchmark, completions, leak_test, logging_utils, network, storage
from core.models import AppSettings
from ui.display import console


def create_parser() -> argparse.ArgumentParser:
    """Configures the strict command-line interface argument parser."""
    parser = argparse.ArgumentParser(
        prog="dns-changer",
        description="⚡ DNS Changer Pro - Cross-Platform Terminal DNS Switcher, Benchmark & Security Auditor (Windows / Linux / macOS)",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--version",
        "-v",
        action="store_true",
        help="Display version and platform information and exit",
    )
    parser.add_argument(
        "--set",
        "-s",
        metavar="TARGET",
        help="Apply DNS by preset number (e.g. 1), name (e.g. 'cloudflare', 'electro'), or IPv4/IPv6 ('1.1.1.1,1.0.0.1')",
    )
    parser.add_argument(
        "--ipv6",
        metavar="TARGET",
        help="Apply IPv6 DNS by preset name or IPv6 address(es) (standalone or combined with --set)",
    )
    parser.add_argument(
        "--clear-ipv6",
        action="store_true",
        help="Reset IPv6 DNS back to Automatic (DHCPv6/RA) without altering IPv4",
    )
    parser.add_argument(
        "--ipv6-mode",
        choices=["dual_stack", "clear_on_ipv4_only", "preserve"],
        default=None,
        help="Override IPv6 policy when applying DNS (dual_stack, clear_on_ipv4_only, preserve)",
    )
    parser.add_argument(
        "--auto-best",
        "-a",
        action="store_true",
        help="Silently benchmark all DNS servers and connect to the lowest latency provider",
    )
    parser.add_argument(
        "--clear",
        "--dhcp",
        action="store_true",
        help="Reset network adapter DNS back to Automatic (DHCP) and flush cache",
    )
    parser.add_argument(
        "--undo",
        "-u",
        action="store_true",
        help="Restore previously saved DNS configuration from history stack",
    )
    parser.add_argument(
        "--current",
        "-c",
        action="store_true",
        help="Output active DNS server IPs and matching provider profile",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Display adapter configuration, active DNS IPs, and provider profile",
    )
    parser.add_argument(
        "--leak-test",
        "-t",
        action="store_true",
        help="Run comprehensive DNS leak, hijacking, and query tampering security audit",
    )
    parser.add_argument(
        "--flush",
        "-f",
        action="store_true",
        help="Flush operating system DNS resolver cache",
    )
    parser.add_argument(
        "--benchmark",
        "-b",
        action="store_true",
        help="Run concurrent UDP DNS latency benchmark across all providers",
    )
    parser.add_argument(
        "--list",
        "-l",
        action="store_true",
        help="List available DNS presets and custom profiles",
    )
    parser.add_argument(
        "--adapter",
        metavar="NAME",
        help="Target a specific network adapter by name, device, or UUID",
    )
    parser.add_argument(
        "--all-adapters",
        action="store_true",
        help="Apply DNS configuration to all connected physical network adapters",
    )
    parser.add_argument(
        "--exclude-vpn",
        action="store_true",
        help="Exclude VPN and tunnel adapters when applying to all adapters",
    )
    parser.add_argument(
        "--doh",
        "--encrypted",
        action="store_true",
        help="Enable native encrypted DNS (DoH on Windows 11 / DoT on Linux)",
    )
    parser.add_argument(
        "--safe",
        dest="safe",
        action="store_true",
        default=None,
        help="Enable Dead-Man's Switch auto-rollback verification on DNS apply",
    )
    parser.add_argument(
        "--no-safe",
        dest="safe",
        action="store_false",
        help="Disable Dead-Man's Switch auto-rollback verification",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print exact operating system commands without modifying system state",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON and suppress interactive TUI styling",
    )
    parser.add_argument(
        "--category",
        "--tag",
        metavar="NAME",
        help="Filter presets by category or tag (e.g. gaming, anti-sanction, privacy, global)",
    )
    parser.add_argument(
        "--domain",
        metavar="DOMAIN",
        default="cloudflare.com",
        help="Target domain used for latency benchmark and connectivity tests",
    )
    parser.add_argument(
        "--watch",
        "-w",
        action="store_true",
        help="Run live DNS health monitor and auto-failover engine",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=30.0,
        help="Polling interval in seconds for --watch mode (default: 30)",
    )
    parser.add_argument(
        "--failover",
        action="store_true",
        help="Enable automatic failover to backup DNS in --watch mode",
    )
    parser.add_argument(
        "--export",
        metavar="FILE",
        help="Export custom DNS profiles, favorites, and settings to a JSON file",
    )
    parser.add_argument(
        "--import",
        dest="import_file",
        metavar="FILE",
        help="Import custom DNS profiles and settings from a JSON file",
    )
    parser.add_argument(
        "--completions",
        choices=["bash", "zsh", "powershell"],
        help="Generate shell autocompletion script and exit",
    )
    parser.add_argument(
        "--tui",
        action="store_true",
        help="Launch the optional advanced interactive Textual TUI",
    )
    parser.add_argument(
        "--theme",
        choices=["dark", "light"],
        default=None,
        help="Initial color theme for --tui mode (dark or light)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable verbose debug logging to stderr and file",
    )
    return parser


def handle_cli(args: Optional[List[str]] = None) -> bool:
    """
    Parses and handles CLI arguments.
    Returns True if a CLI command was processed (application should exit).
    Returns False if no CLI flags were passed (launch interactive TUI).
    """
    parser = create_parser()

    # If args is passed or sys.argv has flags, perform strict parsing
    raw_args = args if args is not None else sys.argv[1:]
    if not raw_args:
        return False

    parsed = parser.parse_args(raw_args)

    # Enable debug logging if requested
    if parsed.debug:
        logging_utils.setup_logging(debug=True)

    settings: AppSettings = storage.load_settings()

    # 1. Version flag
    if parsed.version:
        plat = "Windows" if sys.platform == "win32" else ("macOS" if sys.platform == "darwin" else "Linux")
        print(f"DNS Changer Pro v{core.__version__} ({plat})")
        sys.exit(0)

    # 2. Shell completions
    if parsed.completions:
        script = completions.generate_completion_script(parsed.completions)
        print(script)
        sys.exit(0)

    # 3. Export / Import Profiles
    if parsed.export:
        ok, msg = storage.export_profiles(parsed.export)
        if parsed.json:
            print(json.dumps({"success": ok, "message": msg, "file": parsed.export}))
        else:
            if ok:
                console.print(f"[bold green]✔ {msg}[/bold green]")
            else:
                console.print(f"[bold red]❌ {msg}[/bold red]")
        sys.exit(0 if ok else 1)

    if parsed.import_file:
        ok, msg = storage.import_profiles(parsed.import_file)
        if parsed.json:
            print(json.dumps({"success": ok, "message": msg, "file": parsed.import_file}))
        else:
            if ok:
                console.print(f"[bold green]✔ {msg}[/bold green]")
            else:
                console.print(f"[bold red]❌ {msg}[/bold red]")
        sys.exit(0 if ok else 1)

    # 4. List Presets
    if parsed.list:
        providers = storage.get_all_providers(category=parsed.category)
        if parsed.json:
            print(json.dumps([p for p in providers], indent=2))
        else:
            from ui import display
            display.print_quick_dns_grid(providers, favorites=storage.get_favorites())
        sys.exit(0)

    # 4.5 Optional Advanced Interactive Textual TUI (lazy-loaded)
    if parsed.tui:
        if not parsed.dry_run and not network.IS_LINUX and not network.is_admin():
            if network.elevate_privileges():
                return True

        target_adapter: Optional[str] = None
        if parsed.adapter:
            adapters, _, _ = network.get_all_adapters_and_config()
            target_lower = parsed.adapter.strip().lower()
            for a in adapters:
                if target_lower in (
                    a.get("name", "").lower(),
                    a.get("device", "").lower(),
                    a.get("uuid", "").lower(),
                ):
                    target_adapter = a["name"]
                    break
            if not target_adapter:
                avail = ", ".join(f"'{a['name']}'" for a in adapters)
                err_msg = f"Network adapter '{parsed.adapter}' not found. Available adapters: {avail}"
                console.print(f"[bold red]❌ Error: {err_msg}[/bold red]")
                sys.exit(1)

        try:
            from ui.tui import launch_tui
        except ImportError as exc:
            console.print(
                f"[bold red]❌ Textual TUI dependency is missing ({exc}). "
                "Install it with:[/bold red] [bold cyan]pip install textual[/bold cyan]"
            )
            sys.exit(1)

        launch_tui(
            initial_adapter=target_adapter,
            dry_run=parsed.dry_run,
            initial_theme=parsed.theme,
            initial_category=parsed.category,
        )
        sys.exit(0)

    # Check privilege requirement for mutating operations when not dry-run
    mutating = (
        parsed.set
        or parsed.ipv6
        or parsed.clear_ipv6
        or parsed.auto_best
        or parsed.clear
        or parsed.undo
        or parsed.flush
    )
    if mutating and not parsed.dry_run:
        if not network.IS_LINUX and not network.is_admin():
            if not network.elevate_privileges():
                err_msg = "Administrator privileges required to change DNS settings. Re-run as Administrator / sudo."
                if parsed.json:
                    print(json.dumps({"success": False, "error": err_msg}))
                else:
                    console.print(f"[bold red]❌ {err_msg}[/bold red]")
                sys.exit(1)
            return True

    # 5. Flush Resolver Cache
    if parsed.flush:
        ok, msg = network.flush_dns_cache(dry_run=parsed.dry_run)
        if parsed.json:
            print(json.dumps({"success": ok, "message": msg}))
        else:
            if ok:
                console.print(f"[bold green]✔ {msg}[/bold green]")
            else:
                console.print(f"[bold red]❌ {msg}[/bold red]")
        if not (parsed.set or parsed.ipv6 or parsed.clear_ipv6 or parsed.auto_best or parsed.clear or parsed.undo):
            sys.exit(0 if ok else 1)

    # Adapter discovery and validation (Bug #33)
    adapters, auto_primary, dns_configs = network.get_all_adapters_and_config()
    target_adapter = auto_primary

    if parsed.adapter:
        match_found = False
        target_lower = parsed.adapter.strip().lower()
        for a in adapters:
            name_val = a.get("name", "").lower()
            device_val = a.get("device", "").lower()
            uuid_val = a.get("uuid", "").lower()
            if target_lower in (name_val, device_val, uuid_val):
                target_adapter = a["name"]
                match_found = True
                break

        if not match_found:
            avail = ", ".join(f"'{a['name']}'" for a in adapters)
            err_msg = f"Network adapter '{parsed.adapter}' not found. Available adapters: {avail}"
            if parsed.json:
                print(json.dumps({"success": False, "error": err_msg}))
            else:
                console.print(f"[bold red]❌ Error: {err_msg}[/bold red]")
            sys.exit(1)
    elif not target_adapter and adapters:
        target_adapter = adapters[0]["name"]

    if not target_adapter and not adapters:
        err_msg = "No network adapters detected on this system."
        if parsed.json:
            print(json.dumps({"success": False, "error": err_msg}))
        else:
            console.print(f"[bold red]❌ Error: {err_msg}[/bold red]")
        sys.exit(1)

    # Determine safe rollback flag and effective IPv6 policy
    do_safe = settings.safe_rollback if parsed.safe is None else parsed.safe
    effective_ipv6_mode = parsed.ipv6_mode or settings.ipv6_mode

    def _target_all_adapter_names() -> List[str]:
        return [
            a["name"]
            for a in adapters
            if a.get("state") == "Connected" and not (parsed.exclude_vpn and a.get("type") == "VPN")
        ]

    # 6. Benchmark
    if parsed.benchmark:
        providers = storage.get_all_providers(category=parsed.category)
        if not parsed.json:
            console.print(f"[bold cyan]🚀 Benchmarking {len(providers)} DNS servers against '{parsed.domain}'...[/bold cyan]")
        results = benchmark.run_benchmark(providers, domain=parsed.domain, max_workers=32)
        if parsed.json:
            print(json.dumps(results, indent=2))
        else:
            from ui import display
            display.print_benchmark_table(results)
        sys.exit(0)

    # 7. Watch Mode
    if parsed.watch:
        from core import watcher
        if not parsed.json:
            console.print(f"[bold cyan]👁️ Watching adapter '{target_adapter}' (interval={parsed.interval}s, failover={parsed.failover})... Press Ctrl+C to stop.[/bold cyan]")

        def on_watch_tick(tdata: Dict[str, Any]) -> None:
            if parsed.json:
                print(json.dumps(tdata))
            else:
                lat = f"{tdata['latency_ms']}ms" if tdata['latency_ms'] is not None else "TIMEOUT"
                status_color = "green" if tdata['status'] == "ok" else "red"
                console.print(f"[{status_color}]●[/{status_color}] [{tdata['status'].upper()}] Latency: {lat} | DNS: {tdata['servers']}")
                if tdata.get("failover_event"):
                    console.print(f"[bold yellow]⚡ {tdata['failover_event']}[/bold yellow]")

        try:
            watcher.watch_dns(
                adapter_name=target_adapter,
                interval=parsed.interval,
                auto_failover=parsed.failover,
                on_tick=on_watch_tick,
            )
        except KeyboardInterrupt:
            if not parsed.json:
                console.print("\n[bold yellow]Watcher stopped by user.[/bold yellow]")
        sys.exit(0)

    # 8. Undo DNS configuration
    if parsed.undo:
        prev_dns = storage.get_previous_dns(target_adapter) if parsed.dry_run else storage.pop_dns_history(target_adapter)
        if not prev_dns:
            err_msg = f"No previous DNS history recorded for adapter '{target_adapter}'."
            if parsed.json:
                print(json.dumps({"success": False, "error": err_msg}))
            else:
                console.print(f"[bold red]❌ {err_msg}[/bold red]")
            sys.exit(1)

        ok, msg = network.restore_dns_state(target_adapter, prev_dns, dry_run=parsed.dry_run)

        if parsed.json:
            print(json.dumps({"success": ok, "message": msg, "restored_state": prev_dns}))
        else:
            if ok:
                console.print(f"[bold green]✔ Restored previous DNS for '{target_adapter}': {msg}[/bold green]")
            else:
                console.print(f"[bold red]❌ Failed to restore previous DNS: {msg}[/bold red]")
        sys.exit(0 if ok else 1)

    # 9. Clear / Reset to DHCP (or IPv6-only reset)
    if parsed.clear:
        if parsed.all_adapters:
            target_names = _target_all_adapter_names()
            results = []
            for name in target_names:
                cur_dns = dns_configs.get(name) or network.get_current_dns(name)
                if not parsed.dry_run:
                    storage.push_dns_history(name, cur_dns)
                ok, msg = network.clear_dns(name, dry_run=parsed.dry_run)
                results.append({"adapter": name, "success": ok, "message": msg})
            if parsed.json:
                print(json.dumps(results, indent=2))
            else:
                for r in results:
                    status_str = "[bold green]✔[/bold green]" if r["success"] else "[bold red]❌[/bold red]"
                    console.print(f"{status_str} {r['adapter']}: {r['message']}")
            sys.exit(0)
        else:
            cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
            if not parsed.dry_run:
                storage.push_dns_history(target_adapter, cur_dns)
            ok, msg = network.clear_dns(target_adapter, dry_run=parsed.dry_run)
            if parsed.json:
                print(json.dumps({"success": ok, "message": msg, "adapter": target_adapter}))
            else:
                if ok:
                    console.print(f"[bold green]✔ DNS reset to Automatic (DHCP) for '{target_adapter}' & cache flushed.[/bold green]")
                else:
                    console.print(f"[bold red]❌ {msg}[/bold red]")
            sys.exit(0 if ok else 1)

    if parsed.clear_ipv6:
        if parsed.all_adapters:
            target_names = _target_all_adapter_names()
            results = []
            for name in target_names:
                cur_dns = dns_configs.get(name) or network.get_current_dns(name)
                if not parsed.dry_run:
                    storage.push_dns_history(name, cur_dns)
                ok, msg = network.clear_dns_v6(name, dry_run=parsed.dry_run)
                results.append({"adapter": name, "success": ok, "message": msg})
            if parsed.json:
                print(json.dumps(results, indent=2))
            else:
                for r in results:
                    status_str = "[bold green]✔[/bold green]" if r["success"] else "[bold red]❌[/bold red]"
                    console.print(f"{status_str} {r['adapter']}: {r['message']}")
            sys.exit(0 if all(r["success"] for r in results) else 1)
        else:
            cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
            if not parsed.dry_run:
                storage.push_dns_history(target_adapter, cur_dns)
            ok, msg = network.clear_dns_v6(target_adapter, dry_run=parsed.dry_run)
            if parsed.json:
                print(json.dumps({"success": ok, "message": msg, "adapter": target_adapter}))
            else:
                if ok:
                    console.print(f"[bold green]✔ {msg}[/bold green]")
                else:
                    console.print(f"[bold red]❌ {msg}[/bold red]")
            sys.exit(0 if ok else 1)

    # 10. Auto-Best DNS
    if parsed.auto_best:
        providers = storage.get_all_providers(category=parsed.category)
        if not parsed.json:
            console.print(f"[bold cyan]🚀 Benchmarking {len(providers)} DNS servers to find the fastest...[/bold cyan]")
        bench_results = benchmark.run_benchmark(providers, domain=parsed.domain, max_workers=32)
        valid_results = [r for r in bench_results if r["status"] == "ok" and r["latency"] is not None]

        if not valid_results:
            err_msg = "No DNS servers responded successfully to UDP query benchmark."
            if parsed.json:
                print(json.dumps({"success": False, "error": err_msg}))
            else:
                console.print(f"[bold red]❌ {err_msg}[/bold red]")
            sys.exit(1)

        fastest = valid_results[0]
        target_provider = fastest["provider"]

        cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
        if not parsed.dry_run:
            storage.push_dns_history(target_adapter, cur_dns)
            storage.record_recent_provider(target_provider["name"])

        ok, msg, rolled_back = network.apply_dns_safe(
            adapter_name=target_adapter,
            dns1=target_provider.get("dns1") or None,
            dns2=target_provider.get("dns2") or None,
            ipv6_1=target_provider.get("ipv6_1") or None,
            ipv6_2=target_provider.get("ipv6_2") or None,
            ipv6_mode=effective_ipv6_mode,
            previous_dns=cur_dns,
            verify=do_safe,
            dry_run=parsed.dry_run,
            enable_encrypted=parsed.doh,
            doh_url=target_provider.get("doh_url"),
            dot_host=target_provider.get("dot_host"),
        )

        if parsed.json:
            print(json.dumps({
                "success": ok,
                "provider": target_provider["name"],
                "latency_ms": fastest["latency"],
                "adapter": target_adapter,
                "message": msg,
                "rolled_back": rolled_back,
            }))
        else:
            if ok:
                console.print(
                    f"[bold green]✔ Auto-Connected to Fastest: [bold white]{target_provider['name']}[/bold white] "
                    f"({fastest['latency']}ms) on [bold cyan]{target_adapter}[/bold cyan] & cache flushed.[/bold green]"
                )
            else:
                console.print(f"[bold red]❌ {msg}[/bold red]")

        if not parsed.leak_test:
            sys.exit(0 if ok else 1)

    # 11. Set Specific DNS (--set and/or --ipv6)
    if parsed.set or parsed.ipv6:
        all_provs = storage.get_all_providers()
        target_prov: Optional[Dict[str, Any]] = None
        v6_override_prov: Optional[Dict[str, Any]] = None

        if parsed.set:
            target_prov = storage.find_provider_by_query(parsed.set, all_provs)
            if not target_prov:
                err_msg = f"Could not find any DNS preset or valid IP matching '{parsed.set}'."
                if parsed.json:
                    print(json.dumps({"success": False, "error": err_msg}))
                else:
                    console.print(f"[bold red]❌ Error: {err_msg}[/bold red]")
                sys.exit(1)

        if parsed.ipv6:
            v6_override_prov = storage.find_provider_by_query(parsed.ipv6, all_provs)
            if not v6_override_prov or not v6_override_prov.get("ipv6_1"):
                err_msg = (
                    f"Provider '{v6_override_prov['name']}' has no IPv6 DNS addresses configured."
                    if v6_override_prov
                    else f"Could not find any IPv6 DNS preset or valid IPv6 address matching '{parsed.ipv6}'."
                )
                if parsed.json:
                    print(json.dumps({"success": False, "error": err_msg}))
                else:
                    console.print(f"[bold red]❌ Error: {err_msg}[/bold red]")
                sys.exit(1)

        if target_prov:
            apply_name = target_prov["name"]
            dns1 = target_prov.get("dns1") or None
            dns2 = target_prov.get("dns2") or None
            ipv6_1 = (v6_override_prov.get("ipv6_1") if v6_override_prov else target_prov.get("ipv6_1")) or None
            ipv6_2 = (v6_override_prov.get("ipv6_2") if v6_override_prov else target_prov.get("ipv6_2")) or None
            doh_url = target_prov.get("doh_url")
            dot_host = target_prov.get("dot_host")
            apply_v6_mode = effective_ipv6_mode
        else:
            assert v6_override_prov is not None
            apply_name = v6_override_prov["name"]
            dns1 = None
            dns2 = None
            ipv6_1 = v6_override_prov.get("ipv6_1") or None
            ipv6_2 = v6_override_prov.get("ipv6_2") or None
            doh_url = v6_override_prov.get("doh_url")
            dot_host = v6_override_prov.get("dot_host")
            apply_v6_mode = "dual_stack"

        if parsed.all_adapters:
            target_names = _target_all_adapter_names()
            results = []
            for name in target_names:
                cur_dns = dns_configs.get(name) or network.get_current_dns(name)
                if not parsed.dry_run:
                    storage.push_dns_history(name, cur_dns)
                ok, msg, rolled_back = network.apply_dns_safe(
                    adapter_name=name,
                    dns1=dns1,
                    dns2=dns2,
                    ipv6_1=ipv6_1,
                    ipv6_2=ipv6_2,
                    ipv6_mode=apply_v6_mode,
                    previous_dns=cur_dns,
                    verify=do_safe,
                    dry_run=parsed.dry_run,
                    enable_encrypted=parsed.doh,
                    doh_url=doh_url,
                    dot_host=dot_host,
                )
                results.append({"adapter": name, "success": ok, "message": msg, "rolled_back": rolled_back})
            if not parsed.dry_run:
                storage.record_recent_provider(apply_name)
            if parsed.json:
                print(json.dumps(results, indent=2))
            else:
                for r in results:
                    st_icon = "[bold green]✔[/bold green]" if r["success"] else "[bold red]❌[/bold red]"
                    console.print(f"{st_icon} {r['adapter']}: {r['message']}")
            ok = all(r["success"] for r in results)
        else:
            cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
            if not parsed.dry_run:
                storage.push_dns_history(target_adapter, cur_dns)
                storage.record_recent_provider(apply_name)

            ok, msg, rolled_back = network.apply_dns_safe(
                adapter_name=target_adapter,
                dns1=dns1,
                dns2=dns2,
                ipv6_1=ipv6_1,
                ipv6_2=ipv6_2,
                ipv6_mode=apply_v6_mode,
                previous_dns=cur_dns,
                verify=do_safe,
                dry_run=parsed.dry_run,
                enable_encrypted=parsed.doh,
                doh_url=doh_url,
                dot_host=dot_host,
            )

            if parsed.json:
                print(json.dumps({
                    "success": ok,
                    "provider": apply_name,
                    "dns1": dns1 or "",
                    "dns2": dns2 or "",
                    "ipv6_1": ipv6_1 or "",
                    "ipv6_2": ipv6_2 or "",
                    "adapter": target_adapter,
                    "message": msg,
                    "rolled_back": rolled_back,
                }))
            else:
                if ok:
                    console.print(
                        f"[bold green]✔ Applied [bold white]{apply_name}[/bold white] "
                        f"on [bold cyan]{target_adapter}[/bold cyan]: {msg}[/bold green]"
                    )
                else:
                    console.print(f"[bold red]❌ {msg}[/bold red]")

        if not parsed.leak_test:
            sys.exit(0 if ok else 1)

    # 12. Current DNS
    if parsed.current:
        cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
        servers = cur_dns.get("servers", [])
        v6_servers = cur_dns.get("ipv6_servers", [])
        is_router_default = cur_dns.get("is_router_default", False)
        match = storage.match_dns_provider_details(servers, ipv6_ips=v6_servers)

        if parsed.json:
            print(json.dumps({
                "adapter": target_adapter,
                "servers": servers,
                "ipv6_servers": v6_servers,
                "static_ipv6_servers": cur_dns.get("static_ipv6_servers", []),
                "ipv6_enabled": cur_dns.get("ipv6_enabled", True),
                "is_dhcp": cur_dns.get("is_dhcp", True),
                "is_static": cur_dns.get("is_static", False),
                "is_v6_static": cur_dns.get("is_v6_static", False),
                "is_router_default": is_router_default,
                "provider": match["name"] if match else None,
                "provider_index": match["index"] if match else None,
            }, indent=2))
        else:
            v6_suffix = f"  |  IPv6: {', '.join(v6_servers)}" if v6_servers else ("  |  IPv6: Disabled" if cur_dns.get("ipv6_enabled") is False else "")
            if match:
                idx_str = f"[bold yellow][#{match['index']} • {match['category']}][/bold yellow]"
                ips_str = ", ".join(servers) if servers else "DHCP (v4)"
                console.print(
                    f"[bold cyan]Adapter:[/bold cyan] [bold white]{target_adapter}[/bold white]  |  "
                    f"[bold magenta]{match['name']}[/bold magenta] {idx_str}  |  "
                    f"[bold green]{ips_str}[/bold green][dim green]{v6_suffix}[/dim green]"
                )
            elif (not servers or is_router_default) and not v6_servers:
                console.print(
                    f"[bold cyan]Adapter:[/bold cyan] [bold white]{target_adapter}[/bold white]  |  "
                    f"[italic yellow]Automatic (DHCP / Router Default)[/italic yellow]  |  "
                    f"[dim]No static DNS configured{v6_suffix}[/dim]"
                )
            else:
                ips_str = ", ".join(servers) if servers else "None (v4 DHCP)"
                config_type = "Static Custom DNS" if cur_dns.get("is_static") or cur_dns.get("is_v6_static") else "DHCP Assigned DNS"
                console.print(
                    f"[bold cyan]Adapter:[/bold cyan] [bold white]{target_adapter}[/bold white]  |  "
                    f"[dim]{config_type}[/dim]  |  "
                    f"[bold green]{ips_str}[/bold green][dim green]{v6_suffix}[/dim green]"
                )
        sys.exit(0)

    # 13. Status
    if parsed.status:
        cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
        servers = cur_dns.get("servers", [])
        v6_servers = cur_dns.get("ipv6_servers", [])
        is_router_default = cur_dns.get("is_router_default", False)
        match = storage.match_dns_provider_details(servers, ipv6_ips=v6_servers)
        provider_name = f"{match['name']} [#{match['index']}]" if match else ("Router Default" if is_router_default else "Custom Profile")
        dhcp_str = "DHCP (Automatic)" if cur_dns.get("is_dhcp") else "Static"
        v6_enabled = cur_dns.get("ipv6_enabled", True)

        if parsed.json:
            print(json.dumps({
                "adapter": target_adapter,
                "status": dhcp_str,
                "servers": servers,
                "ipv6_servers": v6_servers,
                "static_ipv6_servers": cur_dns.get("static_ipv6_servers", []),
                "ipv6_enabled": v6_enabled,
                "is_v6_static": cur_dns.get("is_v6_static", False),
                "profile": provider_name,
                "ips": cur_dns.get("ips", []),
                "gateways": cur_dns.get("gateways", []),
            }, indent=2))
        else:
            servers_str = ", ".join(servers) or "None (Router Default)"
            if not v6_enabled:
                v6_str = "Disabled / Unavailable on Adapter"
            else:
                v6_str = ", ".join(v6_servers) or "Automatic (DHCPv6 / RA)"
            console.print(f"[bold cyan]Adapter:     [/bold cyan] [bold white]{target_adapter}[/bold white]")
            console.print(f"[bold cyan]Status:      [/bold cyan] [bold yellow]{dhcp_str}[/bold yellow]")
            console.print(f"[bold cyan]IPv4 Servers:[/bold cyan] [bold green]{servers_str}[/bold green]")
            console.print(f"[bold cyan]IPv6 Servers:[/bold cyan] [bold green]{v6_str}[/bold green]")
            console.print(f"[bold cyan]Profile:     [/bold cyan] [bold magenta]{provider_name}[/bold magenta]")
        sys.exit(0)

    # 14. Leak Test (chained after set / auto-best, or standalone)
    if parsed.leak_test:
        cur_dns = dns_configs.get(target_adapter) or network.get_current_dns(target_adapter)
        servers = cur_dns.get("servers", [])
        v6_servers = cur_dns.get("ipv6_servers", [])
        if not parsed.json:
            console.print(f"[bold cyan]🕵️ Auditing DNS integrity and leak posture on '{target_adapter}'...[/bold cyan]")
        report = leak_test.run_dns_leak_audit(target_adapter, servers, ipv6_dns=v6_servers)
        if parsed.json:
            print(json.dumps(report, indent=2))
        else:
            from ui import display
            display.print_leak_test_report(report)
        sys.exit(0)

    return True
