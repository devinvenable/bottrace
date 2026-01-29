"""Tracing utilities for bottrace."""

from __future__ import annotations

import os
import sys
from typing import Iterable, TextIO


class MaxEventsReached(Exception):
    """Raised when max_events limit is reached."""

    pass


class CallTracer:
    """Emit call/return events for frames within configured prefixes."""

    def __init__(
        self,
        include_prefixes: Iterable[str],
        stream: TextIO | None = None,
        max_events: int | None = None,
    ) -> None:
        self._include_prefixes = [os.path.abspath(p) for p in include_prefixes]
        self._stream = stream or sys.stdout
        self._max_events = max_events
        self._event_count = 0
        self._limit_reached = False

    def _is_included(self, filename: str) -> bool:
        if not filename or filename.startswith("<"):
            return False
        abs_path = os.path.abspath(filename)
        for prefix in self._include_prefixes:
            if abs_path == prefix or abs_path.startswith(prefix + os.sep):
                return True
        return False

    def trace(self, frame, event: str, arg):
        if self._limit_reached:
            return None  # Stop tracing entirely

        if event not in {"call", "return"}:
            return self.trace

        filename = frame.f_code.co_filename
        if not self._is_included(filename):
            return self.trace

        # Check event limit before emitting
        if self._max_events is not None and self._event_count >= self._max_events:
            self._limit_reached = True
            print(f"MAX_EVENTS reached ({self._max_events})", file=self._stream)
            sys.settrace(None)  # Stop tracing
            return None

        func_name = frame.f_code.co_name
        if event == "call":
            line = frame.f_code.co_firstlineno
            print(f"CALL {func_name} {filename}:{line}", file=self._stream)
        else:
            print(f"RETURN {func_name}", file=self._stream)

        self._event_count += 1
        return self.trace


def install_call_tracer(
    include_prefixes: Iterable[str],
    stream: TextIO | None = None,
    max_events: int | None = None,
) -> CallTracer:
    """Install call-only tracing and return the tracer instance."""
    tracer = CallTracer(include_prefixes, stream=stream, max_events=max_events)
    sys.settrace(tracer.trace)
    return tracer


def stop_tracer() -> None:
    """Disable tracing."""
    sys.settrace(None)
