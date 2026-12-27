"""
Unit tests for core.benchmark: packet loss tolerance, timeout recovery, and sorting.
"""

import unittest
from unittest.mock import MagicMock, patch

from core import benchmark


class TestBenchmark(unittest.TestCase):
    @patch("dns.resolver.Resolver")
    def test_single_timeout_does_not_abort_all_runs(self, mock_resolver_cls):
        """
        Fixes Bug #26: Verifies that if 1 of 3 runs times out, earlier successful
        runs are preserved, returning status='ok' and packet_loss_pct=33.3.
        """
        import dns.resolver

        mock_inst = MagicMock()
        mock_resolver_cls.return_value = mock_inst

        # Run 1 succeeds, Run 2 times out, Run 3 succeeds
        mock_inst.resolve.side_effect = [
            ["1.1.1.1"],
            dns.resolver.Timeout(),
            ["1.1.1.1"],
        ]

        res = benchmark.test_single_dns_latency(
            "1.1.1.1",
            domain="cloudflare.com",
            timeout=1.0,
            runs=3,
        )

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["success_count"], 2)
        self.assertEqual(res["total_runs"], 3)
        self.assertEqual(res["packet_loss_pct"], 33.3)
        self.assertIsNotNone(res["latency"])
        self.assertIsNotNone(res["min_latency"])

    @patch("dns.resolver.Resolver")
    def test_complete_timeout_returns_timeout_status(self, mock_resolver_cls):
        """Verifies that when all runs fail, status is 'timeout' with 100% loss."""
        import dns.resolver

        mock_inst = MagicMock()
        mock_resolver_cls.return_value = mock_inst
        mock_inst.resolve.side_effect = dns.resolver.Timeout()

        res = benchmark.test_single_dns_latency(
            "1.1.1.1",
            domain="cloudflare.com",
            timeout=1.0,
            runs=2,
        )

        self.assertEqual(res["status"], "timeout")
        self.assertEqual(res["success_count"], 0)
        self.assertEqual(res["packet_loss_pct"], 100.0)
        self.assertIsNone(res["latency"])

    def test_benchmark_sorting_order(self):
        """Verifies sorting: status='ok' first, then lowest loss, then lowest latency."""
        mock_providers = [
            {"name": "Slow", "dns1": "1.1.1.1", "status": "ok", "packet_loss_pct": 0.0, "latency": 80.0},
            {"name": "Dead", "dns1": "2.2.2.2", "status": "timeout", "packet_loss_pct": 100.0, "latency": None},
            {"name": "Fast_With_Loss", "dns1": "3.3.3.3", "status": "ok", "packet_loss_pct": 50.0, "latency": 10.0},
            {"name": "Fastest_Clean", "dns1": "4.4.4.4", "status": "ok", "packet_loss_pct": 0.0, "latency": 15.0},
        ]

        with patch("core.benchmark.benchmark_provider") as mock_bp:
            def bp_side_effect(p, **kwargs):
                return {
                    "provider": p,
                    "name": p["name"],
                    "category": "General",
                    "dns1": p["dns1"],
                    "dns2": "",
                    "status": p["status"],
                    "latency": p["latency"],
                    "packet_loss_pct": p["packet_loss_pct"],
                }

            mock_bp.side_effect = bp_side_effect
            results = benchmark.run_benchmark(mock_providers)

            names = [r["name"] for r in results]
            # Fastest_Clean (0% loss, 15ms) -> Slow (0% loss, 80ms) -> Fast_With_Loss (50% loss) -> Dead (timeout)
            self.assertEqual(names, ["Fastest_Clean", "Slow", "Fast_With_Loss", "Dead"])

    @patch("dns.resolver.Resolver")
    def test_benchmark_ipv6_only_provider(self, mock_resolver_cls):
        """Verifies benchmark_provider tests ipv6_1/ipv6_2 for IPv6-only profiles."""
        mock_inst = MagicMock()
        mock_resolver_cls.return_value = mock_inst
        mock_inst.resolve.return_value = ["1.1.1.1"]

        res = benchmark.benchmark_provider(
            {"name": "Custom IPv6", "dns1": "", "dns2": "", "ipv6_1": "2606:4700:4700::1111", "ipv6_2": ""},
            domain="cloudflare.com",
            runs=1,
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["dns1"], "2606:4700:4700::1111")


if __name__ == "__main__":
    unittest.main()
