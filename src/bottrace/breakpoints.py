"""Breakpoint snapshot functionality for bottrace."""

from __future__ import annotations

import ast
import builtins
import json
import os
import sys
import time
from dataclasses import dataclass, field, asdict
from typing import Any, TextIO


# Safe builtins for watch expression evaluation
SAFE_BUILTINS = {
    'len', 'type', 'str', 'repr', 'int', 'float', 'bool', 'list', 'dict', 'set',
    'tuple', 'min', 'max', 'sum', 'sorted', 'reversed', 'enumerate', 'zip',
    'range', 'abs', 'round', 'hasattr', 'getattr', 'isinstance', 'issubclass',
    'None', 'True', 'False', 'any', 'all', 'ord', 'chr', 'hex', 'bin', 'oct',
}


@dataclass
class Breakpoint:
    """A file:line breakpoint specification."""
    filepath: str      # Absolute path for matching
    lineno: int
    original: str      # Original user input for error messages
    condition: str | None = None  # Optional condition expression


@dataclass
class StackFrame:
    """A single frame in the captured stack."""
    function: str
    filename: str
    lineno: int
    locals: dict[str, str] | None = None


@dataclass
class WatchResult:
    """Result of evaluating a watch expression."""
    expression: str
    value: str | None = None
    error: str | None = None


@dataclass
class Snapshot:
    """A captured breakpoint snapshot."""
    breakpoint: str          # file:line that triggered
    timestamp: float         # time.time()
    stack: list[StackFrame] = field(default_factory=list)
    watches: list[WatchResult] = field(default_factory=list)


@dataclass
class FunctionBreakpoint:
    """A resolved function breakpoint with location info."""
    filepath: str      # Absolute path
    lineno: int        # Line of first body statement
    func_name: str     # Resolved function name (e.g., "MyClass.method")
    pattern: str       # Original user pattern


def _match_pattern(name: str, pattern: str) -> bool:
    """
    Check if a function name matches the given pattern.

    Pattern matching rules:
    - Exact match: "foo" matches "foo"
    - Suffix match: ".foo" matches "Class.foo", "module.Class.foo"
    - Contains: "*foo*" matches anything containing "foo"
    - Simple pattern: "foo" matches any function named "foo"

    Args:
        name: Fully qualified function name (e.g., "MyClass.method")
        pattern: User-provided pattern

    Returns:
        True if name matches pattern
    """
    # Exact match
    if name == pattern:
        return True

    # If pattern contains ":", treat as module:function spec
    if ":" in pattern:
        # module:Class.method -> match Class.method suffix
        _, func_pattern = pattern.rsplit(":", 1)
        return name == func_pattern or name.endswith("." + func_pattern)

    # Simple name match - match function name anywhere in hierarchy
    # "foo" matches "foo", "Class.foo", "module.Class.foo"
    if "." not in pattern:
        # Match if pattern equals name or is the last component
        parts = name.split(".")
        return pattern in parts

    # Dotted pattern like "Class.method" - match suffix
    return name == pattern or name.endswith("." + pattern)


def _find_functions_in_source(
    source: str,
    filepath: str,
) -> list[tuple[str, int]]:
    """
    Find all function/method definitions in source code.

    Args:
        source: Python source code
        filepath: Path for error reporting

    Returns:
        List of (qualified_name, first_body_lineno) tuples
    """
    try:
        tree = ast.parse(source, filename=filepath)
    except SyntaxError:
        return []

    results = []

    def visit_function(node: ast.FunctionDef | ast.AsyncFunctionDef, prefix: str = "") -> None:
        """Visit a function definition and record it."""
        qualified_name = f"{prefix}{node.name}" if prefix else node.name
        body_line = _find_first_body_line(node)
        if body_line is not None:
            results.append((qualified_name, body_line))

        # Visit nested functions/classes
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit_function(child, prefix=f"{qualified_name}.")
            elif isinstance(child, ast.ClassDef):
                visit_class(child, prefix=f"{qualified_name}.")

    def visit_class(node: ast.ClassDef, prefix: str = "") -> None:
        """Visit a class and record its methods."""
        class_prefix = f"{prefix}{node.name}."
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit_function(child, prefix=class_prefix)
            elif isinstance(child, ast.ClassDef):
                visit_class(child, prefix=class_prefix)

    # Process top-level definitions
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            visit_function(node)
        elif isinstance(node, ast.ClassDef):
            visit_class(node)

    return results


def resolve_function_breakpoint(
    pattern: str,
    search_paths: list[str],
    warn_stream: TextIO | None = None,
) -> list[Breakpoint]:
    """
    Resolve a function name pattern to file:line breakpoints.

    Scans Python files in search_paths for function definitions matching
    the pattern.

    Args:
        pattern: Function pattern like "main", "Class.method", "module:func"
        search_paths: Directories to search for Python files
        warn_stream: Stream for warnings (default: stderr)

    Returns:
        List of Breakpoint objects for matching functions

    Raises:
        ValueError: If no matches found or pattern is invalid
    """
    if not pattern:
        raise ValueError("Empty function pattern")

    stream = warn_stream if warn_stream is not None else sys.stderr
    matches: list[Breakpoint] = []

    # Collect all Python files from search paths
    python_files: list[str] = []
    for search_path in search_paths:
        abs_path = os.path.abspath(search_path)
        if os.path.isfile(abs_path) and abs_path.endswith(".py"):
            python_files.append(abs_path)
        elif os.path.isdir(abs_path):
            for root, _, files in os.walk(abs_path):
                for f in files:
                    if f.endswith(".py"):
                        python_files.append(os.path.join(root, f))

    # Search each file for matching functions
    for filepath in python_files:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                source = f.read()
        except (OSError, UnicodeDecodeError):
            continue

        functions = _find_functions_in_source(source, filepath)
        for func_name, lineno in functions:
            if _match_pattern(func_name, pattern):
                matches.append(Breakpoint(
                    filepath=filepath,
                    lineno=lineno,
                    original=f"{pattern} ({func_name} at {os.path.basename(filepath)}:{lineno})",
                ))

    if not matches:
        raise ValueError(f"No function matching '{pattern}' found in search paths")

    if len(matches) > 1:
        print(
            f"bottrace: --break-func '{pattern}' matched {len(matches)} functions:",
            file=stream,
        )
        for bp in matches:
            print(f"  {bp.original}", file=stream)

    return matches


def _format_value(value: Any, max_len: int = 100) -> str:
    """Format a value for display, truncating if necessary."""
    try:
        r = repr(value)
    except Exception:
        r = "<error formatting value>"

    if len(r) > max_len:
        return r[:max_len - 3] + "..."
    return r


def _is_docstring(node: ast.stmt) -> bool:
    """Check if a statement node is a docstring (string expression)."""
    if isinstance(node, ast.Expr):
        # Python 3.8+ uses ast.Constant for string literals
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return True
    return False


def _find_first_body_line(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int | None:
    """
    Find the line number of the first executable statement in a function body.

    Skips docstrings if present. Returns None if function body is empty or
    contains only a docstring.
    """
    body = func_node.body
    if not body:
        return None

    # Check if first statement is a docstring - if so, skip it
    start_idx = 0
    if _is_docstring(body[0]):
        start_idx = 1

    # Get the first non-docstring statement
    if start_idx < len(body):
        return body[start_idx].lineno

    # Function has only a docstring - fall back to docstring line
    return body[0].lineno


def _adjust_def_breakpoint(filepath: str, lineno: int) -> tuple[int, str | None]:
    """
    Check if a breakpoint is on a def line and adjust to first body statement.

    Args:
        filepath: Absolute path to the source file
        lineno: Original line number

    Returns:
        Tuple of (adjusted_lineno, warning_message or None)
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            source = f.read()
    except (OSError, UnicodeDecodeError):
        return lineno, None

    # Quick check: does this line look like a def?
    lines = source.splitlines()
    if lineno < 1 or lineno > len(lines):
        return lineno, None

    line_text = lines[lineno - 1].lstrip()
    if not (line_text.startswith('def ') or line_text.startswith('async def ')):
        return lineno, None

    # Parse the file and find the function at this line
    try:
        tree = ast.parse(source, filename=filepath)
    except SyntaxError:
        return lineno, None

    # Walk the AST to find function defined at this line
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.lineno == lineno:
                # Found the function - get first body line
                body_line = _find_first_body_line(node)
                if body_line is not None and body_line != lineno:
                    warning = (
                        f"Adjusted breakpoint from line {lineno} (def) "
                        f"to line {body_line} (first statement)"
                    )
                    return body_line, warning
                # Body is on same line (one-liner) or empty - keep original
                return lineno, None

    return lineno, None


def parse_breakpoint(
    spec: str,
    warn_stream: TextIO | None = None,
    condition: str | None = None,
) -> Breakpoint:
    """
    Parse 'file:line' format.

    If the breakpoint is on a function definition line, it will be automatically
    adjusted to the first statement in the function body so it fires when the
    function is called, not when the module is imported.

    Args:
        spec: String like "app/core.py:141"
        warn_stream: Stream to print adjustment warnings (default: stderr)
        condition: Optional condition expression (e.g., "x > 10")

    Returns:
        Breakpoint with absolute filepath

    Raises:
        ValueError: If format is invalid or file doesn't exist
    """
    # Split on last colon (handles Windows paths like C:\foo.py:10)
    parts = spec.rsplit(':', 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid breakpoint format: {spec} (expected file:line)")

    filepath, line_str = parts
    try:
        lineno = int(line_str)
    except ValueError:
        raise ValueError(f"Invalid line number in breakpoint: {spec}")

    abs_path = os.path.abspath(filepath)
    if not os.path.isfile(abs_path):
        raise ValueError(f"Breakpoint file not found: {filepath}")

    # Check and adjust def line breakpoints
    adjusted_lineno, warning = _adjust_def_breakpoint(abs_path, lineno)
    if warning:
        stream = warn_stream if warn_stream is not None else sys.stderr
        print(f"bottrace: {warning}", file=stream)

    return Breakpoint(
        filepath=abs_path,
        lineno=adjusted_lineno,
        original=spec,
        condition=condition,
    )


def capture_stack(
    frame,
    include_locals: bool = True,
    max_locals_frames: int = 3
) -> list[StackFrame]:
    """
    Walk the frame chain and capture stack info.

    Args:
        frame: Current frame object
        include_locals: Whether to capture local variables
        max_locals_frames: How many top frames to include locals for

    Returns:
        List of StackFrame objects, most recent first
    """
    frames = []
    current = frame
    depth = 0

    while current is not None:
        code = current.f_code

        locals_dict = None
        if include_locals and depth < max_locals_frames:
            locals_dict = {}
            for k, v in sorted(current.f_locals.items()):
                locals_dict[k] = _format_value(v)

        frames.append(StackFrame(
            function=code.co_name,
            filename=code.co_filename,
            lineno=current.f_lineno,
            locals=locals_dict,
        ))

        current = current.f_back
        depth += 1

    return frames


def _make_safe_globals(frame) -> dict:
    """
    Build a restricted globals dict for safe expression evaluation.

    Args:
        frame: Frame object providing locals/globals context

    Returns:
        Dict with safe builtins and frame globals (excluding dunder names)
    """
    safe_globals = {}
    for name in SAFE_BUILTINS:
        if hasattr(builtins, name):
            safe_globals[name] = getattr(builtins, name)

    # Add frame globals (for module-level names like classes, imports)
    # but don't allow overwriting safe builtins
    for k, v in frame.f_globals.items():
        if k not in safe_globals and not k.startswith('__'):
            safe_globals[k] = v

    # Restrict __builtins__ access
    safe_globals['__builtins__'] = {}
    return safe_globals


def evaluate_condition(expr: str, frame) -> tuple[bool, str | None]:
    """
    Safely evaluate a condition expression in frame context.

    Args:
        expr: Boolean expression like "x > 10" or "obj is None"
        frame: Frame object providing locals/globals context

    Returns:
        Tuple of (result, error_message).
        - If evaluation succeeds: (bool(value), None)
        - If evaluation fails: (False, error_string)
    """
    safe_globals = _make_safe_globals(frame)
    eval_locals = frame.f_locals

    try:
        value = eval(expr, safe_globals, eval_locals)
        return (bool(value), None)
    except Exception as e:
        return (False, f"{type(e).__name__}: {e}")


def evaluate_watch(expr: str, frame) -> WatchResult:
    """
    Safely evaluate a watch expression in frame context.

    Args:
        expr: Expression like "len(items)" or "self.name"
        frame: Frame object providing locals/globals context

    Returns:
        WatchResult with value or error
    """
    safe_globals = _make_safe_globals(frame)
    eval_locals = frame.f_locals

    try:
        value = eval(expr, safe_globals, eval_locals)
        return WatchResult(expression=expr, value=_format_value(value))
    except Exception as e:
        return WatchResult(expression=expr, error=f"{type(e).__name__}: {e}")


class SnapshotWriter:
    """Writes snapshots to JSON output."""

    def __init__(
        self,
        output_path: str | None = None,
        stream: TextIO | None = None,
        verbose: bool = False,
    ):
        """
        Initialize snapshot writer.

        Args:
            output_path: Path to write JSON file (flushes after each snapshot)
            stream: Stream for NDJSON output (writes immediately)
            verbose: Print snapshot summaries to stderr
        """
        self.output_path = output_path
        self.stream = stream
        self.verbose = verbose
        self.snapshots: list[Snapshot] = []

    def _flush_to_file(self) -> None:
        """Write current snapshots to JSON file (crash-safe incremental write)."""
        if self.output_path:
            output = {
                "version": 1,
                "snapshots": [asdict(s) for s in self.snapshots],
            }
            with open(self.output_path, 'w') as f:
                json.dump(output, f, indent=2)

    def add(self, snapshot: Snapshot) -> None:
        """Add a snapshot and flush to disk immediately."""
        self.snapshots.append(snapshot)

        # Always flush to file immediately (crash-safe)
        # This ensures data is preserved even if process is killed by timeout
        if self.output_path:
            self._flush_to_file()

        # If streaming to stdout (no output_path), emit as NDJSON
        if self.stream and not self.output_path:
            self.stream.write(json.dumps(asdict(snapshot)) + "\n")
            self.stream.flush()

        # Print summary to stderr if verbose
        if self.verbose:
            self._print_summary(snapshot)

    def _print_summary(self, snapshot: Snapshot) -> None:
        """Print a human-readable snapshot summary to stderr."""
        print(f"SNAPSHOT #{self.count} at {snapshot.breakpoint}", file=sys.stderr)
        if snapshot.stack:
            top_frame = snapshot.stack[0]
            print(f"  Function: {top_frame.function}()", file=sys.stderr)
            if top_frame.locals:
                for k, v in list(top_frame.locals.items())[:5]:
                    print(f"    {k} = {v}", file=sys.stderr)
                if len(top_frame.locals) > 5:
                    print(f"    ... ({len(top_frame.locals) - 5} more locals)", file=sys.stderr)
        if snapshot.watches:
            for w in snapshot.watches:
                if w.error:
                    print(f"  Watch {w.expression}: ERROR - {w.error}", file=sys.stderr)
                else:
                    print(f"  Watch {w.expression} = {w.value}", file=sys.stderr)
        sys.stderr.flush()

    def finalize(self) -> None:
        """Finalize output - ensures JSON file is written even if no snapshots."""
        # Always write if output_path is set (ensures file exists even with 0 snapshots)
        if self.output_path:
            self._flush_to_file()

    @property
    def count(self) -> int:
        """Number of snapshots captured."""
        return len(self.snapshots)
