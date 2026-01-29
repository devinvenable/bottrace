"""CLI interface for bottrace."""

import argparse
import sys

from bottrace import __version__
from bottrace.runner import run_script


def _extract_run_flags(
    argv: list[str],
) -> tuple[bool, bool, str | None, bool, int | None, int | None, list[str]]:
    """Extract bottrace run flags while preserving script args."""
    trace_calls = False
    count_calls = False
    on_exception = None
    capture_locals = False
    timeout = None
    max_events = None
    remaining: list[str] = []

    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--calls":
            trace_calls = True
            i += 1
        elif token == "--call-counts":
            count_calls = True
            i += 1
        elif token == "--on-exception":
            if i + 1 < len(argv):
                on_exception = argv[i + 1]
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--locals":
            capture_locals = True
            i += 1
        elif token == "--timeout":
            if i + 1 < len(argv):
                try:
                    timeout = int(argv[i + 1])
                    i += 2
                except ValueError:
                    remaining.append(token)
                    i += 1
            else:
                remaining.append(token)
                i += 1
        elif token == "--max-events":
            if i + 1 < len(argv):
                try:
                    max_events = int(argv[i + 1])
                    i += 2
                except ValueError:
                    remaining.append(token)
                    i += 1
            else:
                remaining.append(token)
                i += 1
        else:
            remaining.append(token)
            i += 1

    return trace_calls, count_calls, on_exception, capture_locals, timeout, max_events, remaining


def main() -> int:
    """Main entry point for bottrace CLI."""
    parser = argparse.ArgumentParser(
        prog="bottrace",
        description="A headless CLI debugging controller for Python",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # run subcommand
    run_parser = subparsers.add_parser(
        "run",
        help="Run a Python script",
        description="Execute a Python script with optional arguments",
    )
    run_parser.add_argument(
        "script",
        help="Path to the Python script to run",
    )
    run_parser.add_argument(
        "--calls",
        action="store_true",
        help="Enable call/return tracing",
    )
    run_parser.add_argument(
        "--call-counts",
        action="store_true",
        help="Enable call frequency reporting",
    )
    run_parser.add_argument(
        "--on-exception",
        choices=["snapshot"],
        help="Action to take on uncaught exception",
    )
    run_parser.add_argument(
        "--locals",
        action="store_true",
        help="Capture locals in exception snapshots",
    )
    run_parser.add_argument(
        "--timeout",
        type=int,
        metavar="N",
        help="Kill execution after N seconds",
    )
    run_parser.add_argument(
        "--max-events",
        type=int,
        metavar="N",
        help="Stop tracing after N events",
    )
    run_parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="Arguments to pass to the script",
    )

    raw_argv = sys.argv[1:]
    trace_calls = False
    count_calls = False
    on_exception = None
    capture_locals = False
    timeout = None
    max_events = None

    if raw_argv[:1] == ["run"]:
        (
            trace_calls,
            count_calls,
            on_exception,
            capture_locals,
            timeout,
            max_events,
            run_args,
        ) = _extract_run_flags(raw_argv[1:])
        raw_argv = ["run"] + run_args

    args = parser.parse_args(raw_argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "run":
        return run_script(
            args.script,
            args.args,
            trace_calls=trace_calls,
            count_calls=count_calls,
            on_exception=on_exception,
            capture_locals=capture_locals,
            timeout=timeout,
            max_events=max_events,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
