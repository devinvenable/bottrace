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
        exclude_prefixes: Iterable[str] | None = None,
        stream: TextIO | None = None,
        max_events: int | None = None,
        max_depth: int | None = None,
    ) -> None:
        self._include_prefixes = [os.path.abspath(p) for p in include_prefixes]
        self._exclude_prefixes = [os.path.abspath(p) for p in (exclude_prefixes or [])]
        self._stream = stream or sys.stdout
        self._max_events = max_events
        self._max_depth = max_depth
        self._event_count = 0
        self._current_depth = 0
        self._limit_reached = False

    def _is_included(self, filename: str) -> bool:
        if not filename or filename.startswith("<"):
            return False
        abs_path = os.path.abspath(filename)
        # Check exclusions first (they take precedence)
        for prefix in self._exclude_prefixes:
            if abs_path == prefix or abs_path.startswith(prefix + os.sep):
                return False
        # Check inclusions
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
            self._current_depth += 1
            # Only emit if within depth limit (or no limit set)
            if self._max_depth is None or self._current_depth <= self._max_depth:
                line = frame.f_code.co_firstlineno
                print(f"CALL {func_name} {filename}:{line}", file=self._stream)
                self._event_count += 1
        else:  # return
            # Only emit if we emitted the corresponding call
            if self._max_depth is None or self._current_depth <= self._max_depth:
                print(f"RETURN {func_name}", file=self._stream)
                self._event_count += 1
            self._current_depth -= 1

        return self.trace


def install_call_tracer(
    include_prefixes: Iterable[str],
    exclude_prefixes: Iterable[str] | None = None,
    stream: TextIO | None = None,
    max_events: int | None = None,
    max_depth: int | None = None,
) -> CallTracer:
    """Install call-only tracing and return the tracer instance."""
    tracer = CallTracer(
        include_prefixes,
        exclude_prefixes=exclude_prefixes,
        stream=stream,
        max_events=max_events,
        max_depth=max_depth,
    )
    sys.settrace(tracer.trace)
    return tracer


def stop_tracer() -> None:
    """Disable tracing."""
    sys.settrace(None)
