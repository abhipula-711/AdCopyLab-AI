"""Logging and small shared helpers."""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from config.settings import LOG_DIR

_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),   # Google API keys
    re.compile(r"fc-[0-9A-Za-z]{16,}"),        # Firecrawl keys
]


class RedactSecrets(logging.Filter):
    """Masks anything that looks like an API key before it reaches a log."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pat in _SECRET_PATTERNS:
            msg = pat.sub("[REDACTED]", msg)
        record.msg, record.args = msg, ()
        return True


_configured = False


def get_logger(name: str) -> logging.Logger:
    global _configured
    if not _configured:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        for h in (
            logging.StreamHandler(),
            RotatingFileHandler(LOG_DIR / "app.log", maxBytes=1_000_000, backupCount=3),
        ):
            h.setFormatter(fmt)
            h.addFilter(RedactSecrets())
            root.addHandler(h)
        _configured = True
    return logging.getLogger(name)
