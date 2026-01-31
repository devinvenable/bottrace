"""Script runner for bottrace."""

import os
import runpy
import signal
import sys
import threading
import traceback
from pathlib import Path

from bottrace.tracer import (
    install_call_tracer,
    install_monitoring_breakpoint_tracer,
    install_monitoring_tracer,
    stop_tracer,
    BreakpointTracer,
    combined_trace,
)

# Exit code for timeout (matches Unix timeout command)
EXIT_TIMEOUT = 124
# Exit code for SIGINT (128 + signal number, 128 + 2 = 130)
EXIT_SIGINT = 130


class WatchdogTimeout:
    """
    Watchdog thread that enforces timeout by calling os._exit().

    Unlike signal.SIGALRM, this works even when:
    - Pygame/SDL installs its own signal handlers
    - OpenGL drivers block signals
    - C extensions mask SIGALRM
    """

    def __init__(self, timeout_seconds: int, main_thread_id: int):
        self.timeout_seconds = timeout_seconds
        self.main_thread_id = main_thread_id
        self.cancelled = threading.Event()
        self._thread = None
        self._stack_dump = None
        self._tracer = None
        self._count_calls = False
        self._bp_tracer = None

    def set_tracer(self, tracer, count_calls: bool = False):
        """Set the tracer to allow printing summary on timeout."""
        self._tracer = tracer
        self._count_calls = count_calls

    def set_bp_tracer(self, bp_tracer):
        """Set the breakpoint tracer to allow printing hit summary on timeout."""
        self._bp_tracer = bp_tracer

    def start(self):
        """Start the watchdog thread."""
        self._thread = threading.Thread(target=self._watchdog, daemon=True)
        self._thread.start()

    def cancel(self):
        """Cancel the watchdog."""
        self.cancelled.set()

    def _capture_stack(self):
        """Capture the main thread's stack trace."""
        frames = sys._current_frames()
        main_frame = frames.get(self.main_thread_id)
        if main_frame:
            self._stack_dump = traceback.extract_stack(main_frame)
        return self._stack_dump

    def _watchdog(self):
        """Watchdog thread: sleep, then terminate if not cancelled."""
        # Wait for timeout or cancellation
        if self.cancelled.wait(timeout=self.timeout_seconds):
            # Cancelled - normal exit
            return

        # Timeout reached - capture stack and terminate
        stack = self._capture_stack()

        # Flush stdout to capture any pending trace output
        sys.stdout.flush()

        # Print timeout message to stderr
        print(f"TIMEOUT after {self.timeout_seconds}s - dumping stacks:", file=sys.stderr)
        print("Thread MainThread:", file=sys.stderr)
        if stack:
            for frame_info in reversed(stack):
                print(f"  {frame_info.name}() {frame_info.filename}:{frame_info.lineno}", file=sys.stderr)
        else:
            print("  (could not capture stack)", file=sys.stderr)

        # Flush stderr to ensure output is visible
        sys.stderr.flush()

        # Print call counts summary if tracer is available (to stderr so it's
        # captured before os._exit() - stdout pipes may not flush properly)
        if self._tracer and self._count_calls:
            self._tracer.print_summary(stream=sys.stderr)
            sys.stderr.flush()

        # Print breakpoint hit summary if bp_tracer is available
        if self._bp_tracer:
            self._bp_tracer.print_hit_summary(stream=sys.stderr)
            sys.stderr.flush()

        # Hard exit - bypasses cleanup but guaranteed to terminate
        os._exit(EXIT_TIMEOUT)


def run_script(
    script_path: str,
    script_args: list[str] | None = None,
    trace_calls: bool = False,
    count_calls: bool = False,
    call_counts_limit: int = 10,
    on_exception: str | None = None,
    capture_locals: bool = False,
    timeout: int | None = None,
    max_events: int | None = None,
    max_depth: int | None = None,
    include_prefixes: list[str] | None = None,
    exclude_prefixes: list[str] | None = None,
    no_comprehensions: bool = False,
    breakpoints: list[str] | list[tuple[str, str | None]] | None = None,
    break_funcs: list[str] | None = None,
    watches: list[str] | None = None,
    max_snapshots: int | None = None,
    json_out: str | None = None,
    verbose: bool = False,
    backend: str | None = "auto",
    print_result: bool = False,
) -> int:
    """
    Run a Python script with the given arguments.

    Args:
        script_path: Path to the Python script to execute.
        script_args: Optional list of arguments to pass to the script.
        trace_calls: Whether to emit call/return trace events.
        count_calls: Whether to aggregate and report call frequencies.
        call_counts_limit: Max number of top calls to report.
        on_exception: Action to take on uncaught exception (e.g., 'snapshot').
        capture_locals: Whether to capture locals in exception snapshots.
        timeout: Kill execution after N seconds.
        max_events: Stop tracing after N events (0 or -1 for unlimited).
        max_depth: Limit trace depth to N levels.
        include_prefixes: Additional prefixes to include in tracing.
        exclude_prefixes: Prefixes to exclude from tracing.
        no_comprehensions: Skip tracing list/dict/set comprehensions and generator expressions.
        breakpoints: List of file:line specs or (spec, condition) tuples.
        break_funcs: List of function name patterns to break on.
        watches: List of watch expressions to evaluate at breakpoints.
        max_snapshots: Maximum number of snapshots to capture.
        json_out: Path to write JSON output for breakpoint snapshots.
        verbose: Print snapshot summaries to stderr.
        print_result: Print JSON result summary to stdout (for agent discovery).

    Returns:
        Exit code from the script (0 on success, 1 on error, 124 on timeout).
    """
    script_args = script_args or []
    if max_events is not None and max_events <= 0:
        max_events = None

    path = Path(script_path)
    if not path.exists():
        print(f"bottrace: error: script not found: {script_path}", file=sys.stderr)
        return 1

    if not path.is_file():
        print(f"bottrace: error: not a file: {script_path}", file=sys.stderr)
        return 1

    backend = (backend or "auto").lower()
    if backend not in {"auto", "monitoring", "settrace"}:
        print(f"bottrace: error: invalid backend '{backend}'", file=sys.stderr)
        return 1

    use_monitoring = False
    if backend == "auto":
        use_monitoring = hasattr(sys, "monitoring") and sys.version_info >= (3, 12)
    elif backend == "monitoring":
        if not hasattr(sys, "monitoring") or sys.version_info < (3, 12):
            print("bottrace: error: sys.monitoring requires Python 3.12+", file=sys.stderr)
            return 1
        use_monitoring = True

    # Set up sys.argv for the target script
    # sys.argv[0] should be the script path, followed by its arguments
    original_argv = sys.argv.copy()
    sys.argv = [str(path.resolve())] + script_args
    previous_trace = sys.gettrace()

    # Set up watchdog timeout if requested
    # Uses a daemon thread + os._exit() instead of signal.SIGALRM because
    # signals get blocked/overridden by pygame/SDL/OpenGL/C extensions
    watchdog = None
    if timeout is not None:
        watchdog = WatchdogTimeout(timeout, threading.get_ident())
        watchdog.start()

    tracer = None
    bp_tracer = None
    snapshot_writer = None
    try:
        # Default: include script's directory
        default_include = [str(path.parent.resolve())]
        all_includes = default_include + (include_prefixes or [])

        # Set up call tracer if requested
        if trace_calls or count_calls:
            if use_monitoring:
                tracer = install_monitoring_tracer(
                    all_includes,
                    exclude_prefixes=exclude_prefixes,
                    max_events=max_events,
                    max_depth=max_depth,
                    count_calls=count_calls,
                    call_counts_limit=call_counts_limit,
                    trace_calls=trace_calls,
                    no_comprehensions=no_comprehensions,
                )
            else:
                tracer = install_call_tracer(
                    all_includes,
                    exclude_prefixes=exclude_prefixes,
                    max_events=max_events,
                    max_depth=max_depth,
                    count_calls=count_calls,
                    call_counts_limit=call_counts_limit,
                    trace_calls=trace_calls,
                    no_comprehensions=no_comprehensions,
                )
            # Give watchdog access to tracer for printing summary on timeout
            if watchdog is not None:
                watchdog.set_tracer(tracer, count_calls=count_calls)

        # Set up breakpoint tracer if requested
        if breakpoints or break_funcs:
            from bottrace.breakpoints import parse_breakpoint, resolve_function_breakpoint, SnapshotWriter

            # Parse breakpoints - handle both old format (str) and new format (tuple)
            parsed_bps = []
            for bp_item in (breakpoints or []):
                if isinstance(bp_item, tuple):
                    bp_spec, condition = bp_item
                else:
                    bp_spec, condition = bp_item, None
                try:
                    parsed_bps.append(parse_breakpoint(bp_spec, condition=condition))
                except ValueError as e:
                    print(f"bottrace: error: {e}", file=sys.stderr)
                    return 1

            # Resolve function breakpoints to file:line
            for func_pattern in (break_funcs or []):
                try:
                    func_bps = resolve_function_breakpoint(func_pattern, all_includes)
                    parsed_bps.extend(func_bps)
                except ValueError as e:
                    print(f"bottrace: error: {e}", file=sys.stderr)
                    return 1

            # Set up snapshot writer
            snapshot_writer = SnapshotWriter(
                output_path=json_out,
                stream=None if json_out else sys.stdout,
                verbose=verbose,
            )

            if use_monitoring:
                bp_tracer = install_monitoring_breakpoint_tracer(
                    breakpoints=parsed_bps,
                    watches=watches or [],
                    snapshot_writer=snapshot_writer,
                    max_snapshots=max_snapshots,
                    include_locals=True,
                    include_prefixes=all_includes,
                    exclude_prefixes=exclude_prefixes,
                )
            else:
                bp_tracer = BreakpointTracer(
                    breakpoints=parsed_bps,
                    watches=watches or [],
                    snapshot_writer=snapshot_writer,
                    max_snapshots=max_snapshots,
                    include_locals=True,
                    include_prefixes=all_includes,
                    exclude_prefixes=exclude_prefixes,
                )

            # Give watchdog access to bp_tracer for printing hit summary on timeout
            if watchdog is not None:
                watchdog.set_bp_tracer(bp_tracer)

            if not use_monitoring:
                # If we have both tracers, use combined trace function
                if tracer:
                    sys.settrace(combined_trace(tracer, bp_tracer))
                else:
                    sys.settrace(bp_tracer.trace)

        # Run the script using runpy, which handles __name__ == "__main__" correctly
        runpy.run_path(str(path), run_name="__main__")
        return 0
    except SystemExit as e:
        # Script called sys.exit() - propagate the exit code
        if e.code is None:
            return 0
        if isinstance(e.code, int):
            return e.code
        # Non-integer exit code (e.g., string message)
        print(e.code, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        # Script was interrupted by Ctrl+C
        print("\nInterrupted", file=sys.stderr)
        return EXIT_SIGINT
    except Exception as e:
        # Uncaught exception in the script
        if on_exception == "snapshot":
            from bottrace.inspector import print_exception_snapshot

            print_exception_snapshot(e, capture_locals=capture_locals)
        else:
            print(f"bottrace: error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    finally:
        if watchdog is not None:
            watchdog.cancel()
        if use_monitoring:
            if tracer and hasattr(tracer, "stop"):
                tracer.stop()
            if bp_tracer and hasattr(bp_tracer, "stop"):
                bp_tracer.stop()
        elif tracer or bp_tracer:
            stop_tracer()
            sys.settrace(previous_trace)
        if tracer and count_calls:
            tracer.print_summary()
        if bp_tracer:
            bp_tracer.print_hit_summary()
        if snapshot_writer:
            snapshot_writer.finalize()
            # Print result summary for agent discovery
            if print_result and json_out:
                import json
                result = {
                    "result_file": json_out,
                    "snapshots": snapshot_writer.count,
                }
                print(json.dumps(result), flush=True)
        if sys.gettrace() is not previous_trace:
            sys.settrace(previous_trace)
        sys.argv = original_argv
