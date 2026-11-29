"""
DNS Changer Pro - Live Health Monitor & Auto-Failover Engine
Monitors DNS resolution latency in real time and automatically fails over
to a healthy backup provider when degradation or outage is detected.
"""

import threading
import time
from typing import Any, Callable, Dict, List, Optional

from core.logging_utils import get_logger
from core.network import get_current_dns, set_dns, verify_dns_connectivity


def watch_dns(
    adapter_name: str,
    interval: float = 30.0,
    threshold_ms: float = 250.0,
    auto_failover: bool = False,
    backup_provider: Optional[Dict[str, Any]] = None,
    on_tick: Optional[Callable[[Dict[str, Any]], None]] = None,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """
    Runs a live DNS health monitoring loop.
    - Tests active adapter DNS every `interval` seconds.
    - If auto_failover=True:
      - Triggers failover if 2 consecutive failures occur.
      - Triggers failover if latency exceeds threshold_ms for 3 consecutive checks.
    """
    logger = get_logger()
    consecutive_failures = 0
    consecutive_high_latency = 0
    logger.info(f"Started DNS Watcher on adapter '{adapter_name}' (interval={interval}s, auto_failover={auto_failover})")

    # Default fallback provider if none specified: Cloudflare (1.1.1.1)
    fallback = backup_provider or {
        "name": "Cloudflare (1.1.1.1)",
        "dns1": "1.1.1.1",
        "dns2": "1.0.0.1",
        "ipv6_1": "2606:4700:4700::1111",
        "ipv6_2": "2606:4700:4700::1001",
    }

    while True:
        if stop_event and stop_event.is_set():
            break

        current_info = get_current_dns(adapter_name)
        active_servers = current_info.get("servers", [])
        status = "unknown"
        latency: Optional[float] = None
        failover_event: Optional[str] = None

        if not active_servers:
            consecutive_failures += 1
            status = "no_servers"
        else:
            ok, lat, detail = verify_dns_connectivity(active_servers, timeout=min(3.0, interval / 2.0))
            if ok and lat is not None:
                status = "ok"
                latency = lat
                consecutive_failures = 0
                if lat > threshold_ms:
                    consecutive_high_latency += 1
                else:
                    consecutive_high_latency = 0
            else:
                status = "down"
                consecutive_failures += 1
                consecutive_high_latency = 0

        # Check failover triggers
        should_failover = auto_failover and (
            consecutive_failures >= 2 or consecutive_high_latency >= 3
        )

        if should_failover and fallback:
            reason = "consecutive resolution failures" if consecutive_failures >= 2 else f"latency consistently above {threshold_ms}ms"
            failover_msg = f"Auto-failover triggered ({reason})! Switching adapter '{adapter_name}' to {fallback['name']}..."
            logger.warning(failover_msg)
            failover_event = failover_msg

            set_dns(
                adapter_name=adapter_name,
                dns1=fallback["dns1"],
                dns2=fallback.get("dns2"),
                ipv6_1=fallback.get("ipv6_1"),
                ipv6_2=fallback.get("ipv6_2"),
            )
            consecutive_failures = 0
            consecutive_high_latency = 0

        tick_data: Dict[str, Any] = {
            "timestamp": time.time(),
            "adapter": adapter_name,
            "servers": active_servers,
            "status": status,
            "latency_ms": latency,
            "consecutive_failures": consecutive_failures,
            "consecutive_high_latency": consecutive_high_latency,
            "failover_event": failover_event,
        }

        if on_tick:
            try:
                on_tick(tick_data)
            except Exception:
                pass

        # Interruptible sleep
        sleep_step = 0.5
        elapsed = 0.0
        while elapsed < interval:
            if stop_event and stop_event.is_set():
                break
            time.sleep(sleep_step)
            elapsed += sleep_step
