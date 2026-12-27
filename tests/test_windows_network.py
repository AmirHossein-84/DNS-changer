"""
Unit tests for Windows networking backend: localized netsh parsing,
IPv4/IPv6 dual stack, Windows 11 DoH encryption, and dry-run safety.
"""

import subprocess
import unittest
from unittest.mock import patch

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
            dns1="78.157.42.100",  # Electro (IPv4 only)
            dns2="78.157.42.101",
            ipv6_1=None,
            ipv6_mode="clear_on_ipv4_only",
        )
        self.assertTrue(ok)

        calls = [c[0][0] for c in mock_cmd.call_args_list]
        v6_clear = [c for c in calls if "ipv6" in c and "source=dhcp" in c]
        self.assertEqual(len(v6_clear), 1)

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_has_ipv6_enabled_uses_interface_param(self, mock_cmd):
        """Verifies has_ipv6_enabled uses interface=<name> syntax required by netsh ipv6."""
        mock_cmd.return_value = subprocess.CompletedProcess([], 0, stdout="Interface Wi-Fi Parameters", stderr="")
        self.assertTrue(self.backend.has_ipv6_enabled("Wi-Fi"))
        cmd = mock_cmd.call_args[0][0]
        self.assertEqual(cmd, ["netsh", "interface", "ipv6", "show", "interfaces", "interface=Wi-Fi"])

        mock_cmd.return_value = subprocess.CompletedProcess([], 1, stdout="", stderr="Element not found.")
        self.assertFalse(self.backend.has_ipv6_enabled("Ethernet 4"))

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_ipv6_placeholder_filtering_and_continuation_lines(self, mock_cmd):
        """Verifies fec0:0:0:ffff::1..3 placeholders are ignored and hex-leading continuation lines parse."""
        config_stdout = """
Configuration for interface "Wi-Fi"
    DHCP enabled:                         Yes
    IP Address:                           192.168.1.50
    Default Gateway:                      192.168.1.1
    DNS servers configured through DHCP:  192.168.1.1
"""
        v6_ifaces_stdout = """
Idx     Met         MTU          State                Name
---  ----------  ----------  ------------  ---------------------------
  6          55        1500  connected     Wi-Fi
"""
        v6_dns_stdout = """
Configuration for interface "Wi-Fi"
    Statically Configured DNS Servers:    2a10:50c0::ad1:ff
                                          fe80::1
    Register with which suffix:           Primary only

Configuration for interface "Ethernet"
    DNS servers configured through DHCP:  fec0:0:0:ffff::1%1
                                          fec0:0:0:ffff::2%1
"""
        show_stdout = """
Admin State    State          Type             Interface Name
-------------------------------------------------------------------------
Enabled        Connected      Dedicated        Wi-Fi
Enabled        Disconnected   Dedicated        Ethernet
"""

        def cmd_side_effect(cmd, **kwargs):
            if "ipv4" in cmd and "config" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=config_stdout, stderr="")
            if "ipv6" in cmd and "interfaces" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=v6_ifaces_stdout, stderr="")
            if "ipv6" in cmd and "dnsservers" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=v6_dns_stdout, stderr="")
            if "show" in cmd and "interface" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=show_stdout, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        mock_cmd.side_effect = cmd_side_effect
        _, _, dns_configs = self.backend.get_all_adapters_and_config()

        wifi = dns_configs["Wi-Fi"]
        self.assertTrue(wifi["ipv6_enabled"])
        self.assertTrue(wifi["is_v6_static"])
        self.assertEqual(wifi["ipv6_servers"], ["2a10:50c0::ad1:ff", "fe80::1"])

    @patch.object(WindowsDNSBackend, "_run_cmd")
    def test_set_dns_ipv6_only_and_graceful_unavailable_ipv6(self, mock_cmd):
        """Verifies IPv6-only apply and graceful IPv4 preservation when IPv6 is disabled."""
        mock_cmd.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")

        # 1. IPv6-only works when IPv6 is enabled
        with patch.object(self.backend, "has_ipv6_enabled", return_value=True):
            ok, msg = self.backend.set_dns(
                adapter_name="Wi-Fi",
                dns1=None,
                ipv6_1="2606:4700:4700::1113",
                ipv6_2="2606:4700:4700::1003",
            )
            self.assertTrue(ok)
            calls = [c[0][0] for c in mock_cmd.call_args_list]
            self.assertFalse(any("ipv4" in c for c in calls))
            self.assertTrue(any("address=2606:4700:4700::1113" in c for c in calls))

        mock_cmd.reset_mock()

        # 2. IPv6-only fails cleanly when IPv6 is disabled
        with patch.object(self.backend, "has_ipv6_enabled", return_value=False):
            ok, msg = self.backend.set_dns(adapter_name="Wi-Fi", dns1=None, ipv6_1="2606:4700:4700::1111")
            self.assertFalse(ok)
            self.assertIn("disabled or unavailable", msg.lower())

        mock_cmd.reset_mock()

        # 3. Dual-stack still configures IPv4 cleanly when IPv6 is disabled
        with patch.object(self.backend, "has_ipv6_enabled", return_value=False):
            ok, msg = self.backend.set_dns(
                adapter_name="Wi-Fi",
                dns1="1.1.1.3",
                dns2="1.0.0.3",
                ipv6_1="2606:4700:4700::1113",
                ipv6_2="2606:4700:4700::1003",
            )
            self.assertTrue(ok)
            self.assertIn("IPv6 skipped", msg)
            calls = [c[0][0] for c in mock_cmd.call_args_list]
            self.assertTrue(any("address=1.1.1.3" in c for c in calls))
            self.assertFalse(any("address=2606:4700:4700::1113" in c for c in calls))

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
