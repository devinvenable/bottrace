"""Shared utility functions for bottrace."""

from __future__ import annotations

import os
from typing import Any


def is_included(
    filename: str,
    include_prefixes: list[str],
    exclude_prefixes: list[str],
) -> bool:
    """Check if a filename is within included prefixes and not excluded.

    Prefixes should already be absolute paths.
    """
    if not filename or filename.startswith("<"):
        return False
    abs_path = os.path.abspath(filename)
    for prefix in exclude_prefixes:
        if abs_path == prefix or abs_path.startswith(prefix + os.sep):
            return False
    for prefix in include_prefixes:
        if abs_path == prefix or abs_path.startswith(prefix + os.sep):
            return True
    return False


def _format_value(value: Any, max_len: int = 100) -> str:
    """Format a value for display, truncating if necessary."""
    try:
        r = repr(value)
    except Exception:
        r = "<error formatting value>"

    if len(r) > max_len:
        return r[:max_len - 3] + "..."
    return r
