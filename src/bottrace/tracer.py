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
        count_calls: bool = False,
        call_counts_limit: int = 10,
        trace_calls: bool = True,
        no_comprehensions: bool = False,
    ) -> None:
        self._include_prefixes = [os.path.abspath(p) for p in include_prefixes]
        self._exclude_prefixes = [os.path.abspath(p) for p in (exclude_prefixes or [])]
        self._stream = stream or sys.stdout
        self._max_events = max_events
        self._max_depth = max_depth
        self._count_calls = count_calls
        self._call_counts_limit = call_counts_limit
        self._trace_calls = trace_calls
        self._no_comprehensions = no_comprehensions
        self._event_count = 0
        self._current_depth = 0
        self._limit_reached = False
        self._counts: dict[tuple[str, str, int], int] = {}
        self._comprehension_names = {"<listcomp>", "<dictcomp>", "<setcomp>", "<genexpr>"}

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

        if self._no_comprehensions and frame.f_code.co_name in self._comprehension_names:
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
            self._current_depth += 1

            # Count calls if enabled (regardless of depth)
            if self._count_calls:
                key = (func_name, filename, line)
                self._counts[key] = self._counts.get(key, 0) + 1

            # Only emit if within depth limit (or no limit set) and trace_calls enabled
            if self._trace_calls and (self._max_depth is None or self._current_depth <= self._max_depth):
                print(f"CALL {func_name} {filename}:{line}", file=self._stream)
                self._event_count += 1
        else:  # return
            # Only emit if we would have emitted the corresponding call
            if self._trace_calls and (self._max_depth is None or self._current_depth <= self._max_depth):
                print(f"RETURN {func_name}", file=self._stream)
                self._event_count += 1
            self._current_depth -= 1

        return self.trace

    def print_summary(self, stream: TextIO | None = None) -> None:
        """Print aggregated call counts.

        Args:
            stream: Optional stream to print to (defaults to self._stream).
                    Useful for printing to stderr on timeout before os._exit().
        """
        if not self._counts:
            return

        out = stream or self._stream
        print(f"\nCall Counts (Top {self._call_counts_limit}):", file=out)
        # Sort by count descending
        sorted_counts = sorted(self._counts.items(), key=lambda x: x[1], reverse=True)
        for (func, fname, line), count in sorted_counts[: self._call_counts_limit]:
            print(f"{count:4d} calls to {func} ({fname}:{line})", file=out)


def _reserve_monitoring_tool_id(preferred_ids: Iterable[int], name: str) -> int:
    if not hasattr(sys, "monitoring"):
        raise RuntimeError("sys.monitoring is not available on this Python version")
    for tool_id in preferred_ids:
        try:
            if sys.monitoring.get_tool(tool_id) is None:
                sys.monitoring.use_tool_id(tool_id, name)
                return tool_id
        except ValueError:
            continue
    raise RuntimeError("No free sys.monitoring tool IDs available")


class MonitoringCallTracer:
    """Emit call/return events using sys.monitoring (Python 3.12+)."""

    _tool_id_candidates = (3, 4, 2, 5)

    def __init__(
        self,
        include_prefixes: Iterable[str],
        exclude_prefixes: Iterable[str] | None = None,
        stream: TextIO | None = None,
        max_events: int | None = None,
        max_depth: int | None = None,
        count_calls: bool = False,
        call_counts_limit: int = 10,
        trace_calls: bool = True,
        no_comprehensions: bool = False,
    ) -> None:
        self._include_prefixes = [os.path.abspath(p) for p in include_prefixes]
        self._exclude_prefixes = [os.path.abspath(p) for p in (exclude_prefixes or [])]
        self._stream = stream or sys.stdout
        self._max_events = max_events
        self._max_depth = max_depth
        self._count_calls = count_calls
        self._call_counts_limit = call_counts_limit
        self._trace_calls = trace_calls
        self._no_comprehensions = no_comprehensions
        self._event_count = 0
        self._current_depth = 0
        self._limit_reached = False
        self._counts: dict[tuple[str, str, int], int] = {}
        self._comprehension_names = {"<listcomp>", "<dictcomp>", "<setcomp>", "<genexpr>"}
        self._tool_id: int | None = None
        self._installed = False

    def _is_included(self, filename: str) -> bool:
        if not filename or filename.startswith("<"):
            return False
        abs_path = os.path.abspath(filename)
        for prefix in self._exclude_prefixes:
            if abs_path == prefix or abs_path.startswith(prefix + os.sep):
                return False
        for prefix in self._include_prefixes:
            if abs_path == prefix or abs_path.startswith(prefix + os.sep):
                return True
        return False

    def _check_limit(self) -> bool:
        if self._max_events is not None and self._event_count >= self._max_events:
            if not self._limit_reached:
                self._limit_reached = True
                print(f"MAX_EVENTS reached ({self._max_events})", file=self._stream)
                self._disable_monitoring()
            return True
        return False

    def _disable_monitoring(self) -> None:
        if not self._installed or self._tool_id is None:
            return
        sys.monitoring.set_events(self._tool_id, sys.monitoring.events.NO_EVENTS)

    def _on_py_start(self, code, offset):
        if self._limit_reached or self._check_limit():
            return None

        filename = code.co_filename
        if not self._is_included(filename):
            return None

        if self._no_comprehensions and code.co_name in self._comprehension_names:
            return None

        self._current_depth += 1

        if self._count_calls:
            key = (code.co_name, filename, code.co_firstlineno)
            self._counts[key] = self._counts.get(key, 0) + 1

        if self._trace_calls and (self._max_depth is None or self._current_depth <= self._max_depth):
            print(f"CALL {code.co_name} {filename}:{code.co_firstlineno}", file=self._stream)
            self._event_count += 1
        return None

    def _on_py_return(self, code, offset, retval):
        return self._handle_return(code)

    def _on_py_unwind(self, code, offset, exc):
        return self._handle_return(code)

    def _handle_return(self, code):
        if self._limit_reached or self._check_limit():
            return None

        filename = code.co_filename
        if not self._is_included(filename):
            return None

        if self._no_comprehensions and code.co_name in self._comprehension_names:
            return None

        if self._trace_calls and (self._max_depth is None or self._current_depth <= self._max_depth):
            print(f"RETURN {code.co_name}", file=self._stream)
            self._event_count += 1
        self._current_depth -= 1
        return None

    def install(self) -> None:
        if self._installed:
            return
        tool_id = _reserve_monitoring_tool_id(self._tool_id_candidates, "bottrace-call")
        self._tool_id = tool_id
        sys.monitoring.register_callback(tool_id, sys.monitoring.events.PY_START, self._on_py_start)
        sys.monitoring.register_callback(tool_id, sys.monitoring.events.PY_RETURN, self._on_py_return)
        sys.monitoring.register_callback(tool_id, sys.monitoring.events.PY_UNWIND, self._on_py_unwind)
        events = (
            sys.monitoring.events.PY_START
            | sys.monitoring.events.PY_RETURN
            | sys.monitoring.events.PY_UNWIND
        )
        sys.monitoring.set_events(tool_id, events)
        self._installed = True

    def stop(self) -> None:
        if not self._installed or self._tool_id is None:
            return
        sys.monitoring.set_events(self._tool_id, sys.monitoring.events.NO_EVENTS)
        sys.monitoring.register_callback(self._tool_id, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(self._tool_id, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.register_callback(self._tool_id, sys.monitoring.events.PY_UNWIND, None)
        sys.monitoring.free_tool_id(self._tool_id)
        self._installed = False

    def print_summary(self, stream: TextIO | None = None) -> None:
        if not self._counts:
            return
        out = stream or self._stream
        print(f"\nCall Counts (Top {self._call_counts_limit}):", file=out)
        sorted_counts = sorted(self._counts.items(), key=lambda x: x[1], reverse=True)
        for (func, fname, line), count in sorted_counts[: self._call_counts_limit]:
            print(f"{count:4d} calls to {func} ({fname}:{line})", file=out)


def install_call_tracer(
    include_prefixes: Iterable[str],
    exclude_prefixes: Iterable[str] | None = None,
    stream: TextIO | None = None,
    max_events: int | None = None,
    max_depth: int | None = None,
    count_calls: bool = False,
    call_counts_limit: int = 10,
    trace_calls: bool = True,
    no_comprehensions: bool = False,
) -> CallTracer:
    """Install call-only tracing and return the tracer instance."""
    tracer = CallTracer(
        include_prefixes,
        exclude_prefixes=exclude_prefixes,
        stream=stream,
        max_events=max_events,
        max_depth=max_depth,
        count_calls=count_calls,
        call_counts_limit=call_counts_limit,
        trace_calls=trace_calls,
        no_comprehensions=no_comprehensions,
    )
    sys.settrace(tracer.trace)
    return tracer


def install_monitoring_tracer(
    include_prefixes: Iterable[str],
    exclude_prefixes: Iterable[str] | None = None,
    stream: TextIO | None = None,
    max_events: int | None = None,
    max_depth: int | None = None,
    count_calls: bool = False,
    call_counts_limit: int = 10,
    trace_calls: bool = True,
    no_comprehensions: bool = False,
) -> MonitoringCallTracer:
    """Install sys.monitoring call tracing and return the tracer instance."""
    tracer = MonitoringCallTracer(
        include_prefixes,
        exclude_prefixes=exclude_prefixes,
        stream=stream,
        max_events=max_events,
        max_depth=max_depth,
        count_calls=count_calls,
        call_counts_limit=call_counts_limit,
        trace_calls=trace_calls,
        no_comprehensions=no_comprehensions,
    )
    tracer.install()
    return tracer


def stop_tracer() -> None:
    """Disable tracing."""
    sys.settrace(None)


class BreakpointTracer:
    """Tracer that captures snapshots at specific file:line breakpoints."""

    def __init__(
        self,
        breakpoints: list,  # list[Breakpoint]
        watches: list[str],
        snapshot_writer,  # SnapshotWriter
        max_snapshots: int | None = None,
        include_locals: bool = True,
        max_locals_frames: int = 3,
        include_prefixes: Iterable[str] | None = None,
        exclude_prefixes: Iterable[str] | None = None,
        stream: TextIO | None = None,
    ) -> None:
        self._breakpoints = breakpoints
        self._watches = watches
        self._writer = snapshot_writer
        self._max_snapshots = max_snapshots
        self._include_locals = include_locals
        self._max_locals_frames = max_locals_frames
        self._stream = stream or sys.stderr
        self._snapshot_count = 0
        self._limit_reached = False

        # Build lookup table: (abs_filepath, lineno) -> Breakpoint
        self._bp_lookup: dict[tuple[str, int], object] = {
            (bp.filepath, bp.lineno): bp for bp in breakpoints
        }

        # Track hit counts per breakpoint (keyed by original spec like "file.py:42")
        self._hit_counts: dict[str, int] = {}

        # Path filtering (reuse existing pattern)
        self._include_prefixes = [os.path.abspath(p) for p in (include_prefixes or [])]
        self._exclude_prefixes = [os.path.abspath(p) for p in (exclude_prefixes or [])]

    def _is_included(self, filename: str) -> bool:
        """Check if file should be traced (same logic as CallTracer)."""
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
        """Trace function for sys.settrace - handles 'line' events for breakpoints."""
        if self._limit_reached:
            return None

        # Only process 'line' events for breakpoint checking
        if event != 'line':
            return self.trace

        filename = frame.f_code.co_filename

        # Fast path: skip if file not in our prefixes
        if not self._is_included(filename):
            return self.trace

        # Check if current line matches a breakpoint
        abs_path = os.path.abspath(filename)
        lineno = frame.f_lineno

        bp = self._bp_lookup.get((abs_path, lineno))
        if bp is None:
            return self.trace

        # Breakpoint hit! Capture snapshot
        self._capture_snapshot(frame, bp)

        return self.trace

    def _capture_snapshot(self, frame, bp) -> None:
        """Capture a snapshot at breakpoint hit."""
        import time
        from bottrace.breakpoints import (
            capture_stack, evaluate_watch, evaluate_condition, Snapshot
        )

        # Track hit count (always, even if condition is false)
        self._hit_counts[bp.original] = self._hit_counts.get(bp.original, 0) + 1

        # Evaluate condition if present
        if bp.condition:
            result, error = evaluate_condition(bp.condition, frame)
            if error:
                # Log warning but don't capture snapshot
                print(
                    f"bottrace: condition error at {bp.original}: {error}",
                    file=self._stream,
                )
                return
            if not result:
                # Condition is false, skip snapshot
                return

        stack = capture_stack(
            frame,
            include_locals=self._include_locals,
            max_locals_frames=self._max_locals_frames
        )

        watches = [evaluate_watch(expr, frame) for expr in self._watches]

        snapshot = Snapshot(
            breakpoint=bp.original,
            timestamp=time.time(),
            stack=stack,
            watches=watches,
        )

        self._writer.add(snapshot)
        self._snapshot_count += 1

        # Check limit
        if self._max_snapshots and self._snapshot_count >= self._max_snapshots:
            self._limit_reached = True
            print(f"MAX_SNAPSHOTS reached ({self._max_snapshots})", file=self._stream)

    @property
    def limit_reached(self) -> bool:
        """Whether snapshot limit has been reached."""
        return self._limit_reached

    def print_hit_summary(self, stream: TextIO | None = None) -> None:
        """Print breakpoint hit count summary.

        Args:
            stream: Optional stream to print to (defaults to stderr).
        """
        if not self._hit_counts:
            return

        out = stream or sys.stderr
        print("\nBreakpoint hits:", file=out)
        # Sort by hit count descending
        sorted_hits = sorted(self._hit_counts.items(), key=lambda x: x[1], reverse=True)
        for bp_spec, count in sorted_hits:
            print(f"  {bp_spec} - {count} hits", file=out)


class MonitoringBreakpointTracer:
    """Breakpoint tracer using sys.monitoring LINE events (Python 3.12+)."""

    _tool_id_candidates = (4, 3, 2, 5)

    def __init__(
        self,
        breakpoints: list,
        watches: list[str],
        snapshot_writer,
        max_snapshots: int | None = None,
        include_locals: bool = True,
        max_locals_frames: int = 3,
        include_prefixes: Iterable[str] | None = None,
        exclude_prefixes: Iterable[str] | None = None,
        stream: TextIO | None = None,
    ) -> None:
        self._breakpoints = breakpoints
        self._watches = watches
        self._writer = snapshot_writer
        self._max_snapshots = max_snapshots
        self._include_locals = include_locals
        self._max_locals_frames = max_locals_frames
        self._stream = stream or sys.stderr
        self._snapshot_count = 0
        self._limit_reached = False
        self._bp_lookup: dict[tuple[str, int], object] = {
            (bp.filepath, bp.lineno): bp for bp in breakpoints
        }
        self._hit_counts: dict[str, int] = {}
        self._include_prefixes = [os.path.abspath(p) for p in (include_prefixes or [])]
        self._exclude_prefixes = [os.path.abspath(p) for p in (exclude_prefixes or [])]
        self._configured_codes: set[object] = set()
        self._tool_id: int | None = None
        self._installed = False

    def _is_included(self, filename: str) -> bool:
        if not filename or filename.startswith("<"):
            return False
        abs_path = os.path.abspath(filename)
        for prefix in self._exclude_prefixes:
            if abs_path == prefix or abs_path.startswith(prefix + os.sep):
                return False
        for prefix in self._include_prefixes:
            if abs_path == prefix or abs_path.startswith(prefix + os.sep):
                return True
        return False

    def _on_line(self, code, lineno):
        if self._limit_reached:
            return None

        filename = code.co_filename
        if not self._is_included(filename):
            return None

        abs_path = os.path.abspath(filename)
        bp = self._bp_lookup.get((abs_path, lineno))
        if bp is None:
            return None

        frame = sys._getframe(1)
        self._capture_snapshot(frame, bp)
        return None

    def _on_py_start(self, code, offset):
        if code in self._configured_codes:
            return None
        filename = code.co_filename
        if not self._is_included(filename):
            self._configured_codes.add(code)
            return None
        sys.monitoring.set_local_events(self._tool_id, code, sys.monitoring.events.LINE)
        self._configured_codes.add(code)
        return None

    def _capture_snapshot(self, frame, bp) -> None:
        import time
        from bottrace.breakpoints import (
            capture_stack, evaluate_watch, evaluate_condition, Snapshot
        )

        # Track hit count (always, even if condition is false)
        self._hit_counts[bp.original] = self._hit_counts.get(bp.original, 0) + 1

        # Evaluate condition if present
        if bp.condition:
            result, error = evaluate_condition(bp.condition, frame)
            if error:
                # Log warning but don't capture snapshot
                print(
                    f"bottrace: condition error at {bp.original}: {error}",
                    file=self._stream,
                )
                return
            if not result:
                # Condition is false, skip snapshot
                return

        stack = capture_stack(
            frame,
            include_locals=self._include_locals,
            max_locals_frames=self._max_locals_frames
        )

        watches = [evaluate_watch(expr, frame) for expr in self._watches]

        snapshot = Snapshot(
            breakpoint=bp.original,
            timestamp=time.time(),
            stack=stack,
            watches=watches,
        )

        self._writer.add(snapshot)
        self._snapshot_count += 1

        if self._max_snapshots and self._snapshot_count >= self._max_snapshots:
            self._limit_reached = True
            print(f"MAX_SNAPSHOTS reached ({self._max_snapshots})", file=self._stream)
            self._disable_monitoring()

    def _disable_monitoring(self) -> None:
        if not self._installed or self._tool_id is None:
            return
        sys.monitoring.set_events(self._tool_id, sys.monitoring.events.NO_EVENTS)

    @property
    def limit_reached(self) -> bool:
        return self._limit_reached

    def install(self) -> None:
        if self._installed:
            return
        tool_id = _reserve_monitoring_tool_id(self._tool_id_candidates, "bottrace-breakpoints")
        self._tool_id = tool_id
        sys.monitoring.register_callback(tool_id, sys.monitoring.events.PY_START, self._on_py_start)
        sys.monitoring.register_callback(tool_id, sys.monitoring.events.LINE, self._on_line)
        sys.monitoring.set_events(tool_id, sys.monitoring.events.PY_START)
        self._installed = True

    def stop(self) -> None:
        if not self._installed or self._tool_id is None:
            return
        sys.monitoring.set_events(self._tool_id, sys.monitoring.events.NO_EVENTS)
        sys.monitoring.register_callback(self._tool_id, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(self._tool_id, sys.monitoring.events.LINE, None)
        sys.monitoring.free_tool_id(self._tool_id)
        self._installed = False

    def print_hit_summary(self, stream: TextIO | None = None) -> None:
        if not self._hit_counts:
            return
        out = stream or sys.stderr
        print("\nBreakpoint hits:", file=out)
        sorted_hits = sorted(self._hit_counts.items(), key=lambda x: x[1], reverse=True)
        for bp_spec, count in sorted_hits:
            print(f"  {bp_spec} - {count} hits", file=out)


def install_breakpoint_tracer(
    breakpoints: list,
    watches: list[str],
    snapshot_writer,
    max_snapshots: int | None = None,
    include_locals: bool = True,
    max_locals_frames: int = 3,
    include_prefixes: Iterable[str] | None = None,
    exclude_prefixes: Iterable[str] | None = None,
    stream: TextIO | None = None,
) -> BreakpointTracer:
    """Install breakpoint tracing and return the tracer instance."""
    tracer = BreakpointTracer(
        breakpoints=breakpoints,
        watches=watches,
        snapshot_writer=snapshot_writer,
        max_snapshots=max_snapshots,
        include_locals=include_locals,
        max_locals_frames=max_locals_frames,
        include_prefixes=include_prefixes,
        exclude_prefixes=exclude_prefixes,
        stream=stream,
    )
    sys.settrace(tracer.trace)
    return tracer


def install_monitoring_breakpoint_tracer(
    breakpoints: list,
    watches: list[str],
    snapshot_writer,
    max_snapshots: int | None = None,
    include_locals: bool = True,
    max_locals_frames: int = 3,
    include_prefixes: Iterable[str] | None = None,
    exclude_prefixes: Iterable[str] | None = None,
    stream: TextIO | None = None,
) -> MonitoringBreakpointTracer:
    """Install sys.monitoring breakpoint tracing and return the tracer instance."""
    tracer = MonitoringBreakpointTracer(
        breakpoints=breakpoints,
        watches=watches,
        snapshot_writer=snapshot_writer,
        max_snapshots=max_snapshots,
        include_locals=include_locals,
        max_locals_frames=max_locals_frames,
        include_prefixes=include_prefixes,
        exclude_prefixes=exclude_prefixes,
        stream=stream,
    )
    tracer.install()
    return tracer


def combined_trace(call_tracer: CallTracer | None, bp_tracer: BreakpointTracer | None):
    """Return a trace function that delegates to both tracers."""
    def trace(frame, event, arg):
        # Check if either tracer has hit its limit
        if call_tracer and call_tracer._limit_reached:
            if bp_tracer and bp_tracer._limit_reached:
                return None
        if bp_tracer and bp_tracer._limit_reached:
            if call_tracer and call_tracer._limit_reached:
                return None

        # Delegate to both tracers
        if call_tracer:
            call_tracer.trace(frame, event, arg)
        if bp_tracer:
            bp_tracer.trace(frame, event, arg)

        # Continue tracing unless both are done
        both_done = (
            (call_tracer is None or call_tracer._limit_reached) and
            (bp_tracer is None or bp_tracer._limit_reached)
        )
        return None if both_done else trace

    return trace
