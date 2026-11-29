"""
DNS Changer Pro - Backend Factory
Instantiates and returns the operating-system-specific DNS backend.
"""

import sys

from core.backends.base import DNSBackend
from core.backends.linux import LinuxDNSBackend
from core.backends.macos import MacOSDNSBackend
from core.backends.windows import WindowsDNSBackend


def get_backend() -> DNSBackend:
    """Returns the active platform DNS backend."""
    if sys.platform == "win32":
        return WindowsDNSBackend()
    elif sys.platform == "darwin":
        return MacOSDNSBackend()
    return LinuxDNSBackend()
