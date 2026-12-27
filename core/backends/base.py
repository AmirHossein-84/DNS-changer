"""
DNS Changer Pro - Base DNS Backend
Defines abstract interface and common command execution helpers.
"""

import subprocess
import sys
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

from core.logging_utils import log_command


class DNSBackend(ABC):
    """Abstract base class for platform-specific DNS management backends."""

    def _run_cmd(
        self,
        cmd: List[str],
        timeout: float = 10.0,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        """
        Executes an OS command with strict arguments, encoding safety, and timeout.
        Logs every command execution. Supports synthetic dry-run execution.
        """
        if dry_run:
            msg = "[DRY-RUN] " + " ".join(cmd)
            log_command(cmd, 0, 0.0, stderr="", logger=None)
            return subprocess.CompletedProcess(cmd, 0, stdout=msg, stderr="")

        creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        t0 = time.perf_counter()

        try:
            res = subprocess.run(
                cmd,
                shell=False,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=creation_flags,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            log_command(cmd, res.returncode, elapsed_ms, stderr=res.stderr)
            return res
        except subprocess.TimeoutExpired:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            err_msg = f"Command timed out after {timeout}s: {' '.join(cmd)}"
            log_command(cmd, 124, elapsed_ms, stderr=err_msg)
            return subprocess.CompletedProcess(cmd, 124, stdout="", stderr=err_msg)
        except Exception as e:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            log_command(cmd, 1, elapsed_ms, stderr=str(e))
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr=str(e))

    @abstractmethod
    def get_all_adapters_and_config(
        self,
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Dict[str, Dict[str, Any]]]:
        """Discovers all adapters, primary adapter name, and per-adapter DNS configs."""
        pass

    @abstractmethod
    def get_current_dns(self, adapter_name: str) -> Dict[str, Any]:
        """Queries DNS configuration for a single adapter."""
        pass

    @abstractmethod
    def has_ipv6_enabled(self, adapter_name: str) -> bool:
        """Checks if IPv6 protocol is active on the adapter."""
        pass

    @abstractmethod
    def set_dns(
        self,
        adapter_name: str,
        dns1: Optional[str] = None,
        dns2: Optional[str] = None,
        ipv6_1: Optional[str] = None,
        ipv6_2: Optional[str] = None,
        ipv6_mode: str = "dual_stack",
        doh_url: Optional[str] = None,
        dot_host: Optional[str] = None,
        enable_encrypted: bool = False,
        dry_run: bool = False,
    ) -> Tuple[bool, str]:
        """Configures IPv4 and/or IPv6 DNS servers on the specified adapter."""
        pass

    @abstractmethod
    def clear_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets adapter IPv4 and IPv6 DNS to automatic (DHCP)."""
        pass

    @abstractmethod
    def clear_ipv6_dns(self, adapter_name: str, dry_run: bool = False) -> Tuple[bool, str]:
        """Resets adapter IPv6 DNS to automatic (DHCPv6/RA) without altering IPv4."""
        pass

    @abstractmethod
    def flush_dns_cache(self, dry_run: bool = False) -> Tuple[bool, str]:
        """Flushes the operating system DNS resolver cache."""
        pass
