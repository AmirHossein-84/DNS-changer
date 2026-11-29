"""
Unit tests for Windows networking backend: localized netsh parsing,
IPv4/IPv6 dual stack, Windows 11 DoH encryption, and dry-run safety.
"""

import subprocess
import unittest
from unittest.mock import MagicMock, patch

from core.backends.windows import WindowsDNSBackend


class TestWindowsNetwork(unittest.TestCase):
    def setUp(self):
        self.backend = WindowsDNSBackend()

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_localized_german_netsh_parsing(self, mock_cmd):
        """
        Tests parsing German localized netsh show interface output with
        multi-word states like 'Nicht verbunden' using 2+ whitespace splitting.
        """
        # 1. Mock netsh interface ipv4 show config
        config_stdout = """
Configuration for interface "WLAN"
    DHCP enabled:                         Yes
    IP Address:                           192.168.178.45
    Subnet Prefix:                        192.168.178.0/24 (mask 255.255.255.0)
    Default Gateway:                      192.168.178.1
    Gateway Metric:                       0
    InterfaceMetric:                      55
    DNS servers configured through DHCP:  192.168.178.1
    Register with which suffix:           Primary only
"""
        # 2. Mock netsh interface ipv6 show dnsservers
        v6_stdout = """
Configuration for interface "WLAN"
    DNS servers configured through DHCP:  fe80::1
"""
        # 3. Mock netsh interface show interface with German columns
        show_stdout = """
Verw.-Status   Status             Typ            Schnittstellenname
-------------------------------------------------------------------------
Aktiviert      Verbunden          Dediziert      WLAN
Aktiviert      Nicht verbunden    Dediziert      Ethernet
"""
        def cmd_side_effect(cmd, **kwargs):
            cmd_str = " ".join(cmd)
            if "ipv4" in cmd and "show" in cmd and "config" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=config_stdout, stderr="")
            if "ipv6" in cmd and "show" in cmd and "dnsservers" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=v6_stdout, stderr="")
            if "interface" in cmd and "show" in cmd and "interface" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=show_stdout, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        mock_cmd.side_effect = cmd_side_effect

        adapters, primary, dns_configs = self.backend.get_all_adapters_and_config()

        self.assertEqual(len(adapters), 2)
        # WLAN should be normalized to Connected
        wlan = next(a for a in adapters if a["name"] == "WLAN")
        self.assertEqual(wlan["state"], "Connected")

        # Ethernet should be normalized to Disconnected
        eth = next(a for a in adapters if a["name"] == "Ethernet")
        self.assertEqual(eth["state"], "Disconnected")

        self.assertEqual(primary, "WLAN")
        self.assertIn("WLAN", dns_configs)
        self.assertEqual(dns_configs["WLAN"]["servers"], ["192.168.178.1"])

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_set_dns_ipv4_and_ipv6(self, mock_cmd):
        """Verifies setting primary & secondary IPv4 along with IPv6 servers."""
        mock_cmd.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")

        with patch.object(self.backend, "has_ipv6_enabled", return_value=True):
            ok, msg = self.backend.set_dns(
                adapter_name="Wi-Fi",
                dns1="1.1.1.1",
                dns2="1.0.0.1",
                ipv6_1="2606:4700:4700::1111",
                ipv6_2="2606:4700:4700::1001",
            )
            self.assertTrue(ok)

            # Check executed commands
            calls = [c[0][0] for c in mock_cmd.call_args_list]

            # Primary IPv4 call
            v4_primary = [c for c in calls if "ipv4" in c and "address=1.1.1.1" in c]
            self.assertEqual(len(v4_primary), 1)

            # Secondary IPv4 call
            v4_sec = [c for c in calls if "ipv4" in c and "address=1.0.0.1" in c]
            self.assertEqual(len(v4_sec), 1)

            # Primary IPv6 call
            v6_primary = [c for c in calls if "ipv6" in c and "address=2606:4700:4700::1111" in c]
            self.assertEqual(len(v6_primary), 1)

            # Secondary IPv6 call
            v6_sec = [c for c in calls if "ipv6" in c and "address=2606:4700:4700::1001" in c]
            self.assertEqual(len(v6_sec), 1)

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_set_dns_clear_on_ipv4_only(self, mock_cmd):
        """Verifies clearing old IPv6 DNS when switching to an IPv4-only provider."""
        mock_cmd.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")

        ok, msg = self.backend.set_dns(
            adapter_name="Wi-Fi",
            dns1="178.22.122.100",  # Shecan (IPv4 only)
            dns2="185.51.200.2",
            ipv6_1=None,
            ipv6_mode="clear_on_ipv4_only",
        )
        self.assertTrue(ok)

        calls = [c[0][0] for c in mock_cmd.call_args_list]
        v6_clear = [c for c in calls if "ipv6" in c and "source=dhcp" in c]
        self.assertEqual(len(v6_clear), 1)

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_windows_11_doh_encryption(self, mock_cmd):
        """Verifies netsh dns add encryption is called when enable_encrypted=True."""
        mock_cmd.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")

        ok, msg = self.backend.set_dns(
            adapter_name="Wi-Fi",
            dns1="1.1.1.1",
            dns2="1.0.0.1",
            enable_encrypted=True,
            doh_url="https://cloudflare-dns.com/dns-query",
        )
        self.assertTrue(ok)

        calls = [c[0][0] for c in mock_cmd.call_args_list]
        doh_calls = [c for c in calls if "encryption" in c and "dohtemplate=https://cloudflare-dns.com/dns-query" in c]
        self.assertEqual(len(doh_calls), 2)

    def test_dry_run_executes_zero_mutating_commands(self):
        """Verifies dry_run=True returns synthetic output without executing mutating commands."""
        with patch("subprocess.run") as mock_sub:
            ok, msg = self.backend.set_dns(
                adapter_name="Wi-Fi",
                dns1="1.1.1.1",
                dns2="1.0.0.1",
                dry_run=True,
            )
            self.assertTrue(ok)
            mock_sub.assert_not_called()


if __name__ == "__main__":
    unittest.main()
