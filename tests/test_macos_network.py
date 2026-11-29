"""
Unit tests for macOS networking backend: returncode validation,
scutil DHCP parsing, and Iranian private-IP router-default protection.
"""

import subprocess
import unittest
from unittest.mock import MagicMock, patch

from core.backends.macos import MacOSDNSBackend


class TestMacOSNetwork(unittest.TestCase):
    def setUp(self):
        self.backend = MacOSDNSBackend()

    @patch.object(MacOSDNSBackend, "_run_cmd")
    def test_clear_dns_fails_on_nonzero_exit_code(self, mock_cmd):
        """
        Fixes Bug #13: Verifies that clear_dns returns (False, err)
        when networksetup exits with a non-zero returncode.
        """
        mock_cmd.return_value = subprocess.CompletedProcess(
            ["networksetup", "-setdnsservers", "Wi-Fi", "empty"],
            1,
            stdout="",
            stderr="** Error: The domain/default pair in (kCFPreferencesCurrentApplication, /Library/Preferences/SystemConfiguration/preferences) does not exist",
        )

        ok, msg = self.backend.clear_dns("Wi-Fi")
        self.assertFalse(ok)
        self.assertIn("Failed to clear DNS", msg)

    @patch.object(MacOSDNSBackend, "_run_cmd")
    def test_static_iranian_private_ip_is_not_router_default(self, mock_cmd):
        """
        CRITICAL Domain Rule: Verifies that static 10.202.10.202 (403 Online)
        is NEVER marked is_router_default=True on macOS.
        """
        def cmd_side_effect(cmd, **kwargs):
            cmd_str = " ".join(cmd)
            if "-listallnetworkservices" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="Wi-Fi\n", stderr="")
            if "-getinfo" in cmd:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout="IP address: 192.168.1.50\nSubnet mask: 255.255.255.0\nRouter: 192.168.1.1\n",
                    stderr="",
                )
            if "-getdnsservers" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="10.202.10.202\n10.202.10.102\n", stderr="")
            if "-getv6dnsservers" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="There aren't any DNS Servers set\n", stderr="")
            if "scutil" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="nameserver[0] : 192.168.1.1\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        mock_cmd.side_effect = cmd_side_effect

        adapters, primary, dns_configs = self.backend.get_all_adapters_and_config()

        self.assertIn("Wi-Fi", dns_configs)
        config = dns_configs["Wi-Fi"]

        self.assertEqual(config["servers"], ["10.202.10.202", "10.202.10.102"])
        self.assertTrue(config["is_static"])
        self.assertFalse(config["is_dhcp"])
        # MUST BE FALSE
        self.assertFalse(config["is_router_default"], "Static Iranian DNS must NOT be classified as router default!")

    @patch.object(MacOSDNSBackend, "_run_cmd")
    def test_scutil_dhcp_dns_resolution(self, mock_cmd):
        """
        Verifies that when networksetup reports 'There aren't any DNS Servers',
        scutil --dns is parsed to populate actual router DHCP DNS.
        """
        def cmd_side_effect(cmd, **kwargs):
            if "-listallnetworkservices" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="Wi-Fi\n", stderr="")
            if "-getinfo" in cmd:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout="IP address: 192.168.1.50\nRouter: 192.168.1.1\n",
                    stderr="",
                )
            if "-getdnsservers" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="There aren't any DNS Servers set on Wi-Fi.\n", stderr="")
            if "-getv6dnsservers" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="There aren't any DNS Servers set on Wi-Fi.\n", stderr="")
            if "scutil" in cmd:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout="DNS configuration\nresolver #1\n  nameserver[0] : 192.168.1.1\n  nameserver[1] : 1.1.1.1\n",
                    stderr="",
                )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        mock_cmd.side_effect = cmd_side_effect

        adapters, primary, dns_configs = self.backend.get_all_adapters_and_config()
        self.assertIn("Wi-Fi", dns_configs)
        config = dns_configs["Wi-Fi"]

        self.assertTrue(config["is_dhcp"])
        self.assertIn("192.168.1.1", config["dhcp_servers"])
        self.assertIn("1.1.1.1", config["dhcp_servers"])


if __name__ == "__main__":
    unittest.main()
