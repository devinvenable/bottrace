"""Tests for bottrace breakpoint functionality."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_breakpoint_basic(tmp_path):
    """Test basic breakpoint capture."""
    script = tmp_path / "bp_test.py"
    script.write_text("""
def foo():
    x = 1
    y = 2  # line 4 - breakpoint here
    z = 3
    return z

if __name__ == "__main__":
    foo()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:4",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    assert json_out.exists()

    data = json.loads(json_out.read_text())
    assert data["version"] == 1
    assert len(data["snapshots"]) == 1

    snap = data["snapshots"][0]
    assert f"{script}:4" in snap["breakpoint"]
    assert snap["stack"][0]["function"] == "foo"
    assert snap["stack"][0]["lineno"] == 4
    assert "x" in snap["stack"][0]["locals"]
    assert snap["stack"][0]["locals"]["x"] == "1"


def test_watch_expression(tmp_path):
    """Test watch expression evaluation."""
    script = tmp_path / "watch_test.py"
    script.write_text("""
items = [1, 2, 3, 4, 5]
total = sum(items)  # line 3
print(total)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--watch", "len(items)",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())

    watches = data["snapshots"][0]["watches"]
    assert len(watches) == 1
    assert watches[0]["expression"] == "len(items)"
    assert watches[0]["value"] == "5"
    assert watches[0]["error"] is None


def test_max_snapshots(tmp_path):
    """Test --snapshots limit."""
    script = tmp_path / "loop_test.py"
    script.write_text("""
for i in range(10):
    x = i  # line 3 - breakpoint
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--snapshots", "3",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 3


def test_invalid_breakpoint_format(tmp_path):
    """Test error handling for invalid breakpoint format."""
    script = tmp_path / "dummy.py"
    script.write_text("print('hello')")

    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", "invalid_no_colon",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "Invalid breakpoint format" in result.stderr


def test_breakpoint_file_not_found(tmp_path):
    """Test error handling for nonexistent breakpoint file."""
    script = tmp_path / "dummy.py"
    script.write_text("print('hello')")

    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", "nonexistent.py:10",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "not found" in result.stderr


def test_watch_expression_error(tmp_path):
    """Test watch expression error handling."""
    script = tmp_path / "error_test.py"
    script.write_text("""
x = 1  # line 2
print(x)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:2",
            "--watch", "undefined_var",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())

    watches = data["snapshots"][0]["watches"]
    assert watches[0]["error"] is not None
    assert "NameError" in watches[0]["error"]


def test_combined_calls_and_breakpoints(tmp_path):
    """Test using --calls and --breakpoint together."""
    script = tmp_path / "combined_test.py"
    script.write_text("""
def foo():
    x = 1  # line 3
    return x

if __name__ == "__main__":
    foo()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--calls",
            "--breakpoint", f"{script}:3",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Call tracing goes to stdout
    assert "CALL foo" in result.stdout
    # Breakpoints go to JSON file
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1


def test_multiple_breakpoints(tmp_path):
    """Test multiple breakpoints in same file."""
    script = tmp_path / "multi_bp.py"
    script.write_text("""
def foo():
    a = 1  # line 3
    b = 2  # line 4
    return a + b

if __name__ == "__main__":
    foo()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--breakpoint", f"{script}:4",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 2


def test_multiple_watch_expressions(tmp_path):
    """Test multiple watch expressions."""
    script = tmp_path / "multi_watch.py"
    script.write_text("""
items = [1, 2, 3]
name = "test"
x = 42
y = x * 2  # line 5 - breakpoint here, x is already defined
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:5",
            "--watch", "len(items)",
            "--watch", "name.upper()",
            "--watch", "x * 2",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())

    watches = data["snapshots"][0]["watches"]
    assert len(watches) == 3
    assert watches[0]["value"] == "3"
    assert watches[1]["value"] == "'TEST'"
    assert watches[2]["value"] == "84"


def test_stack_depth(tmp_path):
    """Test that stack captures multiple frames."""
    script = tmp_path / "stack_test.py"
    script.write_text("""
def inner():
    x = 1  # line 3

def middle():
    inner()

def outer():
    middle()

if __name__ == "__main__":
    outer()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())

    stack = data["snapshots"][0]["stack"]
    # Should have at least inner, middle, outer, <module>
    assert len(stack) >= 4
    assert stack[0]["function"] == "inner"
    assert stack[1]["function"] == "middle"
    assert stack[2]["function"] == "outer"


def test_json_survives_timeout(tmp_path):
    """Test that JSON file is created even when process times out."""
    script = tmp_path / "slow_loop.py"
    script.write_text("""
import time
for i in range(100):
    x = i  # line 4 - breakpoint
    time.sleep(0.1)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:4",
            "--snapshots", "3",
            "--timeout", "2",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    # Should timeout (exit 124) or complete with snapshots
    # Either way, JSON should exist with captured snapshots
    assert json_out.exists(), "JSON file should exist even after timeout"
    data = json.loads(json_out.read_text())
    assert data["version"] == 1
    # Should have captured at least some snapshots before timeout/limit
    assert len(data["snapshots"]) >= 1, "Should have captured at least 1 snapshot"


def test_verbose_output(tmp_path):
    """Test --verbose flag prints snapshot summaries to stderr."""
    script = tmp_path / "verbose_test.py"
    script.write_text("""
def foo():
    x = 42
    y = "hello"  # line 4 - breakpoint
    return x

if __name__ == "__main__":
    foo()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:4",
            "--watch", "x * 2",
            "--verbose",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Check verbose output went to stderr
    assert "SNAPSHOT #1" in result.stderr
    assert "foo()" in result.stderr
    assert "x = 42" in result.stderr
    assert "Watch x * 2 = 84" in result.stderr
    # JSON should still be created
    assert json_out.exists()
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1


def test_breakpoint_hit_count_summary(tmp_path):
    """Test that breakpoint hit counts are printed after execution."""
    script = tmp_path / "loop_bp.py"
    script.write_text("""
def process(x):
    return x * 2  # line 3 - breakpoint here

for i in range(5):
    process(i)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Check hit count summary in stderr
    assert "Breakpoint hits:" in result.stderr
    assert "5 hits" in result.stderr

    # JSON should have 5 snapshots
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 5


# Tests for def line breakpoint adjustment


def test_breakpoint_on_def_line_adjusted(tmp_path):
    """Test that breakpoint on 'def' line is adjusted to first body statement."""
    script = tmp_path / "def_test.py"
    script.write_text("""def foo():
    x = 1
    return x

if __name__ == "__main__":
    foo()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:1",  # line 1 is 'def foo():'
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Should warn about adjustment
    assert "Adjusted breakpoint from line 1 (def) to line 2" in result.stderr
    # Snapshot should fire when foo() is called, not at import
    assert json_out.exists()
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    # Should capture at line 2 inside foo()
    snap = data["snapshots"][0]
    assert snap["stack"][0]["function"] == "foo"
    assert snap["stack"][0]["lineno"] == 2


def test_breakpoint_on_async_def_line(tmp_path):
    """Test that breakpoint on 'async def' line is adjusted."""
    script = tmp_path / "async_def_test.py"
    script.write_text("""import asyncio

async def bar():
    x = 42
    return x

if __name__ == "__main__":
    asyncio.run(bar())
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",  # line 3 is 'async def bar():'
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    assert "Adjusted breakpoint from line 3 (def) to line 4" in result.stderr
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["function"] == "bar"


def test_breakpoint_on_def_with_docstring(tmp_path):
    """Test that breakpoint skips docstring and goes to first real statement."""
    script = tmp_path / "docstring_test.py"
    script.write_text('''def documented():
    """This is a docstring."""
    x = 1
    return x

if __name__ == "__main__":
    documented()
''')

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:1",  # 'def documented():'
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Should skip docstring (line 2) and adjust to line 3
    assert "Adjusted breakpoint from line 1 (def) to line 3" in result.stderr
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["lineno"] == 3


def test_breakpoint_on_non_def_line_not_adjusted(tmp_path):
    """Test that non-def lines are not adjusted."""
    script = tmp_path / "non_def_test.py"
    script.write_text("""x = 1
y = 2
print(x + y)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:2",  # 'y = 2' - not a def
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Should NOT have adjustment warning
    assert "Adjusted breakpoint" not in result.stderr
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["lineno"] == 2


def test_breakpoint_on_oneliner_def(tmp_path):
    """Test one-liner function: def foo(): return 1.

    For one-liners, the def and body are on the same line, so we can't
    adjust - breakpoint fires both at module load (def) and function call.
    This is a Python limitation, not something we can work around.
    """
    script = tmp_path / "oneliner_test.py"
    # Note: one-liner functions have body on same line as def
    script.write_text("""def oneliner(): return 42

if __name__ == "__main__":
    result = oneliner()
    print(result)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:1",  # 'def oneliner(): return 42'
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # One-liner: body is on same line as def, so no adjustment possible.
    # Breakpoint fires twice: once at import (def), once at call (body).
    # This is expected Python behavior for same-line code.
    assert "Adjusted breakpoint" not in result.stderr
    data = json.loads(json_out.read_text())
    # Fires at both import (def executed) and call (body executed)
    assert len(data["snapshots"]) == 2
    # First hit is at module level (defining the function)
    assert data["snapshots"][0]["stack"][0]["function"] == "<module>"
    # Second hit is inside the function
    assert data["snapshots"][1]["stack"][0]["function"] == "oneliner"


def test_breakpoint_on_def_fires_on_call_not_import(tmp_path):
    """Verify def-line breakpoint fires when function is called, not at import."""
    script = tmp_path / "call_not_import.py"
    script.write_text("""def target():
    marker = "CALLED"
    return marker

# This runs at import time
import_marker = "IMPORT"

if __name__ == "__main__":
    # This runs when function is called
    target()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:1",  # def target():
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # Breakpoint should fire when target() is called
    assert len(data["snapshots"]) == 1
    snap = data["snapshots"][0]
    # The 'marker' variable should be visible in locals
    # (meaning we're inside the function, not at import)
    assert snap["stack"][0]["function"] == "target"


# Tests for --break-func (function name breakpoints)


def test_break_func_simple_function(tmp_path):
    """Test --break-func with a simple function name."""
    script = tmp_path / "func_test.py"
    script.write_text("""
def greet(name):
    return f"Hello, {name}!"

def main():
    msg = greet("world")
    print(msg)

if __name__ == "__main__":
    main()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "greet",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    assert json_out.exists()

    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    snap = data["snapshots"][0]
    assert snap["stack"][0]["function"] == "greet"
    assert "name" in snap["stack"][0]["locals"]
    assert snap["stack"][0]["locals"]["name"] == "'world'"


def test_break_func_class_method(tmp_path):
    """Test --break-func with Class.method pattern."""
    script = tmp_path / "class_test.py"
    script.write_text("""
class Calculator:
    def __init__(self, value):
        self.value = value

    def add(self, x):
        return self.value + x

    def multiply(self, x):
        return self.value * x

class OtherClass:
    def add(self, x):
        return x + 100

if __name__ == "__main__":
    calc = Calculator(10)
    print(calc.add(5))
    print(calc.multiply(3))
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "Calculator.add",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    snap = data["snapshots"][0]
    assert snap["stack"][0]["function"] == "add"
    # Should have self and x in locals
    assert "self" in snap["stack"][0]["locals"]
    assert "x" in snap["stack"][0]["locals"]


def test_break_func_matches_all_methods_with_same_name(tmp_path):
    """Test that --break-func matches all methods with the same name."""
    script = tmp_path / "multi_method.py"
    script.write_text("""
class A:
    def process(self):
        return "A"

class B:
    def process(self):
        return "B"

if __name__ == "__main__":
    a = A()
    b = B()
    print(a.process())
    print(b.process())
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "process",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Should warn about multiple matches
    assert "matched 2 functions" in result.stderr
    # Both calls should be captured
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 2


def test_break_func_no_match_error(tmp_path):
    """Test error handling when no function matches."""
    script = tmp_path / "no_match.py"
    script.write_text("""
def foo():
    pass

if __name__ == "__main__":
    foo()
""")

    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "nonexistent_function",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "No function matching 'nonexistent_function' found" in result.stderr


def test_break_func_with_watch(tmp_path):
    """Test --break-func combined with --watch."""
    script = tmp_path / "watch_test.py"
    script.write_text("""
def calculate(a, b):
    result = a + b
    return result

if __name__ == "__main__":
    print(calculate(10, 20))
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "calculate",
            "--watch", "a + b",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    watches = data["snapshots"][0]["watches"]
    assert len(watches) == 1
    assert watches[0]["expression"] == "a + b"
    assert watches[0]["value"] == "30"


def test_break_func_combined_with_breakpoint(tmp_path):
    """Test --break-func combined with --breakpoint."""
    script = tmp_path / "combined.py"
    script.write_text("""
def target():
    x = 1
    return x

y = 2  # line 6 - breakpoint here

if __name__ == "__main__":
    print(y)
    target()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:6",
            "--break-func", "target",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # Should have 2 snapshots: one from --breakpoint, one from --break-func
    assert len(data["snapshots"]) == 2


def test_break_func_nested_function(tmp_path):
    """Test --break-func with nested function."""
    script = tmp_path / "nested.py"
    script.write_text("""
def outer():
    def inner():
        return 42
    return inner()

if __name__ == "__main__":
    print(outer())
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "inner",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["function"] == "inner"


def test_break_func_async_function(tmp_path):
    """Test --break-func with async function."""
    script = tmp_path / "async_test.py"
    script.write_text("""
import asyncio

async def fetch_data():
    return "data"

if __name__ == "__main__":
    asyncio.run(fetch_data())
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--break-func", "fetch_data",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["function"] == "fetch_data"

# Tests for conditional breakpoints (--condition)


def test_conditional_breakpoint_basic(tmp_path):
    """Test conditional breakpoint that only fires when condition is true."""
    script = tmp_path / "cond_test.py"
    script.write_text("""
for i in range(10):
    x = i * 2  # line 3 - breakpoint
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "i == 5",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # Should only capture snapshot when i == 5
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["locals"]["i"] == "5"


def test_conditional_breakpoint_never_true(tmp_path):
    """Test that no snapshots are captured when condition is never true."""
    script = tmp_path / "never_true.py"
    script.write_text("""
for i in range(5):
    x = i  # line 3
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "i > 100",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    assert json_out.exists()
    data = json.loads(json_out.read_text())
    # No snapshots because condition is never true
    assert len(data["snapshots"]) == 0
    # Hit count should still be recorded (breakpoint was hit but condition false)
    assert "5 hits" in result.stderr


def test_conditional_breakpoint_multiple_matches(tmp_path):
    """Test condition that matches multiple times."""
    script = tmp_path / "multi_match.py"
    script.write_text("""
for i in range(10):
    x = i  # line 3
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "i % 3 == 0",  # i = 0, 3, 6, 9
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # Should capture 4 snapshots (i = 0, 3, 6, 9)
    assert len(data["snapshots"]) == 4


def test_conditional_breakpoint_object_condition(tmp_path):
    """Test condition with object checks like 'obj is None'."""
    script = tmp_path / "obj_cond.py"
    script.write_text("""
def process(obj):
    x = obj  # line 3

process(None)
process("valid")
process(None)
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "obj is None",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # Should capture 2 snapshots (when obj is None)
    assert len(data["snapshots"]) == 2


def test_conditional_breakpoint_syntax_error(tmp_path):
    """Test condition with syntax error logs warning."""
    script = tmp_path / "syntax_err.py"
    script.write_text("""
for i in range(3):
    x = i  # line 3
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "i ==",  # syntax error
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Should log condition error
    assert "condition error" in result.stderr
    assert "SyntaxError" in result.stderr
    # No snapshots due to error
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 0


def test_conditional_breakpoint_undefined_variable(tmp_path):
    """Test condition referencing undefined variable."""
    script = tmp_path / "undef_var.py"
    script.write_text("""
x = 1  # line 2
y = 2
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:2",
            "--condition", "undefined_var > 0",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # Should log condition error
    assert "condition error" in result.stderr
    assert "NameError" in result.stderr


def test_conditional_breakpoint_with_watch(tmp_path):
    """Test conditional breakpoint combined with watch expressions."""
    script = tmp_path / "cond_watch.py"
    script.write_text("""
for i in range(5):
    x = i * 10  # line 3
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "i == 3",
            "--watch", "i * 10",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    assert len(data["snapshots"]) == 1
    # Watch should evaluate
    assert data["snapshots"][0]["watches"][0]["value"] == "30"


def test_conditional_breakpoint_without_condition(tmp_path):
    """Test that breakpoints without condition work as before."""
    script = tmp_path / "no_cond.py"
    script.write_text("""
for i in range(3):
    x = i  # line 3
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # All 3 iterations captured
    assert len(data["snapshots"]) == 3


def test_multiple_breakpoints_different_conditions(tmp_path):
    """Test multiple breakpoints each with their own condition."""
    script = tmp_path / "multi_bp_cond.py"
    script.write_text("""
for i in range(5):
    a = i  # line 3
    b = i * 2  # line 4
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "i == 1",
            "--breakpoint", f"{script}:4",
            "--condition", "i == 3",
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # 2 snapshots total: one at line 3 when i==1, one at line 4 when i==3
    assert len(data["snapshots"]) == 2


def test_conditional_breakpoint_truthy_values(tmp_path):
    """Test that condition checks truthiness (not just True/False)."""
    script = tmp_path / "truthy.py"
    script.write_text("""
items = []
x = 1  # line 3
items = [1, 2, 3]
y = 2  # line 5
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--condition", "items",  # empty list is falsy
            "--breakpoint", f"{script}:5",
            "--condition", "items",  # non-empty list is truthy
            "--json-out", str(json_out),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    data = json.loads(json_out.read_text())
    # Only line 5 should trigger (items is truthy there)
    assert len(data["snapshots"]) == 1
    assert data["snapshots"][0]["stack"][0]["lineno"] == 5


# Tests for --print-result (stdout/stderr separation)


def test_print_result(tmp_path):
    """Test --print-result outputs JSON result summary to stdout."""
    script = tmp_path / "bp_test.py"
    script.write_text("""
def foo():
    x = 1  # line 3 - breakpoint
    return x

def bar():
    foo()  # hits breakpoint
    foo()  # hits again

bar()
""")

    json_out = tmp_path / "trace.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:3",
            "--json-out", str(json_out),
            "--print-result",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"

    # stdout should contain the JSON result summary
    lines = result.stdout.strip().split("\n")
    # Last line should be the result JSON
    result_line = lines[-1]
    result_data = json.loads(result_line)

    assert result_data["result_file"] == str(json_out)
    assert result_data["snapshots"] == 2  # foo() called twice


def test_print_result_without_json_out(tmp_path):
    """Test --print-result is ignored without --json-out."""
    script = tmp_path / "bp_test.py"
    script.write_text("""
x = 1  # line 2
""")

    result = subprocess.run(
        [
            sys.executable, "-m", "bottrace", "run", str(script),
            "--breakpoint", f"{script}:2",
            "--print-result",  # Should be ignored without --json-out
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    # stdout should have NDJSON snapshot, not result JSON
    lines = [l for l in result.stdout.strip().split("\n") if l]
    # Should be NDJSON format (single snapshot line), no result_file key
    for line in lines:
        data = json.loads(line)
        assert "result_file" not in data
        assert "breakpoint" in data  # It's a snapshot, not result
