"""Shared helper utilities for all tool modules."""

from datetime import datetime, timezone
from typing import Any


def _age(timestamp) -> str:
    """Return human-readable age string from a datetime or None."""
    if timestamp is None:
        return "unknown"
    if isinstance(timestamp, str):
        try:
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            return timestamp
    now = datetime.now(timezone.utc)
    delta = now - timestamp
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}m"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h"
    days = hours // 24
    return f"{days}d"


def _conditions(conditions) -> list[dict]:
    """Flatten a list of condition objects into plain dicts."""
    if not conditions:
        return []
    result = []
    for c in conditions:
        entry: dict[str, Any] = {
            "type": c.type,
            "status": c.status,
        }
        if c.reason:
            entry["reason"] = c.reason
        if c.message:
            entry["message"] = c.message
        result.append(entry)
    return result


def _labels(labels: dict | None) -> dict:
    """Return labels dict, defaulting to empty dict."""
    return labels or {}
