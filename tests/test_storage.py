"""
Unit tests for core.storage: atomic persistence, config directories,
IP validation, favorites pinning, undo history stack, and profile import/export.
"""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import storage
from core.models import AppSettings, is_valid_ip, is_valid_ipv4, is_valid_ipv6


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_dir = Path(self.temp_dir.name)
        # Point storage to isolated temp directory for testing
        self.patcher = patch("core.storage.get_config_dir", return_value=self.config_dir)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.temp_dir.cleanup()

    def test_ip_validators(self):
        """Tests strict stdlib-based IPv4 and IPv6 address validation."""
        # Valid IPv4
        self.assertTrue(is_valid_ipv4("1.1.1.1"))
        self.assertTrue(is_valid_ipv4("8.8.8.8"))
        self.assertTrue(is_valid_ipv4("10.202.10.202"))

        # Invalid IPv4
        self.assertFalse(is_valid_ipv4("999.999.999.999"))
        self.assertFalse(is_valid_ipv4("256.1.1.1"))
        self.assertFalse(is_valid_ipv4("1.1.1.1.1"))
        self.assertFalse(is_valid_ipv4("abc"))
        self.assertFalse(is_valid_ipv4(""))

        # Valid IPv6
        self.assertTrue(is_valid_ipv6("2606:4700:4700::1111"))
        self.assertTrue(is_valid_ipv6("2001:4860:4860::8888"))
        self.assertTrue(is_valid_ipv6("::1"))
        self.assertTrue(is_valid_ipv6("fe80::1"))

        # Invalid IPv6
        self.assertFalse(is_valid_ipv6("1.1.1.1"))
        self.assertFalse(is_valid_ipv6("2606:4700:4700:::1111"))
        self.assertFalse(is_valid_ipv6("xyz::1"))

        # is_valid_ip checks both
        self.assertTrue(is_valid_ip("1.1.1.1"))
        self.assertTrue(is_valid_ip("2606:4700:4700::1111"))
        self.assertFalse(is_valid_ip("invalid_ip"))

    def test_atomic_write_and_recovery(self):
        """Tests atomic JSON file writing and graceful handling of corrupted files."""
        data = {"test_key": "test_val", "number": 42}
        ok = storage._write_config_raw(data)
        self.assertTrue(ok)

        read_data = storage._read_config_raw()
        self.assertEqual(read_data.get("test_key"), "test_val")
        self.assertEqual(read_data.get("number"), 42)

        # Corrupt file contents
        config_path = storage.get_config_file_path()
        with open(config_path, "w", encoding="utf-8") as f:
            f.write("INVALID JSON CONTENT {{{")

        corrupt_read = storage._read_config_raw()
        self.assertEqual(corrupt_read, {})

    def test_favorites_pinning_order(self):
        """Verifies pinned favorites genuinely appear first at indices 0..k-1."""
        favs = ["Electro", "Cloudflare (1.1.1.1)"]
        cfg = storage._read_config_raw()
        cfg["favorites"] = favs
        storage._write_config_raw(cfg)

        providers = storage.get_all_providers(pin_favorites=True)
        self.assertGreaterEqual(len(providers), 2)
        self.assertEqual(providers[0]["name"], "Electro")
        self.assertEqual(providers[1]["name"], "Cloudflare (1.1.1.1)")

    def test_multi_step_undo_history_stack(self):
        """Tests multi-step LIFO history stack and depth capping at 10 entries."""
        adapter = "Test_Adapter"

        # Push 3 states
        storage.push_dns_history(adapter, {"servers": ["1.1.1.1"], "is_dhcp": False})
        storage.push_dns_history(adapter, {"servers": ["8.8.8.8"], "is_dhcp": False})
        storage.push_dns_history(adapter, {"servers": ["9.9.9.9"], "is_dhcp": False})

        stack = storage.get_history_stack(adapter)
        self.assertEqual(len(stack), 3)

        # Peek top
        top = storage.get_previous_dns(adapter)
        self.assertIsNotNone(top)
        self.assertEqual(top["servers"], ["9.9.9.9"])

        # Pop 1: should be 9.9.9.9
        p1 = storage.pop_dns_history(adapter)
        self.assertEqual(p1["servers"], ["9.9.9.9"])

        # Pop 2: should be 8.8.8.8
        p2 = storage.pop_dns_history(adapter)
        self.assertEqual(p2["servers"], ["8.8.8.8"])

        # Pop 3: should be 1.1.1.1
        p3 = storage.pop_dns_history(adapter)
        self.assertEqual(p3["servers"], ["1.1.1.1"])

        # Stack empty
        self.assertIsNone(storage.pop_dns_history(adapter))

        # Test capping at 10 items
        for i in range(15):
            storage.push_dns_history(adapter, {"servers": [f"10.0.0.{i}"], "is_dhcp": False})

        stack_capped = storage.get_history_stack(adapter)
        self.assertEqual(len(stack_capped), 10)
        self.assertEqual(stack_capped[-1]["servers"], ["10.0.0.14"])

    def test_iranian_private_ip_recognition(self):
        """
        CRITICAL: Verifies Iranian RFC 1918 private-IP DNS servers
        (10.202.10.202, 10.202.10.10, 172.29.2.100) are recognized correctly.
        """
        # 403 Online
        match_403 = storage.match_dns_provider_details(["10.202.10.202", "10.202.10.102"])
        self.assertIsNotNone(match_403)
        self.assertEqual(match_403["name"], "403 Online")

        # Radar Game
        match_radar = storage.match_dns_provider_details(["10.202.10.10", "10.202.10.11"])
        self.assertIsNotNone(match_radar)
        self.assertEqual(match_radar["name"], "Radar Game")

        # Host Iran
        match_host = storage.match_dns_provider_details(["172.29.2.100", "172.29.0.100"])
        self.assertIsNotNone(match_host)
        self.assertEqual(match_host["name"], "Host Iran")

        # Identify by primary alone
        self.assertEqual(storage.identify_dns_provider(["10.202.10.202"]), "403 Online")
        self.assertEqual(storage.identify_dns_provider(["172.29.2.100"]), "Host Iran")

    def test_find_provider_by_query_strict_validation(self):
        """Tests strict query resolution: custom IPs, fuzzy names, rejecting invalid IPs."""
        # Valid custom IP
        res_ip = storage.find_provider_by_query("1.1.1.1, 1.0.0.1")
        self.assertIsNotNone(res_ip)
        self.assertEqual(res_ip["dns1"], "1.1.1.1")
        self.assertEqual(res_ip["dns2"], "1.0.0.1")

        # Invalid IP: must return None (not crash, not match partial)
        res_bad = storage.find_provider_by_query("999.999.999.999")
        self.assertIsNone(res_bad)

        # Fuzzy name match
        res_fuzzy = storage.find_provider_by_query("shecan")
        self.assertIsNotNone(res_fuzzy)
        self.assertIn("Shecan", res_fuzzy["name"])

    def test_export_and_import_profiles(self):
        """Tests profile export and schema/IP-validated import."""
        # Add custom profile
        storage.add_custom_dns("Test Custom", "1.2.3.4", "1.2.3.5", desc="My Custom")

        export_file = str(self.config_dir / "exported_profiles.json")
        ok, msg = storage.export_profiles(export_file)
        self.assertTrue(ok)
        self.assertTrue(Path(export_file).exists())

        # Test valid import
        ok_imp, msg_imp = storage.import_profiles(export_file, merge=True)
        self.assertTrue(ok_imp)

        # Test invalid IP rejection on import
        bad_json = str(self.config_dir / "bad_profiles.json")
        with open(bad_json, "w", encoding="utf-8") as f:
            json.dump({
                "custom_dns": [{"name": "Bad Profile", "dns1": "999.999.999.999"}]
            }, f)

        ok_bad, msg_bad = storage.import_profiles(bad_json)
        self.assertFalse(ok_bad)
        self.assertIn("invalid", msg_bad.lower())


if __name__ == "__main__":
    unittest.main()
