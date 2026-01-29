"""Script runner for bottrace."""

import runpy
import signal
import sys
from pathlib import Path

from bottrace.tracer import install_call_tracer, stop_tracer

# Exit code for timeout (matches Unix timeout command)
EXIT_TIMEOUT = 124


class TimeoutError(Exception):
    """Raised when script execution times out."""

    pass


def run_script(
    script_path: str,
    script_args: list[str] | None = None,
    trace_calls: bool = False,
    count_calls: bool = False,
    on_exception: str | None = None,
    capture_locals: bool = False,
    timeout: int | None = None,
    max_events: int | None = None,
    max_depth: int | None = None,
    include_prefixes: list[str] | None = None,
    exclude_prefixes: list[str] | None = None,
    no_comprehensions: bool = False,
) -> int:
    """
    Run a Python script with the given arguments.

    Args:
        script_path: Path to the Python script to execute.
        script_args: Optional list of arguments to pass to the script.
        trace_calls: Whether to emit call/return trace events.
        count_calls: Whether to aggregate and report call frequencies.
        on_exception: Action to take on uncaught exception (e.g., 'snapshot').
        capture_locals: Whether to capture locals in exception snapshots.
        timeout: Kill execution after N seconds.
        max_events: Stop tracing after N events.
        max_depth: Limit trace depth to N levels.
        include_prefixes: Additional prefixes to include in tracing.
        exclude_prefixes: Prefixes to exclude from tracing.
        no_comprehensions: Skip tracing list/dict/set comprehensions and generator expressions.

    Returns:
        Exit code from the script (0 on success, 1 on error, 124 on timeout).
    """
    script_args = script_args or []

    path = Path(script_path)
    if not path.exists():
        print(f"bottrace: error: script not found: {script_path}", file=sys.stderr)
        return 1

    if not path.is_file():
        print(f"bottrace: error: not a file: {script_path}", file=sys.stderr)
        return 1

    # Set up sys.argv for the target script
    # sys.argv[0] should be the script path, followed by its arguments
    original_argv = sys.argv.copy()
    sys.argv = [str(path.resolve())] + script_args
    previous_trace = sys.gettrace()

    # Set up timeout handler if requested
    timed_out = False
    timeout_stack = []

    def timeout_handler(signum, frame):
        nonlocal timed_out, timeout_stack
        timed_out = True
        # Capture stack frames before raising
        import traceback as tb

        timeout_stack = tb.extract_stack(frame)
        raise TimeoutError()

    if timeout is not None:
        signal.signal(signal.SIGALRM, timeout_handler)
        signal.alarm(timeout)

    tracer = None
    try:
        if trace_calls or count_calls:
            # Default: include script's directory
            default_include = [str(path.parent.resolve())]
            # Combine default with user-provided includes
            all_includes = default_include + (include_prefixes or [])
            tracer = install_call_tracer(
                all_includes,
                exclude_prefixes=exclude_prefixes,
                max_events=max_events,
                max_depth=max_depth,
                count_calls=count_calls,
                trace_calls=trace_calls,
                no_comprehensions=no_comprehensions,
            )
        # Run the script using runpy, which handles __name__ == "__main__" correctly
        runpy.run_path(str(path), run_name="__main__")
        return 0
    except TimeoutError:
        print(f"TIMEOUT after {timeout}s - dumping stacks:")
        print("Thread MainThread:")
        for frame_info in reversed(timeout_stack):
            print(f"  {frame_info.name}() {frame_info.filename}:{frame_info.lineno}")
        return EXIT_TIMEOUT
    except SystemExit as e:
        # Script called sys.exit() - propagate the exit code
        if e.code is None:
            return 0
        if isinstance(e.code, int):
            return e.code
        # Non-integer exit code (e.g., string message)
        print(e.code, file=sys.stderr)
        return 1
    except Exception as e:
        # Uncaught exception in the script
        if on_exception == "snapshot":
            from bottrace.inspector import print_exception_snapshot

            print_exception_snapshot(e, capture_locals=capture_locals)
        else:
            print(f"bottrace: error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    finally:
        if timeout is not None:
            signal.alarm(0)  # Cancel any pending alarm
        if tracer:
            stop_tracer()
            sys.settrace(previous_trace)
            if count_calls:
                tracer.print_summary()
        sys.argv = original_argv
