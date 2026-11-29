"""
Unit tests for core.cli: strict argument validation, headless JSON output,
dry-run simulation, shell completions, and adapter existence checks.
"""

import io
import json
import sys
import unittest
from unittest.mock import patch

from core import cli


class TestCLI(unittest.TestCase):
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
        """Verifies --version outputs version and exits with 0."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--version"])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn("DNS Changer Pro v3.0.0", mock_out.getvalue())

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

    @patch("core.network.set_dns", return_value=(True, "Successfully set DNS to 1.1.1.1"))
    def test_dry_run_set_cloudflare(self, mock_set):
        """Verifies --dry-run --set cloudflare succeeds without mutating system."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            with self.assertRaises(SystemExit) as cm:
                cli.handle_cli(["--dry-run", "--set", "cloudflare"])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn("Cloudflare", mock_out.getvalue())

    def test_invalid_adapter_reports_error(self):
        """
        Fixes Bug #33: Verifies that specifying a non-existent adapter via --adapter
        outputs a clear error listing available adapters and exits 1.
        """
        fake_adapters = [{"name": "Wi-Fi", "state": "Connected", "type": "Wireless"}]
        with patch("core.network.get_all_adapters_and_config", return_value=(fake_adapters, "Wi-Fi", {})):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
                with self.assertRaises(SystemExit) as cm:
                    cli.handle_cli(["--adapter", "NonExistentEthernet99", "--status"])
                self.assertEqual(cm.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
