"""T011: Logging infrastructure for speckit-auto."""

from __future__ import annotations

import logging
import sys

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%H:%M:%S"
_configured = False


def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logging for speckit-auto."""
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    root = logging.getLogger("speckit_auto")
    root.setLevel(level)
    root.addHandler(handler)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Get a logger under the speckit_auto namespace."""
    setup_logging()
    return logging.getLogger(f"speckit_auto.{name}")
