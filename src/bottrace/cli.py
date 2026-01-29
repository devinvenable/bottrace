"""CLI interface for bottrace."""

import argparse
import sys

from bottrace import __version__
from bottrace.runner import run_script


def _extract_run_flags(argv: list[str]) -> tuple[bool, list[str]]:
    """Extract bottrace run flags while preserving script args."""
    trace_calls = False
    remaining: list[str] = []
    for token in argv:
        if token == "--calls":
            trace_calls = True
        else:
            remaining.append(token)
    return trace_calls, remaining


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
        "args",
        nargs=argparse.REMAINDER,
        help="Arguments to pass to the script",
    )

    raw_argv = sys.argv[1:]
    trace_calls = False
    if raw_argv[:1] == ["run"]:
        trace_calls, run_args = _extract_run_flags(raw_argv[1:])
        raw_argv = ["run"] + run_args

    args = parser.parse_args(raw_argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "run":
        return run_script(args.script, args.args, trace_calls=trace_calls)

    return 0


if __name__ == "__main__":
    sys.exit(main())
