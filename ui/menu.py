"""
DNS Changer Pro - Interactive Menu & TUI Controller
Unified TUI: direct fuzzy search/IP entry, category filter, options,
custom profiles with IPv6 & DoH, live watch mode, and safe auto-rollback.
"""

import time
from typing import Any, Dict, List, Optional

from core import benchmark, leak_test, network, storage
from core.models import AppSettings, is_valid_ipv4, is_valid_ipv6
from ui import display
from ui.display import console


def _apply_provider_with_spinner(
    adapter_name: str,
    provider: Dict[str, Any],
    current_dns: Dict[str, Any],
    settings: AppSettings,
    ipv6_only: bool = False,
) -> bool:
    """Applies DNS provider settings with a live spinner, safe rollback, and feedback."""
    dns1 = None if ipv6_only else (provider.get("dns1") or None)
    dns2 = None if ipv6_only else (provider.get("dns2") or None)
    ipv6_1 = provider.get("ipv6_1") or None
    ipv6_2 = provider.get("ipv6_2") or None
    doh_url = provider.get("doh_url")
    dot_host = provider.get("dot_host")
    effective_v6_mode = "dual_stack" if ipv6_only else settings.ipv6_mode

    # Save to history stack before modifying
    storage.push_dns_history(adapter_name, current_dns)
    storage.record_recent_provider(provider["name"])

    with console.status("[bold cyan]Applying DNS, flushing cache & verifying connectivity...[/bold cyan]"):
        ok, msg, rolled_back = network.apply_dns_safe(
            adapter_name=adapter_name,
            dns1=dns1,
            dns2=dns2,
            ipv6_1=ipv6_1,
            ipv6_2=ipv6_2,
            ipv6_mode=effective_v6_mode,
            previous_dns=current_dns,
            verify=settings.safe_rollback,
            enable_encrypted=bool(doh_url or dot_host),
            doh_url=doh_url,
            dot_host=dot_host,
        )

    if ok:
        display.print_success(
            f"Applied [bold white]{provider['name']}[/bold white] on [bold cyan]{adapter_name}[/bold cyan]: {msg}"
        )
        return True
    else:
        if rolled_back:
            display.print_warning(msg)
        else:
            display.print_error(msg)
        time.sleep(2.0)
        return False


def handle_quick_input(
    providers: List[Dict[str, Any]],
    active_adapter: str,
    current_dns: Dict[str, Any],
    active_filter: Optional[str] = None,
) -> str:
    """
    Supercharged main prompt:
    - 0: Reset to DHCP
    - 1..N: Numbered preset
    - Raw IP: '1.1.1.1' or '1.1.1.1, 1.0.0.1' or IPv6 -> applies directly!
    - Fuzzy/Name: 'elect', 'cloud', 'quad9' -> applies exact or shows select!
    - Hotkeys: V, U, P, C, L, B, M, S, F, G, W, O, Q
    """
    settings = storage.load_settings()
    total = len(providers)
    filter_hint = f" [Filter: {active_filter}]" if active_filter else ""

    try:
        raw = console.input(
            f"\n[bold cyan]👉 Enter DNS number [bold yellow][0-{total}][/bold yellow], Name, IP, or Hotkey{filter_hint}: [/bold cyan]"
        ).strip()
    except (KeyboardInterrupt, EOFError):
        return "exit"

    if not raw:
        return "continue"

    cmd = raw.lower()

    # 1. Reset to DHCP
    if raw == "0" or cmd in ("dhcp", "reset"):
        storage.push_dns_history(active_adapter, current_dns)
        with console.status("[bold cyan]Resetting DNS to Automatic (DHCP)...[/bold cyan]"):
            ok, msg = network.clear_dns(active_adapter)
        if ok:
            display.print_success(f"DNS reset to Automatic (DHCP) for '{active_adapter}' & cache flushed!")
            if settings.auto_exit_after_apply:
                return "exit_success"
            time.sleep(1.2)
            return "refresh"
        else:
            display.print_error(msg)
            time.sleep(2.0)
            return "continue"

    # 2. Numbered Preset
    if raw.isdigit():
        val = int(raw)
        if 1 <= val <= total:
            target = providers[val - 1]
            success = _apply_provider_with_spinner(active_adapter, target, current_dns, settings)
            if success:
                if settings.auto_exit_after_apply:
                    return "exit_success"
                time.sleep(1.2)
                return "refresh"
            return "continue"
        else:
            display.print_warning(f"Number out of range. Please enter 0 to {total}.")
            time.sleep(1.0)
            return "continue"

    # 3. Hotkeys
    if cmd == "u":
        prev = storage.pop_dns_history(active_adapter)
        if not prev:
            display.print_warning(f"No previous DNS history saved for '{active_adapter}'.")
            time.sleep(1.5)
            return "continue"

        with console.status("[bold cyan]Reverting to previous DNS state...[/bold cyan]"):
            ok, msg = network.restore_dns_state(active_adapter, prev)

        if ok:
            display.print_success(f"Reverted '{active_adapter}' to previous DNS ({msg})!")
        else:
            display.print_error(f"Failed to revert DNS: {msg}")
        time.sleep(1.5)
        return "refresh"

    elif cmd == "v":
        changed = handle_ipv6_menu(active_adapter, current_dns)
        return "refresh" if changed else "continue"

    elif cmd == "p":
        handle_pin_favorites(storage.get_all_providers(pin_favorites=False))
        return "refresh"

    elif cmd == "c":
        handle_current_dns_inspector(active_adapter, current_dns)
        return "continue"

    elif cmd == "l":
        handle_leak_test(active_adapter, current_dns)
        return "continue"

    elif cmd == "b":
        handle_benchmark(active_adapter, current_dns)
        return "refresh"

    elif cmd == "m":
        handle_custom_dns_mgr()
        return "refresh"

    elif cmd == "s":
        new_adapter = handle_switch_adapter(active_adapter)
        return f"switch:{new_adapter}"

    elif cmd == "f":
        ok, msg = network.flush_dns_cache()
        if ok:
            display.print_success("DNS resolver cache flushed successfully.")
        else:
            display.print_error(f"Failed to flush cache: {msg}")
        time.sleep(1.2)
        return "continue"

    elif cmd == "g":
        new_filter = handle_category_filter(active_filter)
        return f"filter:{new_filter}"

    elif cmd == "w":
        handle_watch_mode(active_adapter)
        return "continue"

    elif cmd == "o":
        handle_settings_menu()
        return "refresh"

    elif cmd in ("t", "tui"):
        try:
            from ui.tui import launch_tui
        except ImportError as exc:
            display.print_error(f"Textual TUI dependency missing ({exc}). Install with: pip install textual")
            time.sleep(2.0)
            return "continue"
        launch_tui(initial_adapter=active_adapter)
        return "refresh"

    elif cmd in ("q", "exit", "quit"):
        return "exit"

    # 4. Direct IP or Provider Name resolution
    target = storage.find_provider_by_query(raw, providers)
    if not target:
        # Check against all unpinned providers if filtered
        target = storage.find_provider_by_query(raw, storage.get_all_providers())

    if target:
        success = _apply_provider_with_spinner(active_adapter, target, current_dns, settings)
        if success:
            if settings.auto_exit_after_apply:
                return "exit_success"
            time.sleep(1.2)
            return "refresh"
        return "continue"

    # 5. Multiple Partial Matches Selection
    all_provs = storage.get_all_providers()
    q_low = raw.lower()
    matches = [p for p in all_provs if q_low in p["name"].lower() or any(q_low in t for t in p.get("tags", []))]
    if len(matches) > 1:
        import questionary
        choices = [
            questionary.Choice(f"{p['name']} ({p.get('dns1') or p.get('ipv6_1', '')}) • {p.get('category')}", value=p)
            for p in matches
        ]
        choices.append(questionary.Choice("⬅️ Cancel", value=None))
        picked = questionary.select("Multiple matching providers found. Choose one:", choices=choices).ask()
        if picked:
            success = _apply_provider_with_spinner(active_adapter, picked, current_dns, settings)
            if success:
                if settings.auto_exit_after_apply:
                    return "exit_success"
                time.sleep(1.2)
                return "refresh"
            return "continue"

    display.print_warning(f"Unrecognized command or provider '{raw}'. Enter a DNS number, provider name, IP, or hotkey.")
    time.sleep(1.2)
    return "continue"


def handle_current_dns_inspector(adapter_name: str, current_dns: Dict[str, Any]):
    """Displays dedicated current DNS details card and matching preset name."""
    match = storage.match_dns_provider_details(
        current_dns.get("servers", []),
        ipv6_ips=current_dns.get("ipv6_servers", []),
    )
    display.print_current_dns_inspector(adapter_name, current_dns, match)
    try:
        import questionary
        questionary.press_any_key_to_continue("Press any key to return to main menu...").ask()
    except Exception:
        input("Press Enter to return to main menu...")


def handle_leak_test(adapter_name: str, current_dns: Dict[str, Any]):
    """Runs DNS leak and tampering detection test."""
    import questionary
    from rich.progress import Progress, SpinnerColumn, TextColumn

    display.print_info(f"Auditing DNS privacy and integrity on '{adapter_name}'...")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=display.console,
    ) as progress:
        progress.add_task("[cyan]Running DNS Leak, Egress IP & NXDOMAIN Hijack Audit...", total=None)
        report = leak_test.run_dns_leak_audit(
            adapter_name,
            current_dns.get("servers", []),
            ipv6_dns=current_dns.get("ipv6_servers", []),
        )

    display.print_leak_test_report(report)
    try:
        questionary.press_any_key_to_continue("Press any key to return to main menu...").ask()
    except Exception:
        input("Press Enter to return to main menu...")


def handle_pin_favorites(providers: List[Dict[str, Any]]):
    """Allows pinning / unpinning providers as favorites."""
    import questionary

    while True:
        favorites = storage.get_favorites()
        choices = []
        for p in providers:
            is_fav = p["name"] in favorites
            star = "⭐ [Pinned]" if is_fav else "⚪"
            choices.append(questionary.Choice(f"{star} {p['name']} ({p.get('dns1') or p.get('ipv6_1', '')})", value=p["name"]))
        choices.append(questionary.Choice("⬅️ Done", value="done"))

        picked = questionary.select("Toggle Favorite / Pin Status:", choices=choices).ask()
        if not picked or picked == "done":
            break
        storage.toggle_favorite(picked)


def handle_benchmark(adapter_name: str, current_dns: Optional[Dict[str, Any]] = None):
    """Runs concurrent DNS speed tests and presents sorted table and auto-connect option."""
    import questionary
    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

    settings = storage.load_settings()
    providers = storage.get_all_providers()
    display.print_info(f"Testing real UDP query latency for {len(providers)} DNS servers against '{settings.benchmark_domain}'...")

    results: List[Dict[str, Any]] = []
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=display.console,
    ) as progress:
        task_id = progress.add_task("[cyan]Benchmarking DNS resolution...", total=len(providers))

        def on_progress(done: int, total: int, current_item: Dict[str, Any]):
            name = current_item.get("name", "DNS")
            progress.update(task_id, completed=done, description=f"[cyan]Testing {name}...")

        results = benchmark.run_benchmark(
            providers,
            domain=settings.benchmark_domain,
            progress_callback=on_progress,
            max_workers=32,
        )

    display.print_benchmark_table(results)

    valid_results = [r for r in results if r.get("status") == "ok" and r.get("latency") is not None]
    if not valid_results:
        display.print_warning("No DNS servers responded successfully to query resolution.")
        questionary.press_any_key_to_continue("Press any key to continue...").ask()
        return

    fastest = valid_results[0]
    choices = [
        questionary.Choice(
            title=[
                ("fg:#ffd700 bold", "⚡ Connect to Fastest: "),
                ("bold", f"{fastest['name']} "),
                ("fg:#00ff88 bold", f"({fastest['latency']} ms)"),
            ],
            value=fastest["provider"],
        ),
        questionary.Choice("🔍 Choose another server from results", value="choose"),
        questionary.Choice("⬅️ Back to Main Screen", value="back"),
    ]

    action = questionary.select("Benchmark Options:", choices=choices).ask()
    if not action or action == "back":
        return

    target = fastest["provider"]
    if action == "choose":
        choice_list = []
        for rank, r in enumerate(valid_results, 1):
            lat = r["latency"]
            badge = "⚡" if lat < 45 else ("✔ " if lat < 100 else "⚠ ")
            lat_str = f"[{lat:>5.1f} ms]"
            name_str = f"{r['name']:<24}"
            cat_str = f"• {r.get('category', 'General'):<22}"
            ip_str = f"{r['dns1']:<15}"

            formatted_title = [
                ("fg:#5bc0be bold", f"{rank:>2}. {badge} "),
                ("fg:#00ff88 bold", f"{lat_str}  "),
                ("bold", f"{name_str}  "),
                ("fg:#888888", f"{cat_str}  "),
                ("fg:#00e5ff", f"{ip_str}"),
            ]
            choice_list.append(questionary.Choice(title=formatted_title, value=r["provider"]))

        choice_list.append(questionary.Choice("⬅️ Cancel / Back", value=None))
        picked = questionary.select("Select DNS Server from Benchmark Results:", choices=choice_list).ask()
        if not picked:
            return
        target = picked

    if current_dns:
        _apply_provider_with_spinner(adapter_name, target, current_dns, settings)


def handle_ipv6_menu(adapter_name: str, current_dns: Dict[str, Any]) -> bool:
    """Dedicated interactive IPv6 DNS management menu (apply, custom, reset, policy)."""
    import questionary

    settings = storage.load_settings()
    v6_enabled = current_dns.get("ipv6_enabled", network.has_ipv6_enabled(adapter_name))
    v6_servers = current_dns.get("ipv6_servers", [])
    v6_status = ", ".join(v6_servers) if v6_servers else ("Automatic (DHCPv6 / RA)" if v6_enabled else "Disabled on Adapter")

    display.print_info(
        f"IPv6 Status on '[bold cyan]{adapter_name}[/bold cyan]': {v6_status}  |  Policy: [bold yellow]{settings.ipv6_mode}[/bold yellow]"
    )
    if not v6_enabled:
        display.print_warning(
            f"IPv6 is currently disabled or unavailable on '{adapter_name}'. "
            "IPv4 DNS will remain unaffected; enable IPv6 on the adapter to apply IPv6 servers."
        )

    v6_providers = [p for p in storage.get_all_providers() if p.get("ipv6_1")]
    choices = [
        questionary.Choice("🌐 Apply IPv6-Only from Built-in / Custom Profile (keeps current IPv4)", value="preset_v6_only"),
        questionary.Choice("🔀 Apply Dual-Stack Profile (IPv4 + IPv6)", value="preset_dual"),
        questionary.Choice("✏️ Enter Custom IPv6 DNS Addresses", value="custom_v6"),
        questionary.Choice("🔄 Reset IPv6 DNS to Automatic (DHCPv6 / RA)", value="clear_v6"),
        questionary.Choice(f"⚙️ Cycle IPv6 Policy (Current: {settings.ipv6_mode})", value="cycle_mode"),
        questionary.Choice("⬅️ Back to Main Screen", value="back"),
    ]

    action = questionary.select("IPv6 DNS Manager:", choices=choices).ask()
    if not action or action == "back":
        return False

    if action in ("preset_v6_only", "preset_dual"):
        if not v6_providers:
            display.print_warning("No profiles with IPv6 addresses are currently available.")
            time.sleep(1.5)
            return False
        prov_choices = [
            questionary.Choice(f"{p['name']} ({p['ipv6_1']})", value=p)
            for p in v6_providers
        ]
        prov_choices.append(questionary.Choice("⬅️ Cancel", value=None))
        picked = questionary.select("Select IPv6 Provider:", choices=prov_choices).ask()
        if not picked:
            return False
        return _apply_provider_with_spinner(
            adapter_name,
            picked,
            current_dns,
            settings,
            ipv6_only=(action == "preset_v6_only"),
        )

    elif action == "custom_v6":
        v6_1 = questionary.text(
            "Enter Primary IPv6 DNS (e.g. 2606:4700:4700::1111):",
            validate=lambda text: True if is_valid_ipv6(text) else "Please enter a valid IPv6 address",
        ).ask()
        if not v6_1:
            return False
        v6_2 = questionary.text(
            "Enter Secondary IPv6 DNS (Optional, press Enter to skip):",
            validate=lambda text: True if not text.strip() or is_valid_ipv6(text) else "Please enter a valid IPv6 address or leave blank",
        ).ask()
        custom_v6_prov = {
            "name": f"Custom IPv6 ({v6_1.strip()})",
            "dns1": "",
            "dns2": "",
            "ipv6_1": v6_1.strip(),
            "ipv6_2": v6_2.strip() if v6_2 else "",
        }
        return _apply_provider_with_spinner(
            adapter_name,
            custom_v6_prov,
            current_dns,
            settings,
            ipv6_only=True,
        )

    elif action == "clear_v6":
        storage.push_dns_history(adapter_name, current_dns)
        with console.status("[bold cyan]Resetting IPv6 DNS to Automatic (DHCPv6)...[/bold cyan]"):
            ok, msg = network.clear_dns_v6(adapter_name)
        if ok:
            display.print_success(msg)
            time.sleep(1.2)
            return True
        display.print_error(msg)
        time.sleep(2.0)
        return False

    elif action == "cycle_mode":
        modes = ["dual_stack", "clear_on_ipv4_only", "preserve"]
        curr_idx = modes.index(settings.ipv6_mode) if settings.ipv6_mode in modes else 0
        settings.ipv6_mode = modes[(curr_idx + 1) % len(modes)]
        storage.save_settings(settings)
        display.print_success(f"IPv6 policy updated to: {settings.ipv6_mode}")
        time.sleep(1.0)
        return True

    return False


def handle_custom_dns_mgr():
    """Add, Edit, Remove, Export, and Import custom user DNS profiles."""
    import questionary

    while True:
        customs = storage.load_custom_dns()
        choices = [
            questionary.Choice("➕ Add New Custom DNS Profile", value="add"),
        ]
        if customs:
            choices.append(questionary.Choice(f"✏️ Edit Custom Profile ({len(customs)} configured)", value="edit"))
            choices.append(questionary.Choice(f"🗑️ Remove Custom DNS Profile ({len(customs)} configured)", value="remove"))
        choices.append(questionary.Choice("📤 Export Custom Profiles to JSON", value="export"))
        choices.append(questionary.Choice("📥 Import Custom Profiles from JSON", value="import"))
        choices.append(questionary.Choice("⬅️ Back to Main Screen", value="back"))

        action = questionary.select("Custom DNS Manager:", choices=choices).ask()
        if not action or action == "back":
            break

        if action == "add":
            name = questionary.text("Enter Provider Name (e.g. My NextDNS):").ask()
            if not name or not name.strip():
                continue

            dns1 = questionary.text(
                "Enter Primary IPv4 DNS (Optional if adding IPv6-only, press Enter to skip):",
                validate=lambda text: True if not text.strip() or is_valid_ipv4(text) else "Please enter a valid IPv4 address (e.g. 1.1.1.1) or leave blank",
            ).ask()
            if dns1 is None:
                continue

            dns2 = ""
            if dns1.strip():
                dns2 = questionary.text(
                    "Enter Secondary IPv4 DNS (Optional, press Enter to skip):",
                    validate=lambda text: True if not text.strip() or is_valid_ipv4(text) else "Please enter a valid IPv4 or leave blank",
                ).ask() or ""

            ipv6_1 = questionary.text(
                "Enter Primary IPv6 DNS (Required if IPv4 skipped, else optional):",
                validate=lambda text: (
                    True
                    if (is_valid_ipv6(text) if not dns1.strip() else (not text.strip() or is_valid_ipv6(text)))
                    else "Please enter a valid IPv6 address"
                ),
            ).ask()
            if ipv6_1 is None:
                continue

            ipv6_2 = questionary.text(
                "Enter Secondary IPv6 DNS (Optional, press Enter to skip):",
                validate=lambda text: True if not text.strip() or is_valid_ipv6(text) else "Please enter a valid IPv6 address or leave blank",
            ).ask()

            doh_url = questionary.text("Enter DoH URL (Optional, e.g. https://dns.example.com/dns-query):").ask()
            desc = questionary.text("Enter Description (Optional):").ask() or "User Custom DNS"

            saved = storage.add_custom_dns(
                name=name.strip(),
                dns1=dns1.strip(),
                dns2=dns2.strip() if dns2 else None,
                desc=desc.strip(),
                ipv6_1=ipv6_1.strip() if ipv6_1 else None,
                ipv6_2=ipv6_2.strip() if ipv6_2 else None,
                doh_url=doh_url.strip() if doh_url else None,
            )
            if saved:
                display.print_success(f"Custom DNS profile '{name}' saved successfully!")
            else:
                display.print_error("Failed to save custom profile: provide at least one valid IPv4 or IPv6 DNS.")
            time.sleep(1.2)

        elif action == "edit":
            edit_choices = [
                questionary.Choice(f"{c['name']} ({c.get('dns1') or c.get('ipv6_1', '')})", value=c)
                for c in customs
            ]
            edit_choices.append(questionary.Choice("⬅️ Cancel", value=None))
            target_profile = questionary.select("Select profile to edit:", choices=edit_choices).ask()
            if not target_profile:
                continue

            old_name = target_profile["name"]
            new_name = questionary.text("Profile Name:", default=old_name).ask() or old_name
            new_dns1 = questionary.text(
                "Primary IPv4 (blank for IPv6-only):",
                default=target_profile.get("dns1", ""),
                validate=lambda text: True if not text.strip() or is_valid_ipv4(text) else "Invalid IPv4",
            ).ask()
            if new_dns1 is None:
                continue
            new_dns2 = questionary.text(
                "Secondary IPv4:",
                default=target_profile.get("dns2", ""),
                validate=lambda text: True if not text.strip() or is_valid_ipv4(text) else "Invalid IPv4",
            ).ask() or ""
            new_v6_1 = questionary.text(
                "Primary IPv6:",
                default=target_profile.get("ipv6_1", ""),
                validate=lambda text: (
                    True
                    if (is_valid_ipv6(text) if not new_dns1.strip() else (not text.strip() or is_valid_ipv6(text)))
                    else "Invalid IPv6"
                ),
            ).ask()
            if new_v6_1 is None:
                continue
            new_v6_2 = questionary.text(
                "Secondary IPv6:",
                default=target_profile.get("ipv6_2", ""),
                validate=lambda text: True if not text.strip() or is_valid_ipv6(text) else "Invalid IPv6",
            ).ask() or ""
            new_doh = questionary.text("DoH URL:", default=target_profile.get("doh_url", "")).ask() or ""
            new_desc = questionary.text("Description:", default=target_profile.get("desc", "")).ask() or ""

            storage.update_custom_dns(
                old_name=old_name,
                name=new_name.strip(),
                dns1=new_dns1.strip(),
                dns2=new_dns2.strip() if new_dns2 else None,
                desc=new_desc.strip(),
                ipv6_1=new_v6_1.strip() if new_v6_1 else None,
                ipv6_2=new_v6_2.strip() if new_v6_2 else None,
                doh_url=new_doh.strip() if new_doh else None,
            )
            display.print_success(f"Updated profile '{new_name}' successfully!")
            time.sleep(1.2)

        elif action == "remove":
            remove_choices = [
                questionary.Choice(f"{c['name']} ({c.get('dns1') or c.get('ipv6_1', '')})", value=c["name"])
                for c in customs
            ]
            remove_choices.append(questionary.Choice("⬅️ Cancel", value=None))
            to_remove = questionary.select("Select custom profile to delete:", choices=remove_choices).ask()
            if to_remove:
                storage.remove_custom_dns(to_remove)
                display.print_success(f"Removed custom profile '{to_remove}'.")
                time.sleep(1.2)

        elif action == "export":
            path = questionary.text("Export JSON filepath:", default="dns_profiles.json").ask()
            if path:
                ok, msg = storage.export_profiles(path.strip())
                if ok:
                    display.print_success(msg)
                else:
                    display.print_error(msg)
                time.sleep(1.5)

        elif action == "import":
            path = questionary.text("Import JSON filepath:", default="dns_profiles.json").ask()
            if path:
                ok, msg = storage.import_profiles(path.strip())
                if ok:
                    display.print_success(msg)
                else:
                    display.print_error(msg)
                time.sleep(1.5)


def handle_category_filter(current_filter: Optional[str] = None) -> Optional[str]:
    """Allows selecting a category or tag filter for the provider grid."""
    import questionary

    choices = [
        questionary.Choice("All Providers (No Filter)", value="all"),
        questionary.Choice("⭐ Pinned Favorites", value="favorites"),
        questionary.Choice("🕒 Recently Used", value="recents"),
        questionary.Choice("⚡ Anti-Sanction & Bypass (Iran)", value="Anti-Sanction & Bypass"),
        questionary.Choice("🎮 Gaming & Low Ping", value="gaming"),
        questionary.Choice("🌐 Global & Fast Anycast", value="Global & Fast"),
        questionary.Choice("🛡️ Privacy & Security", value="Privacy & Security"),
        questionary.Choice("🚫 AdBlock & Malware Protection", value="adblock"),
        questionary.Choice("⭐ User Custom Profiles", value="Custom"),
    ]

    picked = questionary.select("Select Provider Filter:", choices=choices).ask()
    if not picked or picked == "all":
        return None
    return picked


def handle_switch_adapter(current_adapter: str) -> str:
    """Lets user select another active adapter or batch-apply to all adapters."""
    import questionary

    adapters, _, dns_configs = network.get_all_adapters_and_config()
    if not adapters:
        display.print_error("No network adapters detected on this machine.")
        time.sleep(1.5)
        return current_adapter

    choices = []
    for a in adapters:
        name = a["name"]
        cfg = dns_configs.get(name, {})
        status_icon = "🟢" if a.get("state", "").lower() == "connected" else "⚪"
        is_cur = " [Active]" if name.lower() == current_adapter.lower() else ""
        ips = f" ({cfg.get('ips')[0]})" if cfg.get("ips") else ""
        label = f"{status_icon} {name}{ips} • {a.get('type', 'Dedicated')}{is_cur}"
        choices.append(questionary.Choice(label, value=name))

    choices.append(questionary.Choice("⬅️ Cancel", value=current_adapter))

    new_iface = questionary.select("Select Network Adapter:", choices=choices).ask()
    if new_iface and new_iface != current_adapter:
        display.print_success(f"Switched active adapter to: {new_iface}")
        time.sleep(1.0)
        return new_iface
    return current_adapter


def handle_watch_mode(adapter_name: str):
    """Runs live watch health monitor in the TUI."""
    from rich.box import ROUNDED
    from rich.live import Live
    from rich.table import Table

    from core import watcher

    settings = storage.load_settings()
    display.print_info(f"Starting DNS Watcher on '{adapter_name}'... Press Ctrl+C to stop.")

    def make_watch_table(ticks: List[Dict[str, Any]]) -> Table:
        table = Table(title=f"👁️ DNS Live Health Monitor • {adapter_name}", box=ROUNDED, border_style="cyan")
        table.add_column("Time", justify="center", width=10)
        table.add_column("Status", justify="center", width=12)
        table.add_column("Latency", justify="right", width=10)
        table.add_column("DNS Servers", style="bold green")
        table.add_column("Notes / Failover", style="dim yellow")

        for t in ticks[-10:]:
            time_str = time.strftime("%H:%M:%S", time.localtime(t["timestamp"]))
            status_badge = "[bold green]✔ OK[/bold green]" if t["status"] == "ok" else "[bold red]✖ FAIL[/bold red]"
            lat_str = f"{t['latency_ms']:.1f} ms" if t["latency_ms"] is not None else "TIMEOUT"
            servers_str = ", ".join(t.get("servers", [])) or "None"
            note = t.get("failover_event") or ""
            table.add_row(time_str, status_badge, lat_str, servers_str, note)
        return table

    tick_history: List[Dict[str, Any]] = []

    try:
        with Live(make_watch_table([]), refresh_per_second=2, console=display.console) as live:
            def on_tick(data: Dict[str, Any]):
                tick_history.append(data)
                live.update(make_watch_table(tick_history))

            watcher.watch_dns(
                adapter_name=adapter_name,
                interval=float(settings.watch_interval_sec),
                threshold_ms=float(settings.watch_failover_threshold_ms),
                auto_failover=False,
                on_tick=on_tick,
            )
    except KeyboardInterrupt:
        display.print_info("Watch mode stopped.")
        time.sleep(1.0)


def handle_settings_menu():
    """Configures application settings (auto-exit, safe rollback, ipv6 mode, benchmark domain)."""
    import questionary

    while True:
        settings = storage.load_settings()
        exit_str = "Enabled" if settings.auto_exit_after_apply else "Disabled"
        safe_str = "Enabled (Auto-Rollback on failure)" if settings.safe_rollback else "Disabled"
        v6_str = settings.ipv6_mode

        choices = [
            questionary.Choice(f"⚡ Auto-Exit After Apply: {exit_str}", value="toggle_exit"),
            questionary.Choice(f"🛡️ Dead-Man's Switch (Safe Rollback): {safe_str}", value="toggle_safe"),
            questionary.Choice(f"🌐 IPv6 Mode: {v6_str}", value="cycle_v6"),
            questionary.Choice(f"🎯 Benchmark Query Domain: {settings.benchmark_domain}", value="edit_domain"),
            questionary.Choice("⬅️ Save & Back to Main Screen", value="back"),
        ]

        action = questionary.select("Settings & Preferences:", choices=choices).ask()
        if not action or action == "back":
            break

        if action == "toggle_exit":
            settings.auto_exit_after_apply = not settings.auto_exit_after_apply
            storage.save_settings(settings)

        elif action == "toggle_safe":
            settings.safe_rollback = not settings.safe_rollback
            storage.save_settings(settings)

        elif action == "cycle_v6":
            modes = ["dual_stack", "clear_on_ipv4_only", "preserve"]
            curr_idx = modes.index(settings.ipv6_mode) if settings.ipv6_mode in modes else 0
            settings.ipv6_mode = modes[(curr_idx + 1) % len(modes)]
            storage.save_settings(settings)

        elif action == "edit_domain":
            new_domain = questionary.text("Benchmark Test Domain:", default=settings.benchmark_domain).ask()
            if new_domain and new_domain.strip():
                settings.benchmark_domain = new_domain.strip()
                storage.save_settings(settings)
