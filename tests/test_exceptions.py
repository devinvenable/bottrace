"""Tests for bottrace exception handling."""

import subprocess
import sys
from pathlib import Path

EXAMPLES_DIR = Path(__file__).parent.parent / "examples"


def test_bottrace_exception_default():
    """Test default exception handling (standard stderr)."""
    script = EXAMPLES_DIR / "exception.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(script)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "bottrace: error: ValueError: Oops" in result.stderr


def test_bottrace_exception_snapshot():
    """Test exception snapshot without locals."""
    script = EXAMPLES_DIR / "exception.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(script), "--on-exception", "snapshot"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "Exception: ValueError(Oops)" in result.stdout
    assert "Stack:" in result.stdout
    # Check for function name and filename separately or part of the line
    assert "inner()" in result.stdout
    assert "exception.py" in result.stdout
    assert "Locals:" not in result.stdout


def test_bottrace_exception_snapshot_locals():
    """Test exception snapshot with locals."""
    script = EXAMPLES_DIR / "exception.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script),
            "--on-exception",
            "snapshot",
            "--locals",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "Exception: ValueError(Oops)" in result.stdout
    assert "Stack:" in result.stdout
    assert "Locals:" in result.stdout
    assert "x: 10" in result.stdout
    assert "y: 20" in result.stdout
