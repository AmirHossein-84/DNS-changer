"""
DNS Changer Pro - Main Application Entrypoint
Cross-platform terminal DNS switcher, benchmark & security auditor.
"""

import sys
import time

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

from core import cli, network, storage
from ui import display, menu


def run_app():
    """Main application loop."""
    # 1. Process Headless CLI Arguments if provided
    if len(sys.argv) > 1:
        if cli.handle_cli():
            return

    # 2. Initialize console window geometry (120 cols x 34 lines) on legacy conhost
    display.init_console_window(target_cols=120, target_lines=34)

    # 3. Attempt elevation if not root/admin (Windows / macOS)
    if not network.IS_LINUX:
        is_elevated = network.is_admin()
        if not is_elevated:
            elevated = network.elevate_privileges()
            if elevated:
                return

    # 4. Discover adapters and DNS configurations
    adapters, active_adapter, dns_configs = network.get_all_adapters_and_config()
    if not adapters:
        if network.IS_LINUX and not network.is_networkmanager_available():
            display.print_error(
                "Neither NetworkManager (nmcli) nor systemd-resolved (resolvectl) is active on this system."
            )
        else:
            display.print_error("No network interfaces found on this system.")
        try:
            input("Press Enter to exit...")
        except (KeyboardInterrupt, EOFError):
            pass
        sys.exit(1)

    if not active_adapter:
        active_adapter = adapters[0]["name"]

    active_filter = None
    providers = storage.get_all_providers(category=active_filter)
    favorites = storage.get_favorites()
    needs_refresh = False

    while True:
        try:
            display.clear_screen()
            display.print_banner()

            # Refresh live DNS state only when state changed
            if needs_refresh:
                adapters, _, dns_configs = network.get_all_adapters_and_config()
                providers = storage.get_all_providers(category=active_filter)
                favorites = storage.get_favorites()
                needs_refresh = False

            current_dns = dns_configs.get(active_adapter) or network.get_current_dns(active_adapter)
            settings = storage.load_settings()
            provider_name = storage.identify_dns_provider(
                current_dns.get("servers", []),
                ipv6_ips=current_dns.get("ipv6_servers", []),
            )
            previous_dns = storage.get_previous_dns(active_adapter)
            history_depth = len(storage.get_history_stack(active_adapter))
            active_ip = current_dns.get("ips", [None])[0] if current_dns.get("ips") else None

            # Render Status Card
            display.print_status_card(
                adapter_name=active_adapter,
                current_dns=current_dns,
                provider_name=provider_name,
                is_elevated=network.is_admin(),
                previous_dns=previous_dns,
                history_depth=history_depth,
                active_ip=active_ip,
                ipv6_mode=settings.ipv6_mode,
            )

            # Render Providers Grid
            display.print_quick_dns_grid(
                providers=providers,
                favorites=favorites,
                active_provider_name=provider_name,
                filter_label=active_filter,
            )

            # Process User Input
            action = menu.handle_quick_input(
                providers=providers,
                active_adapter=active_adapter,
                current_dns=current_dns,
                active_filter=active_filter,
            )

            if action == "exit_success":
                time.sleep(0.8)
                sys.exit(0)

            elif action == "exit":
                display.print_info("Exiting DNS Changer. Goodbye!")
                sys.exit(0)

            elif action.startswith("switch:"):
                active_adapter = action.split(":", 1)[1]
                needs_refresh = True

            elif action.startswith("filter:"):
                new_f = action.split(":", 1)[1].strip()
                active_filter = new_f if new_f and new_f != "None" else None
                providers = storage.get_all_providers(category=active_filter)
                needs_refresh = False

            elif action == "refresh":
                needs_refresh = True

            elif action == "continue":
                needs_refresh = False

        except KeyboardInterrupt:
            display.print_info("\nOperation interrupted by user. Exiting...")
            sys.exit(130)
        except Exception as e:
            display.print_error(f"An unexpected error occurred: {e}")
            time.sleep(2.0)
            needs_refresh = True


if __name__ == "__main__":
    run_app()
