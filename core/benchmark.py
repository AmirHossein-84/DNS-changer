"""
DNS Changer Pro - Concurrent DNS Benchmark Engine
Measures UDP Port 53 resolution latency, packet loss, and jitter across providers.
"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, List, Optional

from core.models import is_valid_ip


def test_single_dns_latency(
    dns_ip: str,
    domain: str = "cloudflare.com",
    timeout: float = 1.5,
    runs: int = 3,
) -> Dict[str, Any]:
    """
    Measures actual DNS query resolution time (UDP Port 53) against a given DNS server.
    Performs multiple runs to determine min latency, avg latency, and packet loss.
    Does NOT discard previous successful runs if a subsequent run encounters a timeout.
    Lazy-imports dnspython for cold-start speed.
    """
    if not dns_ip or not is_valid_ip(dns_ip) or dns_ip in ("0.0.0.0", "::"):
        return {
            "status": "error",
            "latency": None,
            "min_latency": None,
            "avg_latency": None,
            "packet_loss_pct": 100.0,
            "success_count": 0,
            "total_runs": runs,
            "error": "Invalid IP",
            "resolved_ip": None,
        }

    # Lazy-load dnspython
    import dns.exception
    import dns.resolver

    latencies: List[float] = []
    resolved_ip: Optional[str] = None
    last_err: Optional[str] = None
    success_count = 0

    for _ in range(runs):
        try:
            resolver = dns.resolver.Resolver(configure=False)
            resolver.nameservers = [dns_ip]
            resolver.timeout = timeout
            resolver.lifetime = timeout

            t0 = time.perf_counter()
            answers = resolver.resolve(domain, "A")
            t1 = time.perf_counter()

            latencies.append((t1 - t0) * 1000.0)
            success_count += 1
            if answers and not resolved_ip:
                resolved_ip = str(answers[0])
        except (dns.resolver.Timeout, dns.resolver.LifetimeTimeout):
            last_err = "Request timed out"
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers) as e:
            last_err = f"DNS error: {type(e).__name__}"
        except Exception as e:
            last_err = str(e)

    packet_loss_pct = round((1.0 - (success_count / runs)) * 100.0, 1)

    if success_count > 0:
        avg_latency = round(sum(latencies) / len(latencies), 1)
        min_latency = round(min(latencies), 1)
        return {
            "status": "ok",
            "latency": avg_latency,
            "min_latency": min_latency,
            "avg_latency": avg_latency,
            "packet_loss_pct": packet_loss_pct,
            "success_count": success_count,
            "total_runs": runs,
            "error": None,
            "resolved_ip": resolved_ip,
        }

    return {
        "status": "timeout",
        "latency": None,
        "min_latency": None,
        "avg_latency": None,
        "packet_loss_pct": 100.0,
        "success_count": 0,
        "total_runs": runs,
        "error": last_err or "No response",
        "resolved_ip": None,
    }


def benchmark_provider(
    provider: Dict[str, Any],
    domain: str = "cloudflare.com",
    timeout: float = 1.5,
    runs: int = 2,
) -> Dict[str, Any]:
    """
    Tests both primary and secondary DNS (IPv4, or IPv6 for IPv6-only profiles) concurrently.
    """
    dns1 = (provider.get("dns1") or "").strip()
    dns2 = (provider.get("dns2") or "").strip()
    target1 = dns1 or (provider.get("ipv6_1") or "").strip()
    target2 = dns2 if dns1 else (provider.get("ipv6_2") or "").strip()

    with ThreadPoolExecutor(max_workers=2) as executor:
        future1 = executor.submit(test_single_dns_latency, target1, domain=domain, timeout=timeout, runs=runs)
        future2 = executor.submit(test_single_dns_latency, target2, domain=domain, timeout=timeout, runs=runs) if target2 else None

        res1 = future1.result()
        res2 = future2.result() if future2 else None

    # Calculate best rating
    best_latency: Optional[float] = None
    packet_loss_pct = res1.get("packet_loss_pct", 100.0)

    if res1.get("status") == "ok":
        best_latency = res1["latency"]
    if res2 and res2.get("status") == "ok":
        if best_latency is None or (res2["latency"] is not None and res2["latency"] < best_latency):
            best_latency = res2["latency"]
        packet_loss_pct = min(packet_loss_pct, res2.get("packet_loss_pct", 100.0))

    status = "ok" if (res1.get("status") == "ok" or (res2 and res2.get("status") == "ok")) else "timeout"

    return {
        "provider": provider,
        "name": provider["name"],
        "category": provider.get("category", "General"),
        "dns1": target1,
        "dns2": target2,
        "res1": res1,
        "res2": res2,
        "status": status,
        "latency": best_latency,
        "packet_loss_pct": packet_loss_pct,
    }


def run_benchmark(
    providers: List[Dict[str, Any]],
    domain: str = "cloudflare.com",
    timeout: float = 1.5,
    runs: int = 2,
    progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
    max_workers: int = 32,
) -> List[Dict[str, Any]]:
    """
    Runs high-speed concurrent UDP DNS latency benchmarks across all providers.
    Tests primary and secondary IPs concurrently to eliminate wasted wait time.
    Returns results sorted by: (0 if status == 'ok' else 1, packet_loss_pct, latency or 999999).
    """
    results: List[Dict[str, Any]] = []
    total = len(providers)
    completed = 0

    with ThreadPoolExecutor(max_workers=min(max_workers, max(1, total))) as executor:
        future_to_provider = {
            executor.submit(benchmark_provider, p, domain=domain, timeout=timeout, runs=runs): p
            for p in providers
        }

        for future in as_completed(future_to_provider):
            try:
                res = future.result()
                results.append(res)
            except Exception as e:
                p = future_to_provider[future]
                results.append({
                    "provider": p,
                    "name": p["name"],
                    "category": p.get("category", "General"),
                    "dns1": p.get("dns1", ""),
                    "dns2": p.get("dns2", ""),
                    "res1": {"status": "error", "latency": None, "packet_loss_pct": 100.0, "error": str(e)},
                    "res2": None,
                    "status": "error",
                    "latency": None,
                    "packet_loss_pct": 100.0,
                })

            completed += 1
            if progress_callback:
                progress_callback(completed, total, results[-1])

    # Sort: 1. Status 'ok' before others, 2. lowest packet loss, 3. lowest latency
    results.sort(
        key=lambda x: (
            0 if x.get("status") == "ok" else 1,
            x.get("packet_loss_pct", 100.0),
            x.get("latency") if x.get("latency") is not None else 999999.0,
        )
    )

    return results
