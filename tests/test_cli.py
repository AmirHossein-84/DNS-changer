"""
Unit tests for core.cli: strict argument validation, headless JSON output,
dry-run simulation, shell completions, and adapter existence checks.
"""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core
from core import cli, network, storage


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_dir = Path(self.temp_dir.name)
        self.cfg_patcher = patch("core.storage.get_config_dir", return_value=self.config_dir)
        self.cfg_patcher.start()

    def tearDown(self):
        self.cfg_patcher.stop()
        self.temp_dir.cleanup()
    def test_unknown_flag_raises_system_exit(self):
        """
        Fixes Bug #29: Verifies that passing an unknown argument like --sett
        exits with non-zero code instead of silently proceeding to TUI.
        """
        with patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--sett"])
            self.assertNotEqual(cm.exception.code, 0)

    def test_version_flag(self):
        """Verifies --version outputs synchronized semantic version and exits with 0."""
        self.assertRegex(core.__version__, r"^\d+\.\d+\.\d+$")
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--version"])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn(f"DNS Changer Pro v{core.__version__}", mock_out.getvalue())

    def test_completions_flag(self):
        """Verifies --completions bash prints bash completion code and exits 0."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--completions", "bash"])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn("_dns_changer_completion", mock_out.getvalue())

    def test_list_json(self):
        """Verifies --list --json outputs valid parseable JSON."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--list", "--json"])
            self.assertEqual(cm.exception.code, 0)
            output = mock_out.getvalue().strip()
            data = json.loads(output)
            self.assertIsInstance(data, list)
            self.assertGreater(len(data), 0)
            self.assertIn("name", data[0])
            self.assertIn("dns1", data[0])

    @patch("core.network.get_all_adapters_and_config", return_value=(
        [{"name": "Wi-Fi", "state": "Connected", "type": "Wireless"}],
        "Wi-Fi",
        {"Wi-Fi": {"servers": ["192.168.1.1"], "ipv6_servers": [], "is_dhcp": True, "is_static": False, "ipv6_enabled": True}},
    ))
    @patch("core.network.set_dns", return_value=(True, "Successfully set DNS to 1.1.1.1"))
    def test_dry_run_set_cloudflare(self, mock_set, mock_adapters):
        """Verifies --dry-run --set cloudflare succeeds without mutating system or history."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--dry-run", "--set", "cloudflare"])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn("Cloudflare", mock_out.getvalue())
            self.assertEqual(storage.get_history_stack("Wi-Fi"), [])

    @patch("core.network.get_all_adapters_and_config", return_value=(
        [{"name": "Wi-Fi", "state": "Connected", "type": "Wireless"}],
        "Wi-Fi",
        {"Wi-Fi": {"servers": ["1.1.1.1"], "ipv6_servers": [], "is_dhcp": True, "is_static": False, "ipv6_enabled": True}},
    ))
    @patch("core.network.set_dns", return_value=(True, "Successfully set DNS (IPv6: 2606:4700:4700::1113, 2606:4700:4700::1003)"))
    def test_dry_run_ipv6_standalone_and_clear_ipv6(self, mock_set, mock_adapters):
        """Verifies --ipv6 and --clear-ipv6 CLI commands."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--dry-run", "--ipv6", "2606:4700:4700::1113,2606:4700:4700::1003", "--json"])
            self.assertEqual(cm.exception.code, 0)
            payload = json.loads(mock_out.getvalue())
            self.assertTrue(payload["success"])
            self.assertEqual(payload["dns1"], "")
            self.assertEqual(payload["ipv6_1"], "2606:4700:4700::1113")

        with patch("core.network.clear_dns_v6", return_value=(True, "Reset IPv6")) as mock_clr:
            with patch("sys.stdout", new_callable=io.StringIO):
                with self.assertRaises(SystemExit) as cm:
                    cli.handle_cli(["--dry-run", "--clear-ipv6", "--json"])
                self.assertEqual(cm.exception.code, 0)
                mock_clr.assert_called_once_with("Wi-Fi", dry_run=True)

    def test_restore_dns_state_combinations(self):
        """Verifies restore_dns_state accurately handles IPv4/IPv6 DHCP vs static combinations."""
        with patch("core.network.clear_dns", return_value=(True, "DHCP")) as m_clr, \
             patch("core.network.set_dns", return_value=(True, "Static")) as m_set:
            # 1. Both DHCP
            ok, _ = network.restore_dns_state("Wi-Fi", {"servers": [], "ipv6_servers": [], "is_dhcp": True})
            self.assertTrue(ok)
            m_clr.assert_called_once()

            m_clr.reset_mock()
            m_set.reset_mock()

            # 2. Static IPv4 + DHCP IPv6 -> clears IPv6 back to DHCP
            ok, _ = network.restore_dns_state("Wi-Fi", {
                "servers": ["1.1.1.1"],
                "static_servers": ["1.1.1.1"],
                "ipv6_servers": ["fe80::1"],
                "static_ipv6_servers": [],
                "is_dhcp": False,
                "is_v6_static": False,
            })
            self.assertTrue(ok)
            m_set.assert_called_once_with(
                adapter_name="Wi-Fi",
                dns1="1.1.1.1",
                dns2=None,
                ipv6_1=None,
                ipv6_mode="clear_on_ipv4_only",
                dry_run=False,
            )

            m_clr.reset_mock()
            m_set.reset_mock()

            # 3. DHCP IPv4 + Static IPv6 -> clears then applies IPv6-only
            ok, _ = network.restore_dns_state("Wi-Fi", {
                "servers": [],
                "static_servers": [],
                "ipv6_servers": ["2606:4700:4700::1111"],
                "static_ipv6_servers": ["2606:4700:4700::1111"],
                "is_dhcp": True,
                "is_v6_static": True,
            })
            self.assertTrue(ok)
            m_clr.assert_called_once()
            m_set.assert_called_once_with(
                adapter_name="Wi-Fi",
                dns1=None,
                ipv6_1="2606:4700:4700::1111",
                ipv6_2=None,
                dry_run=False,
            )

    def test_invalid_adapter_reports_error(self):
        """
        Fixes Bug #33: Verifies that specifying a non-existent adapter via --adapter
        outputs a clear error listing available adapters and exits 1.
        """
        fake_adapters = [{"name": "Wi-Fi", "state": "Connected", "type": "Wireless"}]
        with patch("core.network.get_all_adapters_and_config", return_value=(fake_adapters, "Wi-Fi", {})):
            with patch("sys.stdout", new_callable=io.StringIO):
                with self.assertRaises(SystemExit) as cm:
                    cli.handle_cli(["--adapter", "NonExistentEthernet99", "--status"])
                self.assertEqual(cm.exception.code, 1)

    def test_tui_lazy_dispatch(self):
        """Verifies --tui dispatches lazily to ui.tui.launch_tui with parsed options."""
        fake_adapters = [{"name": "Wi-Fi", "state": "Connected", "type": "Wireless"}]
        with patch("core.network.get_all_adapters_and_config", return_value=(fake_adapters, "Wi-Fi", {})), \
             patch("ui.tui.launch_tui") as mock_launch:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli([
                    "--tui",
                    "--dry-run",
                    "--adapter", "Wi-Fi",
                    "--theme", "light",
                    "--category", "gaming",
                ])
            self.assertEqual(cm.exception.code, 0)
            mock_launch.assert_called_once_with(
                initial_adapter="Wi-Fi",
                dry_run=True,
                initial_theme="light",
                initial_category="gaming",
            )

    def test_tui_missing_dependency_error(self):
        """Verifies --tui prints a clear actionable error if textual is unavailable."""
        real_import = __import__

        def fail_tui_import(name, *args, **kwargs):
            if name == "ui.tui" or name.startswith("textual"):
                raise ImportError("No module named 'textual'")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=fail_tui_import), \
             patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--tui", "--dry-run"])
            self.assertEqual(cm.exception.code, 1)
            self.assertIn("pip install textual", mock_out.getvalue())

    def test_cli_does_not_import_textual_on_ordinary_commands(self):
        """Ensures ordinary CLI invocations keep startup fast by never importing Textual."""
        import subprocess
        import sys

        probe = (
            "import sys, core.cli as cli\n"
            "try:\n"
            "    cli.handle_cli(['--version'])\n"
            "except SystemExit:\n"
            "    pass\n"
            "assert 'textual' not in sys.modules, 'textual imported eagerly!'\n"
            "assert 'ui.tui' not in sys.modules, 'ui.tui imported eagerly!'\n"
        )
        res = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)

    def test_completions_include_tui_flags(self):
        """Verifies bash, zsh, and powershell completions include --tui and --theme."""
        for shell in ("bash", "zsh", "powershell"):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
                with self.assertRaises(SystemExit) as cm:
                    cli.handle_cli(["--completions", shell])
                self.assertEqual(cm.exception.code, 0)
                script = mock_out.getvalue()
                self.assertIn("--tui", script)
                self.assertIn("--theme", script)


if __name__ == "__main__":
    unittest.main()
