"""
DNS Changer Pro - Logging Utilities
Provides rotating file logging and debug command tracing.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
from typing import List, Optional

_LOGGER: Optional[logging.Logger] = None


def get_logger() -> logging.Logger:
    """Returns the package logger instance, initializing if needed."""
    global _LOGGER
    if _LOGGER is None:
        _LOGGER = setup_logging()
    return _LOGGER


def setup_logging(debug: bool = False, log_file: Optional[Path] = None) -> logging.Logger:
    """
    Initializes and configures the package logger.
    - Writes rotating logs (1MB max, 3 backups) to OS config directory.
    - If debug=True, sets DEBUG level and attaches stderr stream handler.
    """
    global _LOGGER
    logger = logging.getLogger("dns_changer")
    logger.setLevel(logging.DEBUG if debug else logging.INFO)

    # Clear existing handlers to avoid duplicates on re-setup
    logger.handlers.clear()

    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Determine log file path
    if log_file is None:
        try:
            from core.storage import get_config_dir
            log_dir = get_config_dir()
        except Exception:
            log_dir = Path.home() / ".dns-changer"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file = log_dir / "dns-changer.log"
        except Exception:
            log_file = None

    if log_file:
        try:
            file_handler = RotatingFileHandler(
                str(log_file),
                maxBytes=1_048_576,  # 1 MB
                backupCount=3,
                encoding="utf-8",
                errors="replace",
            )
            file_handler.setLevel(logging.DEBUG if debug else logging.INFO)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except Exception:
            pass  # Fall back gracefully if filesystem is read-only

    if debug:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setLevel(logging.DEBUG)
        stream_formatter = logging.Formatter("[%(levelname)s] %(message)s")
        stream_handler.setFormatter(stream_formatter)
        logger.addHandler(stream_handler)

    _LOGGER = logger
    return logger


def log_command(
    cmd: List[str],
    returncode: int,
    elapsed_ms: float,
    stderr: str = "",
    logger: Optional[logging.Logger] = None,
) -> None:
    """Logs an executed OS command and its execution metrics at DEBUG level."""
    active_logger = logger or get_logger()
    cmd_str = " ".join(cmd)
    sanitized_err = stderr.strip().replace("\r", "").replace("\n", " ") if stderr else ""
    msg = f"CMD: {cmd_str} | RC: {returncode} | TIME: {elapsed_ms:.1f}ms"
    if sanitized_err:
        msg += f" | STDERR: {sanitized_err[:200]}"
    active_logger.debug(msg)
