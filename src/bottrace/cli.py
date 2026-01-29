"""CLI interface for bottrace."""

import argparse
import sys

from bottrace import __version__
from bottrace.runner import run_script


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
        "args",
        nargs=argparse.REMAINDER,
        help="Arguments to pass to the script",
    )
    run_parser.add_argument(
        "--calls",
        action="store_true",
        help="Enable call/return tracing",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "run":
        return run_script(args.script, args.args, trace_calls=args.calls)

    return 0


if __name__ == "__main__":
    sys.exit(main())
