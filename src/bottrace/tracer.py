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
        count_calls: bool = False,
        trace_calls: bool = True,
    ) -> None:
        self._include_prefixes = [os.path.abspath(p) for p in include_prefixes]
        self._stream = stream or sys.stdout
        self._max_events = max_events
        self._count_calls = count_calls
        self._trace_calls = trace_calls
        self._event_count = 0
        self._limit_reached = False
        self._counts: dict[tuple[str, str, int], int] = {}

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
        line = frame.f_code.co_firstlineno

        if event == "call":
            if self._count_calls:
                key = (func_name, filename, line)
                self._counts[key] = self._counts.get(key, 0) + 1
            
            if self._trace_calls:
                print(f"CALL {func_name} {filename}:{line}", file=self._stream)
        elif event == "return":
            if self._trace_calls:
                print(f"RETURN {func_name}", file=self._stream)

        self._event_count += 1
        return self.trace

    def print_summary(self) -> None:
        """Print aggregated call counts."""
        if not self._counts:
            return

        print("\nCall Counts (Top 10):", file=self._stream)
        # Sort by count descending
        sorted_counts = sorted(self._counts.items(), key=lambda x: x[1], reverse=True)
        for (func, fname, line), count in sorted_counts[:10]:
            print(f"{count:4d} calls to {func} ({fname}:{line})", file=self._stream)


def install_call_tracer(
    include_prefixes: Iterable[str],
    stream: TextIO | None = None,
    max_events: int | None = None,
    count_calls: bool = False,
    trace_calls: bool = True,
) -> CallTracer:
    """Install call-only tracing and return the tracer instance."""
    tracer = CallTracer(
        include_prefixes,
        stream=stream,
        max_events=max_events,
        count_calls=count_calls,
        trace_calls=trace_calls,
    )
    sys.settrace(tracer.trace)
    return tracer


def stop_tracer() -> None:
    """Disable tracing."""
    sys.settrace(None)
