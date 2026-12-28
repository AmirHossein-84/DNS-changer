"""
Isolated, mocked tests for the optional Textual interactive TUI (ui.tui).
Never modifies system DNS settings or requires administrator privileges.
"""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from textual.widgets import Button, DataTable, Input, Select, Static, Switch, TabbedContent

from core import storage
from ui.tui import DNSChangerApp
from ui.tui.modals import AdapterModal, ConfirmModal, ExportImportModal, HelpModal, ProfileEditorModal


def _sample_adapters():
    return [
        {"name": "Wi-Fi", "state": "Connected", "type": "Wireless", "device": "wlan0", "uuid": "u-1"},
        {"name": "Ethernet", "state": "Connected", "type": "Dedicated", "device": "eth0", "uuid": "u-2"},
        {"name": "WireGuard", "state": "Connected", "type": "VPN", "device": "wg0", "uuid": "u-3"},
    ]


def _sample_configs():
    return {
        "Wi-Fi": {
            "servers": ["1.1.1.1", "1.0.0.1"],
            "static_servers": ["1.1.1.1", "1.0.0.1"],
            "ipv6_servers": ["2606:4700:4700::1111", "2606:4700:4700::1001"],
            "static_ipv6_servers": ["2606:4700:4700::1111", "2606:4700:4700::1001"],
            "is_dhcp": False,
            "is_static": True,
            "is_v6_static": True,
            "is_router_default": False,
            "ipv6_enabled": True,
            "ips": ["192.168.1.50"],
            "gateways": ["192.168.1.1"],
        },
        "Ethernet": {
            "servers": ["192.168.1.1"],
            "static_servers": [],
            "ipv6_servers": [],
            "static_ipv6_servers": [],
            "is_dhcp": True,
            "is_static": False,
            "is_v6_static": False,
            "is_router_default": True,
            "ipv6_enabled": False,
            "ips": ["192.168.1.60"],
            "gateways": ["192.168.1.1"],
        },
        "WireGuard": {
            "servers": ["10.0.0.1"],
            "static_servers": ["10.0.0.1"],
            "ipv6_servers": [],
            "static_ipv6_servers": [],
            "is_dhcp": False,
            "is_static": True,
            "is_v6_static": False,
            "is_router_default": False,
            "ipv6_enabled": True,
            "ips": ["10.0.0.2"],
            "gateways": [],
        },
    }


async def _wait_for_workers(app: DNSChangerApp, pilot, timeout: float = 3.0) -> None:
    """Pumps the pilot event loop until background workers finish."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await pilot.pause(0.05)
        if len(app.workers) == 0:
            await pilot.pause(0.05)
            return


async def _wait_until(pilot, predicate, timeout: float = 3.0) -> None:
    """Pumps the pilot event loop until predicate() becomes truthy or timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await pilot.pause(0.05)
        if predicate():
            return


class TestTextualTUI(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_dir = Path(self.temp_dir.name)
        (self.config_dir / "config.json").write_text("{}", encoding="utf-8")
        self.cfg_patcher = patch("core.storage.get_config_dir", return_value=self.config_dir)
        self.adapters_patcher = patch(
            "core.network.get_all_adapters_and_config",
            return_value=(_sample_adapters(), "Wi-Fi", _sample_configs()),
        )
        self.admin_patcher = patch("core.network.is_admin", return_value=True)
        self.cfg_patcher.start()
        self.mock_adapters = self.adapters_patcher.start()
        self.admin_patcher.start()

    def tearDown(self) -> None:
        self.admin_patcher.stop()
        self.adapters_patcher.stop()
        self.cfg_patcher.stop()
        self.temp_dir.cleanup()

    async def test_initial_mount_and_dashboard(self) -> None:
        app = DNSChangerApp()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            self.assertIn("Wi-Fi", str(app.query_one("#dash-adapter", Static).render()))
            self.assertIn("1.1.1.1", str(app.query_one("#dash-v4", Static).render()))
            self.assertIn("2606:4700:4700::1111", str(app.query_one("#dash-v6", Static).render()))
            self.assertIn("Cloudflare", str(app.query_one("#dash-profile", Static).render()))
            table = app.query_one("#providers-table", DataTable)
            self.assertGreater(table.row_count, 10)

    async def test_search_filter_and_escape(self) -> None:
        app = DNSChangerApp()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            await pilot.press("slash")
            await pilot.pause()
            search = app.query_one("#search-input", Input)
            self.assertIs(app.focused, search)

            for ch in "cloudflare":
                await pilot.press(ch)
            await pilot.pause()
            table = app.query_one("#providers-table", DataTable)
            self.assertEqual(table.row_count, 2)  # Cloudflare 1.1.1.1 + Cloudflare Family 1.1.1.3

            # First Escape clears search & returns focus to table
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(search.value, "")
            self.assertIs(app.focused, table)
            self.assertGreater(table.row_count, 10)

            # Category filter: IPv6 Capable
            cat_sel = app.query_one("#category-select", Select)
            cat_sel.value = "ipv6"
            await _wait_until(pilot, lambda: app.active_filter == "ipv6")
            self.assertTrue(all(p.get("ipv6_1") for p in app._visible_providers))

            # Category filter: Favorites
            cat_sel.value = "favorites"
            await _wait_until(pilot, lambda: app.active_filter == "favorites")
            fav_names = {p["name"] for p in app._visible_providers}
            self.assertEqual(fav_names, set(storage.get_favorites()))

    async def test_keyboard_apply_dual_stack_and_history_push(self) -> None:
        app = DNSChangerApp()
        with patch("core.network.apply_dns_safe", return_value=(True, "Verified in 12.0ms", False)) as mock_apply:
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                # Filter to Cloudflare (1.1.1.1)
                search = app.query_one("#search-input", Input)
                search.value = "1.1.1.1"
                await _wait_until(pilot, lambda: len(app._visible_providers) == 1)
                table = app.query_one("#providers-table", DataTable)
                table.focus()
                await pilot.press("enter")
                await _wait_for_workers(app, pilot)

                mock_apply.assert_called_once()
                kwargs = mock_apply.call_args.kwargs
                self.assertEqual(kwargs["adapter_name"], "Wi-Fi")
                self.assertEqual(kwargs["dns1"], "1.1.1.1")
                self.assertEqual(kwargs["ipv6_1"], "2606:4700:4700::1111")
                self.assertEqual(len(storage.get_history_stack("Wi-Fi")), 1)

    async def test_raw_ip_quick_apply_ipv4_and_ipv6(self) -> None:
        app = DNSChangerApp()
        with patch("core.network.apply_dns_safe", return_value=(True, "Applied", False)) as mock_apply:
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                search = app.query_one("#search-input", Input)
                search.focus()
                search.value = "9.9.9.9, 149.112.112.112"
                await pilot.press("enter")
                await _wait_for_workers(app, pilot)
                self.assertEqual(mock_apply.call_args.kwargs["dns1"], "9.9.9.9")
                self.assertEqual(mock_apply.call_args.kwargs["dns2"], "149.112.112.112")

                mock_apply.reset_mock()
                search.value = "2606:4700:4700::1113"
                await pilot.press("enter")
                await _wait_for_workers(app, pilot)
                self.assertIsNone(mock_apply.call_args.kwargs["dns1"])
                self.assertEqual(mock_apply.call_args.kwargs["ipv6_1"], "2606:4700:4700::1113")

    async def test_safe_rollback_feedback(self) -> None:
        app = DNSChangerApp()
        rollback_msg = "New DNS failed connectivity check — automatically rolled back."
        with patch("core.network.apply_dns_safe", return_value=(False, rollback_msg, True)):
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                await pilot.press("enter")
                await _wait_for_workers(app, pilot)
                note = str(app.query_one("#dash-note", Static).render())
                self.assertIn("Auto-rollback", note)

    async def test_reset_dhcp_undo_and_empty_history(self) -> None:
        app = DNSChangerApp()
        with patch("core.network.clear_dns", return_value=(True, "Reset to DHCP")) as mock_clr, \
             patch("core.network.restore_dns_state", return_value=(True, "Restored")) as mock_restore:
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                # Undo with empty stack should not call restore_dns_state
                await pilot.press("u")
                await _wait_for_workers(app, pilot)
                mock_restore.assert_not_called()

                # Reset DHCP pushes history and calls clear_dns
                await pilot.press("0")
                await _wait_for_workers(app, pilot)
                mock_clr.assert_called_once_with("Wi-Fi", dry_run=False)
                self.assertEqual(len(storage.get_history_stack("Wi-Fi")), 1)

                # Undo now restores saved state
                await pilot.press("u")
                await _wait_for_workers(app, pilot)
                mock_restore.assert_called_once()

    async def test_toggle_favorite_persistence(self) -> None:
        app = DNSChangerApp()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            first = app._visible_providers[0]["name"]
            was_fav = first in storage.get_favorites()
            await pilot.press("p")
            await pilot.pause()
            now_fav = first in storage.get_favorites()
            self.assertNotEqual(was_fav, now_fav)

    async def test_benchmark_and_auto_best(self) -> None:
        app = DNSChangerApp()

        def fake_bench(providers, domain="cloudflare.com", progress_callback=None, max_workers=32):
            results = []
            for idx, p in enumerate(providers, 1):
                item = {
                    "provider": p,
                    "name": p["name"],
                    "category": p.get("category", "General"),
                    "dns1": p.get("dns1", ""),
                    "dns2": p.get("dns2", ""),
                    "status": "ok",
                    "latency": 10.0 + idx,
                    "packet_loss_pct": 0.0,
                }
                results.append(item)
                if progress_callback:
                    progress_callback(idx, len(providers), item)
            return results

        with patch("core.benchmark.run_benchmark", side_effect=fake_bench), \
             patch("core.network.apply_dns_safe", return_value=(True, "Applied", False)) as mock_apply:
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                await pilot.press("b")
                await _wait_for_workers(app, pilot)
                first_name = app._visible_providers[0]["name"]
                self.assertIn(first_name, app._benchmark_results)
                self.assertIn("OK (", app._health_status)

                await pilot.press("a")
                await _wait_for_workers(app, pilot)
                mock_apply.assert_called_once()

    async def test_ipv6_tab_operations(self) -> None:
        app = DNSChangerApp()
        with patch("core.network.apply_dns_safe", return_value=(True, "Applied IPv6", False)) as mock_apply, \
             patch("core.network.clear_dns_v6", return_value=(True, "IPv6 reset")) as mock_clr6:
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                await pilot.press("2")
                await pilot.pause()
                self.assertEqual(app.query_one("#main-tabs", TabbedContent).active, "tab-ipv6")

                # Policy change persists
                policy = app.query_one("#ipv6-policy-select", Select)
                policy.value = "clear_on_ipv4_only"
                await _wait_until(pilot, lambda: storage.load_settings().ipv6_mode == "clear_on_ipv4_only")
                self.assertEqual(storage.load_settings().ipv6_mode, "clear_on_ipv4_only")

                # Custom IPv6 apply preserves IPv4 (dns1=None)
                app.query_one("#ipv6-custom-1", Input).value = "2606:4700:4700::1113"
                await pilot.click("#btn-v6-custom-apply")
                await _wait_for_workers(app, pilot)
                self.assertIsNone(mock_apply.call_args.kwargs["dns1"])
                self.assertEqual(mock_apply.call_args.kwargs["ipv6_1"], "2606:4700:4700::1113")

                # Clear IPv6
                await pilot.click("#btn-v6-clear")
                await _wait_for_workers(app, pilot)
                mock_clr6.assert_called_once_with("Wi-Fi", dry_run=False)

    async def test_profiles_crud_export_import(self) -> None:
        app = DNSChangerApp()
        export_path = str(self.config_dir / "tui_export.json")
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            await pilot.press("3")
            await pilot.pause()

            # Add invalid profile first -> stays on modal with error
            await pilot.click("#btn-prof-add")
            await pilot.pause()
            self.assertIsInstance(app.screen, ProfileEditorModal)
            app.screen.query_one("#prof-name", Input).value = "BadV6"
            app.screen.query_one("#prof-v6-1", Input).value = "not-an-ipv6"
            app.screen.query_one("#prof-save", Button).press()
            await _wait_until(pilot, lambda: "Invalid" in str(app.screen.query_one("#prof-error", Static).render()))
            self.assertIsInstance(app.screen, ProfileEditorModal)
            self.assertIn("Invalid", str(app.screen.query_one("#prof-error", Static).render()))

            # Fix to valid IPv6-only profile and save
            app.screen.query_one("#prof-name", Input).value = "MyV6Only"
            app.screen.query_one("#prof-v6-1", Input).value = "2606:4700:4700::1111"
            app.screen.query_one("#prof-save", Button).press()
            await _wait_until(pilot, lambda: len(storage.load_custom_dns()) == 1)
            self.assertEqual(len(storage.load_custom_dns()), 1)
            self.assertEqual(storage.load_custom_dns()[0]["name"], "MyV6Only")

            # Export JSON
            await pilot.click("#btn-prof-export")
            await pilot.pause()
            self.assertIsInstance(app.screen, ExportImportModal)
            app.screen.query_one("#path-input", Input).value = export_path
            app.screen.query_one("#path-ok", Button).press()
            await _wait_until(pilot, lambda: Path(export_path).exists())
            self.assertTrue(Path(export_path).exists())
            exported = json.loads(Path(export_path).read_text(encoding="utf-8"))
            self.assertEqual(exported["custom_dns"][0]["name"], "MyV6Only")

            # Edit profile
            await pilot.click("#btn-prof-edit")
            await pilot.pause()
            self.assertIsInstance(app.screen, ProfileEditorModal)
            app.screen.query_one("#prof-desc", Input).value = "Updated desc"
            app.screen.query_one("#prof-save", Button).press()
            await _wait_until(pilot, lambda: storage.load_custom_dns() and storage.load_custom_dns()[0]["desc"] == "Updated desc")
            self.assertEqual(storage.load_custom_dns()[0]["desc"], "Updated desc")

            # Delete profile via ConfirmModal
            await pilot.click("#btn-prof-delete")
            await pilot.pause()
            self.assertIsInstance(app.screen, ConfirmModal)
            app.screen.query_one("#confirm-ok", Button).press()
            await _wait_until(pilot, lambda: len(storage.load_custom_dns()) == 0)
            self.assertEqual(storage.load_custom_dns(), [])

            # Import back from JSON
            await pilot.click("#btn-prof-import")
            await pilot.pause()
            self.assertIsInstance(app.screen, ExportImportModal)
            app.screen.query_one("#path-input", Input).value = export_path
            app.screen.query_one("#path-ok", Button).press()
            await _wait_until(pilot, lambda: len(storage.load_custom_dns()) == 1)
            self.assertEqual(len(storage.load_custom_dns()), 1)

    async def test_diagnostics_leak_audit_and_watch(self) -> None:
        app = DNSChangerApp()
        fake_report = {
            "adapter": "Wi-Fi",
            "configured_dns": ["1.1.1.1"],
            "ipv6_dns": ["2606:4700:4700::1111"],
            "resolver_responsive": True,
            "configured_resolver_egress": "172.68.1.1",
            "system_resolver_egress": "172.68.1.1",
            "nxdomain_status": "clean",
            "tampering_status": "clean",
            "security_score": "SECURE",
            "warnings": [],
        }

        stop_seen = threading.Event()

        def fake_watch(adapter_name, interval=30.0, threshold_ms=250.0, auto_failover=False, on_tick=None, stop_event=None):
            if on_tick:
                on_tick({
                    "timestamp": time.time(),
                    "adapter": adapter_name,
                    "servers": ["1.1.1.1"],
                    "status": "ok",
                    "latency_ms": 14.2,
                    "failover_event": None,
                })
            if stop_event:
                stop_event.wait(timeout=2.0)
                if stop_event.is_set():
                    stop_seen.set()

        with patch("core.leak_test.run_dns_leak_audit", return_value=fake_report), \
             patch("core.watcher.watch_dns", side_effect=fake_watch):
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                await pilot.press("l")
                await _wait_for_workers(app, pilot)
                self.assertEqual(app.query_one("#main-tabs", TabbedContent).active, "tab-diagnostics")
                report_text = str(app.query_one("#leak-report", Static).render())
                self.assertIn("SECURE", report_text)
                self.assertIn("172.68.1.1", report_text)

                # Start watch and verify tick populates table
                await pilot.press("w")
                await pilot.pause(0.2)
                self.assertEqual(app.query_one("#watch-table", DataTable).row_count, 1)
                # Stop watch cleanly
                await pilot.press("w")
                await pilot.pause(0.2)
                self.assertTrue(stop_seen.is_set())

    async def test_settings_theme_adapter_help_and_compact(self) -> None:
        app = DNSChangerApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            self.assertTrue(app.has_class("compact"))

            # Theme toggle persists
            self.assertEqual(app.theme, "textual-dark")
            await pilot.press("t")
            await pilot.pause()
            self.assertEqual(app.theme, "textual-light")
            self.assertEqual(storage.load_settings().tui_theme, "textual-light")

            # Help modal
            await pilot.press("question_mark")
            await pilot.pause()
            self.assertIsInstance(app.screen, HelpModal)
            await pilot.press("escape")
            await pilot.pause()

            # Adapter modal switch to Ethernet
            await pilot.press("s")
            await pilot.pause()
            self.assertIsInstance(app.screen, AdapterModal)
            adapter_table = app.screen.query_one("#adapter-table", DataTable)
            adapter_table.move_cursor(row=1)
            app.screen.query_one("#adapter-select", Button).press()
            await _wait_until(pilot, lambda: app.active_adapter == "Ethernet")
            self.assertEqual(app.active_adapter, "Ethernet")

            # Settings save
            await pilot.press("6")
            await pilot.pause()
            app.query_one("#set-bench-domain", Input).value = "example.com"
            app.query_one("#set-watch-interval", Input).value = "15"
            app.query_one("#set-watch-threshold", Input).value = "180"
            btn_save = app.query_one("#btn-save-settings", Button)
            btn_save.scroll_visible()
            await pilot.pause()
            btn_save.press()
            await _wait_until(pilot, lambda: storage.load_settings().benchmark_domain == "example.com")
            saved = storage.load_settings()
            self.assertEqual(saved.benchmark_domain, "example.com")
            self.assertEqual(saved.watch_interval_sec, 15)
            self.assertEqual(saved.watch_failover_threshold_ms, 180.0)

    async def test_empty_adapters_and_dry_run(self) -> None:
        with patch("core.network.get_all_adapters_and_config", return_value=([], None, {})), \
             patch("core.network.apply_dns_safe", return_value=(True, "DRY RUN", False)):
            app = DNSChangerApp(dry_run=True)
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                self.assertIsNone(app.active_adapter)
                self.assertIn("None detected", str(app.query_one("#dash-adapter", Static).render()))
                self.assertIn("No network adapters", str(app.query_one("#dash-note", Static).render()))
                self.assertTrue(app.query_one("#switch-failover", Switch).disabled)
                await pilot.press("enter")
                await _wait_for_workers(app, pilot)


if __name__ == "__main__":
    unittest.main()
