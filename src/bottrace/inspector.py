"""Inspection utilities for bottrace."""

from __future__ import annotations

import traceback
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


def print_exception_snapshot(
    exc: Exception,
    capture_locals: bool = False,
    max_locals_frames: int = 2
) -> None:
    """
    Print an exception snapshot with stack trace and optional locals.
    
    Args:
        exc: The exception to inspect.
        capture_locals: Whether to print local variables for the top frames.
        max_locals_frames: Number of top frames to print locals for (if capture_locals is True).
    """
    print(f"Exception: {type(exc).__name__}({exc})")
    print("\nStack:")
    
    # Get the full traceback
    tb = exc.__traceback__
    
    # Collect frames
    frames = []
    curr = tb
    while curr:
        frames.append(curr)
        curr = curr.tb_next
        
    # Process frames (Most Recent First as per spec example)
    # The traceback object list is from oldest to newest.
    # So we reverse it.
    
    # If the exception happened in the script, the frames will start from the script.
    # But runpy might be involved at the bottom (oldest).
    # We might want to filter out bottrace/runpy frames if they appear, but 
    # runpy usually masks itself or we just see the script frames if we are lucky.
    # For now, just print everything available in the traceback.
    
    reversed_frames = list(reversed(frames))
    
    for i, frame in enumerate(reversed_frames):
        f = frame.tb_frame
        code = f.f_code
        filename = code.co_filename
        name = code.co_name
        lineno = frame.tb_lineno
        
        print(f"  {name}() {filename}:{lineno}")
        
        # Print locals if requested and this is one of the top frames
        if capture_locals and i < max_locals_frames:
            if f.f_locals:
                print("    Locals:")
                # Sort locals for consistent output
                for k in sorted(f.f_locals.keys()):
                    v = f.f_locals[k]
                    print(f"      {k}: {_format_value(v)}")
