"""Shared utility functions for bottrace."""

from __future__ import annotations

from typing import Any


def _format_value(value: Any, max_len: int = 100) -> str:
    """Format a value for display, truncating if necessary."""
    try:
        r = repr(value)
    except Exception:
        r = "<error formatting value>"

    if len(r) > max_len:
        return r[:max_len - 3] + "..."
    return r
