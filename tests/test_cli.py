"""Tests for bottrace CLI."""

import subprocess
import sys
from pathlib import Path


EXAMPLES_DIR = Path(__file__).parent.parent / "examples"


def test_bottrace_help():
    """Test that bottrace --help works."""
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "bottrace" in result.stdout
    assert "run" in result.stdout


def test_bottrace_version():
    """Test that bottrace --version works."""
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "--version"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "0.1.0" in result.stdout


def test_bottrace_run_help():
    """Test that bottrace run --help works."""
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "script" in result.stdout


def test_bottrace_run_basic():
    """Test running a simple script."""
    hello_script = EXAMPLES_DIR / "hello.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(hello_script)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Hello, world!" in result.stdout


def test_bottrace_run_with_args():
    """Test running a script with arguments."""
    hello_script = EXAMPLES_DIR / "hello.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(hello_script), "--name", "Test"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Hello, Test!" in result.stdout


def test_bottrace_run_exit_code():
    """Test that script exit codes are propagated."""
    hello_script = EXAMPLES_DIR / "hello.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(hello_script), "--exit-code", "42"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 42


def test_bottrace_run_nonexistent_script():
    """Test running a nonexistent script."""
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", "nonexistent.py"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "not found" in result.stderr


def test_bottrace_run_calls():
    """Test call tracing output for a simple script."""
    call_script = EXAMPLES_DIR / "calls.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(call_script), "--calls"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "CALL main" in result.stdout
    assert "CALL outer" in result.stdout
    assert "CALL inner" in result.stdout
    assert "RETURN inner" in result.stdout
    assert "RETURN outer" in result.stdout
    assert "RETURN main" in result.stdout


def test_bottrace_run_call_counts():
    """Test call counting output."""
    many_calls_script = EXAMPLES_DIR / "many_calls.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(many_calls_script),
            "--call-counts",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Call Counts (Top 10):" in result.stdout
    assert "100 calls to inner" in result.stdout
    assert "1 calls to outer" in result.stdout
    assert "1 calls to main" in result.stdout
