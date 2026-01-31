"""CLI interface for bottrace."""

import argparse
import sys

from bottrace import __version__
from bottrace.runner import run_script

# Default timeout in seconds (safety limit to prevent runaway execution)
DEFAULT_TIMEOUT = 60

DESCRIPTION = """\
Runtime tracing and debugging for AI agents.

Gives agents visibility into Python execution without interactive debuggers.
Designed for headless operation with structured output."""

EXAMPLES = """\
Common workflows:

  Find hotspots (what functions are called most):
    bottrace run app.py --call-counts

  Trace execution flow:
    bottrace run app.py --calls --max-depth 3

  Debug crashes (capture state on uncaught exception):
    bottrace run app.py --on-exception snapshot --locals

  Capture state at specific line:
    bottrace run app.py --breakpoint file.py:42 --watch 'x' --json-out snap.json

  Break on function by name (no line number needed):
    bottrace run app.py --break-func "process_data"
    bottrace run app.py --break-func "MyClass.handle_request"

  Conditional breakpoint (only break when condition is true):
    bottrace run app.py --breakpoint loop.py:10 --condition "i == 50"

Full flag reference: bottrace run --help"""


class RunFlags:
    """Container for extracted run flags."""

    def __init__(self):
        self.trace_calls = False
        self.count_calls = False
        self.call_counts_limit = 10
        self.on_exception = None
        self.capture_locals = False
        self.timeout = None
        self.max_events = None
        self.max_depth = None
        self.include_prefixes = []
        self.exclude_prefixes = []
        self.no_comprehensions = True  # Skip comprehensions by default to reduce noise
        self.backend = "auto"
        # Breakpoint snapshot flags
        self.breakpoints = []  # List of (spec, condition) tuples
        self.break_funcs = []
        self.watches = []
        self.max_snapshots = None
        self.json_out = None
        self.verbose = False
        self.print_result = False


def _extract_run_flags(argv: list[str]) -> tuple[RunFlags, list[str]]:
    """Extract bottrace run flags while preserving script args.

    Supports `--` separator: everything after `--` goes to script.
    Example: bottrace run --calls -- script.py --verbose
    """
    flags = RunFlags()
    remaining: list[str] = []

    # Check for -- separator
    if "--" in argv:
        sep_idx = argv.index("--")
        bottrace_args = argv[:sep_idx]
        script_args = argv[sep_idx + 1:]  # Everything after --
    else:
        bottrace_args = argv
        script_args = None  # Will be determined by remaining

    i = 0
    while i < len(bottrace_args):
        token = bottrace_args[i]
        if token == "--calls":
            flags.trace_calls = True
            i += 1
        elif token == "--call-counts":
            flags.count_calls = True
            i += 1
            if i < len(bottrace_args) and bottrace_args[i].isdigit():
                flags.call_counts_limit = int(bottrace_args[i])
                i += 1
        elif token == "--on-exception":
            if i + 1 < len(bottrace_args):
                flags.on_exception = bottrace_args[i + 1]
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--locals":
            flags.capture_locals = True
            i += 1
        elif token == "--timeout":
            if i + 1 < len(bottrace_args):
                try:
                    flags.timeout = int(bottrace_args[i + 1])
                    i += 2
                except ValueError:
                    remaining.append(token)
                    i += 1
            else:
                remaining.append(token)
                i += 1
        elif token == "--max-events":
            if i + 1 < len(bottrace_args):
                try:
                    max_events = int(bottrace_args[i + 1])
                    flags.max_events = None if max_events <= 0 else max_events
                    i += 2
                except ValueError:
                    remaining.append(token)
                    i += 1
            else:
                remaining.append(token)
                i += 1
        elif token == "--max-depth":
            if i + 1 < len(bottrace_args):
                try:
                    flags.max_depth = int(bottrace_args[i + 1])
                    i += 2
                except ValueError:
                    remaining.append(token)
                    i += 1
            else:
                remaining.append(token)
                i += 1
        elif token == "--include":
            if i + 1 < len(bottrace_args):
                flags.include_prefixes.append(bottrace_args[i + 1])
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--exclude":
            if i + 1 < len(bottrace_args):
                flags.exclude_prefixes.append(bottrace_args[i + 1])
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--no-comprehensions":
            flags.no_comprehensions = True
            i += 1
        elif token == "--comprehensions":
            flags.no_comprehensions = False
            i += 1
        elif token == "--backend":
            if i + 1 < len(bottrace_args):
                flags.backend = bottrace_args[i + 1]
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--breakpoint":
            if i + 1 < len(bottrace_args):
                # Store as (spec, condition) tuple; condition added later by --condition
                flags.breakpoints.append((bottrace_args[i + 1], None))
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--condition":
            if i + 1 < len(bottrace_args):
                condition = bottrace_args[i + 1]
                # Associate with the most recent breakpoint
                if flags.breakpoints:
                    last_bp, _ = flags.breakpoints[-1]
                    flags.breakpoints[-1] = (last_bp, condition)
                else:
                    # No breakpoint to attach to - will be caught as error later
                    pass
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--break-func":
            if i + 1 < len(bottrace_args):
                flags.break_funcs.append(bottrace_args[i + 1])
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--watch":
            if i + 1 < len(bottrace_args):
                flags.watches.append(bottrace_args[i + 1])
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--snapshots":
            if i + 1 < len(bottrace_args):
                try:
                    flags.max_snapshots = int(bottrace_args[i + 1])
                    i += 2
                except ValueError:
                    remaining.append(token)
                    i += 1
            else:
                remaining.append(token)
                i += 1
        elif token == "--json-out":
            if i + 1 < len(bottrace_args):
                flags.json_out = bottrace_args[i + 1]
                i += 2
            else:
                remaining.append(token)
                i += 1
        elif token == "--verbose":
            flags.verbose = True
            i += 1
        elif token == "--print-result":
            flags.print_result = True
            i += 1
        else:
            remaining.append(token)
            i += 1

    # Apply default timeout if not explicitly set (--timeout 0 means unlimited)
    if flags.timeout is None:
        flags.timeout = DEFAULT_TIMEOUT

    # If we had a -- separator, use script_args; otherwise use remaining
    if script_args is not None:
        return flags, script_args
    return flags, remaining


def main() -> int:
    """Main entry point for bottrace CLI."""
    parser = argparse.ArgumentParser(
        prog="bottrace",
        description=DESCRIPTION,
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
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
        nargs="?",
        const=10,
        metavar="N",
        help="Enable call frequency reporting (optional limit N, default 10). Note: Misses Python functions called directly from C (e.g. pygame loop).",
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
        help=f"Kill execution after N seconds (default: {DEFAULT_TIMEOUT}, use 0 for unlimited)",
    )
    run_parser.add_argument(
        "--max-events",
        type=int,
        metavar="N",
        help="Stop tracing after N events (0 or -1 for unlimited)",
    )
    run_parser.add_argument(
        "--max-depth",
        type=int,
        metavar="N",
        help="Limit trace depth to N levels",
    )
    run_parser.add_argument(
        "--include",
        action="append",
        metavar="PREFIX",
        help="Only trace files matching prefix (can be repeated)",
    )
    run_parser.add_argument(
        "--exclude",
        action="append",
        metavar="PREFIX",
        help="Exclude files matching prefix (can be repeated)",
    )
    run_parser.add_argument(
        "--no-comprehensions",
        action="store_true",
        help="Skip tracing comprehensions/generators (default: on)",
    )
    run_parser.add_argument(
        "--comprehensions",
        action="store_true",
        help="Trace comprehensions/generators (off by default to reduce noise)",
    )
    run_parser.add_argument(
        "--backend",
        choices=["auto", "monitoring", "settrace"],
        default="auto",
        help="Tracing backend to use (default: auto)",
    )
    run_parser.add_argument(
        "--breakpoint",
        action="append",
        metavar="FILE:LINE",
        help="Capture snapshot when execution reaches file:line (repeatable)",
    )
    run_parser.add_argument(
        "--break-func",
        action="append",
        metavar="PATTERN",
        help="Break when function matching PATTERN is called (repeatable). "
        "PATTERN can be: function_name, Class.method, or module:func",
    )
    run_parser.add_argument(
        "--condition",
        action="append",
        metavar="EXPR",
        help="Only capture snapshot if EXPR is truthy (applies to preceding --breakpoint)",
    )
    run_parser.add_argument(
        "--watch",
        action="append",
        metavar="EXPR",
        help="Expression to evaluate at breakpoints (repeatable)",
    )
    run_parser.add_argument(
        "--snapshots",
        type=int,
        metavar="N",
        help="Stop capturing after N snapshots",
    )
    run_parser.add_argument(
        "--json-out",
        metavar="PATH",
        help="Write breakpoint snapshots to JSON file",
    )
    run_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print snapshot summaries to stderr (useful without JSON output)",
    )
    run_parser.add_argument(
        "--print-result",
        action="store_true",
        help="Print JSON result summary to stdout (for agent discovery with --json-out)",
    )
    run_parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="Arguments to pass to the script",
    )

    raw_argv = sys.argv[1:]
    flags = RunFlags()

    if raw_argv[:1] == ["run"]:
        flags, run_args = _extract_run_flags(raw_argv[1:])
        raw_argv = ["run"] + run_args

    args = parser.parse_args(raw_argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "run":
        # --timeout 0 means unlimited (no timeout)
        effective_timeout = None if flags.timeout == 0 else flags.timeout
        return run_script(
            args.script,
            args.args,
            trace_calls=flags.trace_calls,
            count_calls=flags.count_calls,
            call_counts_limit=flags.call_counts_limit,
            on_exception=flags.on_exception,
            capture_locals=flags.capture_locals,
            timeout=effective_timeout,
            max_events=flags.max_events,
            max_depth=flags.max_depth,
            include_prefixes=flags.include_prefixes or None,
            exclude_prefixes=flags.exclude_prefixes or None,
            no_comprehensions=flags.no_comprehensions,
            backend=flags.backend,
            breakpoints=flags.breakpoints or None,
            break_funcs=flags.break_funcs or None,
            watches=flags.watches or None,
            max_snapshots=flags.max_snapshots,
            json_out=flags.json_out,
            verbose=flags.verbose,
            print_result=flags.print_result,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
