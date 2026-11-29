import subprocess
import unittest
from unittest.mock import MagicMock, patch

from core import network
from core.backends.linux import LinuxDNSBackend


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

    # -----------------------------------------------------------------------
    # Upgraded Linux Backend Tests
    # -----------------------------------------------------------------------

    @patch("shutil.which")
    @patch.object(LinuxDNSBackend, "_run_cmd")
    def test_single_con_mod_uuid_and_device_reapply(self, mock_cmd, mock_which):
        """
        Verifies modifying IPv4 and IPv6 in a SINGLE nmcli con mod uuid <uuid> call
        and applying via nmcli device reapply <device> without dropping link via con up.
        """
        mock_which.return_value = "/usr/bin/nmcli"
        backend = LinuxDNSBackend()

        def cmd_side_effect(cmd, **kwargs):
            cmd_str = " ".join(cmd)
            if "con" in cmd and "show" in cmd and "-f" in cmd:
                # Return UUID,NAME,DEVICE line
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout="c4b96781-645b-426b-800a-289547ea8d61:My Home Wi-Fi:wlan0\n",
                    stderr="",
                )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        mock_cmd.side_effect = cmd_side_effect

        with patch.object(backend, "is_networkmanager_active", return_value=True):
            ok, msg = backend.set_dns(
                adapter_name="My Home Wi-Fi",
                dns1="1.1.1.1",
                dns2="1.0.0.1",
                ipv6_1="2606:4700:4700::1111",
                ipv6_2="2606:4700:4700::1001",
            )
            self.assertTrue(ok)

            calls = [c[0][0] for c in mock_cmd.call_args_list]

            # 1. Single con mod call with uuid
            mod_calls = [c for c in calls if c[:3] == ["nmcli", "con", "mod"]]
            self.assertEqual(len(mod_calls), 1, "Expected exactly 1 con mod call for both IPv4 + IPv6")
            mod_cmd = mod_calls[0]
            self.assertIn("uuid", mod_cmd)
            self.assertIn("c4b96781-645b-426b-800a-289547ea8d61", mod_cmd)
            self.assertIn("1.1.1.1 1.0.0.1", mod_cmd)
            self.assertIn("2606:4700:4700::1111 2606:4700:4700::1001", mod_cmd)

            # 2. Device reapply call (preferred over con up)
            reapply_calls = [c for c in calls if c[:3] == ["nmcli", "device", "reapply"]]
            self.assertEqual(len(reapply_calls), 1)
            self.assertEqual(reapply_calls[0][3], "wlan0")

            # 3. No con up call since reapply succeeded
            con_up_calls = [c for c in calls if c[:3] == ["nmcli", "con", "up"]]
            self.assertEqual(len(con_up_calls), 0)

    @patch("shutil.which")
    @patch.object(LinuxDNSBackend, "_run_cmd")
    def test_sudo_n_non_hanging_behavior(self, mock_cmd, mock_which):
        """Verifies nmcli authorization failure triggers non-interactive sudo -n instead of hanging."""
        mock_which.return_value = "/usr/bin/sudo"
        backend = LinuxDNSBackend()

        def cmd_side_effect(cmd, **kwargs):
            if cmd[0] == "nmcli":
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="Error: insufficient privileges.")
            if cmd[:2] == ["sudo", "-n"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="Success via sudo -n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        mock_cmd.side_effect = cmd_side_effect

        with patch("os.geteuid", return_value=1000, create=True):
            res = backend._run_nmcli(["general", "status"])
            self.assertEqual(res.returncode, 0)
            self.assertEqual(res.stdout, "Success via sudo -n")

    @patch("shutil.which")
    @patch.object(LinuxDNSBackend, "_run_cmd")
    def test_systemd_resolved_fallback(self, mock_cmd, mock_which):
        """Verifies automatic fallback to resolvectl when nmcli is absent."""
        # nmcli is missing, resolvectl is present
        mock_which.side_effect = lambda x: "/usr/bin/resolvectl" if x == "resolvectl" else None
        backend = LinuxDNSBackend()

        mock_cmd.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")

        with patch.object(backend, "is_networkmanager_active", return_value=False):
            ok, msg = backend.set_dns(
                adapter_name="eth0",
                dns1="1.1.1.1",
                dns2="1.0.0.1",
            )
            self.assertTrue(ok)

            calls = [c[0][0] for c in mock_cmd.call_args_list]
            resolvectl_calls = [c for c in calls if c[:2] == ["resolvectl", "dns"]]
            self.assertEqual(len(resolvectl_calls), 1)
            self.assertEqual(resolvectl_calls[0], ["resolvectl", "dns", "eth0", "1.1.1.1", "1.0.0.1"])


if __name__ == "__main__":
    unittest.main()
