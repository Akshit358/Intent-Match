"""Structured logging setup."""

import logging
import sys
from typing import Any

from pythonjsonlogger import jsonlogger

from app.core.config import get_settings


def configure_logging() -> None:
    """Configure root logger with JSON formatter in non-local environments."""

    settings = get_settings()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(settings.log_level)

    handler = logging.StreamHandler(sys.stdout)
    if settings.app_env in {"production", "docker"}:
        formatter: logging.Formatter = jsonlogger.JsonFormatter(
            "%(asctime)s %(name)s %(levelname)s %(message)s",
        )
    else:
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )
    handler.setFormatter(formatter)
    root.addHandler(handler)


def log_extra(**kwargs: Any) -> dict[str, Any]:
    """Attach structured fields for JSON logs."""

    return {"extra": kwargs}
