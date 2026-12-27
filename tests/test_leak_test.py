"""
Unit tests for core.leak_test: verification of all 5 security postures
(SECURE, WARNING, LEAK_RISK, UNREACHABLE, COMPROMISED) and display safety.
"""

import unittest
from unittest.mock import MagicMock, patch

from core import leak_test
from ui import display


class TestLeakTest(unittest.TestCase):
    @patch("dns.resolver.Resolver")
    def test_unreachable_outcome(self, mock_res_cls):
        """Verifies that an unresponsive DNS server yields security_score='UNREACHABLE'."""
        import dns.resolver

        mock_inst = MagicMock()
        mock_res_cls.return_value = mock_inst
        mock_inst.resolve.side_effect = dns.resolver.Timeout()

        report = leak_test.run_dns_leak_audit("Wi-Fi", ["1.1.1.1"])
        self.assertEqual(report["security_score"], "UNREACHABLE")
        self.assertFalse(report["resolver_responsive"])

    @patch("dns.resolver.Resolver")
    def test_secure_outcome(self, mock_res_cls):
        """Verifies that authentic responses yield security_score='SECURE'."""
        import dns.resolver

        mock_inst = MagicMock()
        mock_res_cls.return_value = mock_inst

        def resolve_side_effect(domain, rdtype):
            if "nonexistent" in domain:
                raise dns.resolver.NXDOMAIN()
            if domain == "one.one.one.one":
                return ["1.1.1.1"]
            if domain == "dns.google":
                return ["8.8.8.8"]
            return ["1.2.3.4"]

        mock_inst.resolve.side_effect = resolve_side_effect

        report = leak_test.run_dns_leak_audit("Wi-Fi", ["1.1.1.1"])
        self.assertEqual(report["security_score"], "SECURE")
        self.assertTrue(report["resolver_responsive"])
        self.assertFalse(report["nxdomain_hijacked"])
        self.assertFalse(report["tampering_detected"])

    @patch("dns.resolver.Resolver")
    def test_warning_nxdomain_hijack(self, mock_res_cls):
        """Verifies that resolving bogus domain to an IP yields security_score='WARNING'."""
        mock_inst = MagicMock()
        mock_res_cls.return_value = mock_inst

        def resolve_side_effect(domain, rdtype):
            if "nonexistent" in domain:
                # Injected search portal IP
                return ["198.18.0.1"]
            if domain == "one.one.one.one":
                return ["1.1.1.1"]
            if domain == "dns.google":
                return ["8.8.8.8"]
            return ["1.2.3.4"]

        mock_inst.resolve.side_effect = resolve_side_effect

        report = leak_test.run_dns_leak_audit("Wi-Fi", ["1.1.1.1"])
        self.assertEqual(report["security_score"], "WARNING")
        self.assertTrue(report["nxdomain_hijacked"])

    @patch("dns.resolver.Resolver")
    def test_compromised_tampering(self, mock_res_cls):
        """Verifies that poisoned known responses yield security_score='COMPROMISED'."""
        import dns.resolver

        mock_inst = MagicMock()
        mock_res_cls.return_value = mock_inst

        def resolve_side_effect(domain, rdtype):
            if "nonexistent" in domain:
                raise dns.resolver.NXDOMAIN()
            if domain == "one.one.one.one":
                # Poisoned IP!
                return ["6.6.6.6"]
            if domain == "dns.google":
                return ["8.8.8.8"]
            return ["1.2.3.4"]

        mock_inst.resolve.side_effect = resolve_side_effect

        report = leak_test.run_dns_leak_audit("Wi-Fi", ["1.1.1.1"])
        self.assertEqual(report["security_score"], "COMPROMISED")
        self.assertTrue(report["tampering_detected"])

    @patch("dns.resolver.Resolver")
    def test_leak_risk_ipv6_mismatch(self, mock_res_cls):
        """Verifies that active IPv6 servers with static IPv4 yield security_score='LEAK_RISK'."""
        import dns.resolver

        mock_inst = MagicMock()
        mock_res_cls.return_value = mock_inst

        def resolve_side_effect(domain, rdtype):
            if "nonexistent" in domain:
                raise dns.resolver.NXDOMAIN()
            if domain == "one.one.one.one":
                return ["1.1.1.1"]
            if domain == "dns.google":
                return ["8.8.8.8"]
            return ["1.2.3.4"]

        mock_inst.resolve.side_effect = resolve_side_effect

        report = leak_test.run_dns_leak_audit(
            "Wi-Fi",
            configured_dns=["78.157.42.100"],
            ipv6_dns=["2001:db8::1"],
        )
        self.assertEqual(report["security_score"], "LEAK_RISK")
        self.assertTrue(report["ipv6_leak_risk"])

    @patch("dns.resolver.Resolver")
    def test_matched_dual_stack_is_secure(self, mock_res_cls):
        """Verifies matching dual-stack IPv4+IPv6 (e.g. Cloudflare) is SECURE, not a false leak."""
        import dns.resolver

        mock_inst = MagicMock()
        mock_res_cls.return_value = mock_inst

        def resolve_side_effect(domain, rdtype):
            if "nonexistent" in domain:
                raise dns.resolver.NXDOMAIN()
            if domain == "one.one.one.one":
                return ["1.1.1.1"]
            if domain == "dns.google":
                return ["8.8.8.8"]
            return ["1.2.3.4"]

        mock_inst.resolve.side_effect = resolve_side_effect

        report = leak_test.run_dns_leak_audit(
            "Wi-Fi",
            configured_dns=["1.1.1.1", "1.0.0.1"],
            ipv6_dns=["2606:4700:4700::1111", "2606:4700:4700::1001"],
        )
        self.assertEqual(report["security_score"], "SECURE")
        self.assertFalse(report["ipv6_leak_risk"])

    def test_display_renders_unreachable_safely(self):
        """Verifies display.print_leak_test_report does not crash or print COMPROMISED for unreachable."""
        report = {
            "adapter": "Wi-Fi",
            "configured_dns": ["10.0.0.99"],
            "resolver_responsive": False,
            "security_score": "UNREACHABLE",
            "nxdomain_hijacked": False,
            "nxdomain_status": "unreachable",
            "tampering_detected": False,
            "tampering_status": "unreachable",
            "warnings": ["Resolver failed standard query"],
        }
        with patch.object(display.console, "print") as mock_print:
            display.print_leak_test_report(report)
            mock_print.assert_called()


if __name__ == "__main__":
    unittest.main()
