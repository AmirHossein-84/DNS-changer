import unittest
from unittest.mock import MagicMock, patch
import subprocess
from core import network


class TestLinuxNetwork(unittest.TestCase):
    def test_is_networkmanager_available(self):
        # Should return a boolean without crashing
        res = network.is_networkmanager_available()
        self.assertIsInstance(res, bool)

    def test_get_all_adapters_and_config_live(self):
        if not network.IS_LINUX or not network.is_networkmanager_available():
            self.skipTest("Skipping live test: Linux / NetworkManager not active")

        adapters, primary_name, dns_configs = network.get_all_adapters_and_config()
        self.assertIsInstance(adapters, list)
        self.assertTrue(len(adapters) > 0, "Expected at least one adapter on system with NetworkManager")

        # Verify adapter keys
        for adapter in adapters:
            self.assertIn("name", adapter)
            self.assertIn("admin_state", adapter)
            self.assertIn("state", adapter)
            self.assertIn("type", adapter)
            self.assertIn(adapter["state"], ("Connected", "Disconnected"))
            self.assertIn(adapter["type"], ("Wireless", "Dedicated", "VPN"))

        # Verify dns_configs keys
        for name, config in dns_configs.items():
            self.assertIn("servers", config)
            self.assertIn("static_servers", config)
            self.assertIn("dhcp_servers", config)
            self.assertIn("is_static", config)
            self.assertIn("is_dhcp", config)
            self.assertIn("is_router_default", config)
            self.assertIn("ips", config)
            self.assertIn("gateways", config)
            self.assertIsInstance(config["servers"], list)
            self.assertIsInstance(config["is_static"], bool)
            self.assertIsInstance(config["is_dhcp"], bool)

        if primary_name:
            self.assertIn(primary_name, dns_configs)

    def test_get_current_dns_live(self):
        if not network.IS_LINUX or not network.is_networkmanager_available():
            self.skipTest("Skipping live test: Linux / NetworkManager not active")

        adapters, primary_name, _ = network.get_all_adapters_and_config()
        if adapters:
            target = primary_name or adapters[0]["name"]
            dns_info = network.get_current_dns(target)
            self.assertIn("servers", dns_info)
            self.assertIn("is_static", dns_info)
            self.assertIn("is_dhcp", dns_info)
            self.assertIn("is_router_default", dns_info)

    def test_has_ipv6_enabled_live(self):
        if not network.IS_LINUX or not network.is_networkmanager_available():
            self.skipTest("Skipping live test: Linux / NetworkManager not active")

        adapters, primary_name, _ = network.get_all_adapters_and_config()
        if adapters:
            target = primary_name or adapters[0]["name"]
            enabled = network.has_ipv6_enabled(target)
            self.assertIsInstance(enabled, bool)

    def test_flush_dns_cache_live(self):
        if not network.IS_LINUX:
            self.skipTest("Skipping live test: Linux not active")

        ok, msg = network.flush_dns_cache()
        self.assertTrue(ok)
        self.assertIsInstance(msg, str)

    @patch("shutil.which")
    @patch("subprocess.run")
    def test_set_dns_mocked_argv(self, mock_run, mock_which):
        mock_which.return_value = "/usr/bin/nmcli"
        mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

        with patch("core.network.IS_LINUX", True):
            ok, msg = network.set_dns(
                "My Home Wi-Fi",
                "1.1.1.1",
                "1.0.0.1",
                ipv6_1="2606:4700:4700::1111",
                ipv6_2="2606:4700:4700::1001",
            )
            self.assertTrue(ok)

            # Verify nmcli args
            calls = [call[0][0] for call in mock_run.call_args_list]
            # Must have called nmcli con mod with safe argv list
            mod_call = None
            for c in calls:
                if c[:3] == ["nmcli", "con", "mod"] and c[3] == "My Home Wi-Fi":
                    mod_call = c
                    break

            self.assertIsNotNone(mod_call)
            self.assertIn("ipv4.dns", mod_call)
            self.assertIn("1.1.1.1 1.0.0.1", mod_call)
            self.assertIn("ipv4.ignore-auto-dns", mod_call)
            self.assertIn("yes", mod_call)

    @patch("shutil.which")
    @patch("subprocess.run")
    def test_clear_dns_mocked_argv(self, mock_run, mock_which):
        mock_which.return_value = "/usr/bin/nmcli"
        mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

        with patch("core.network.IS_LINUX", True):
            ok, msg = network.clear_dns("Office Ethernet 2")
            self.assertTrue(ok)

            calls = [call[0][0] for call in mock_run.call_args_list]
            mod_call = None
            for c in calls:
                if c[:3] == ["nmcli", "con", "mod"] and c[3] == "Office Ethernet 2":
                    mod_call = c
                    break

            self.assertIsNotNone(mod_call)
            self.assertIn("ipv4.dns", mod_call)
            self.assertIn("", mod_call)
            self.assertIn("ipv4.ignore-auto-dns", mod_call)
            self.assertIn("no", mod_call)


if __name__ == "__main__":
    unittest.main()
