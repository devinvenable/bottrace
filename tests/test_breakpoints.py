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
