"""Tests for bottrace bounded execution controls."""

import subprocess
import sys
from pathlib import Path

EXAMPLES_DIR = Path(__file__).parent.parent / "examples"


def test_bottrace_timeout():
    """Test timeout functionality."""
    script = EXAMPLES_DIR / "slow.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(script), "--timeout", "1"],
        capture_output=True,
        text=True,
        timeout=5,  # Ensure test doesn't hang
    )
    assert result.returncode == 124, f"Expected exit code 124, got {result.returncode}"
    assert "TIMEOUT after 1s" in result.stdout
    assert "slow_loop" in result.stdout  # Stack dump should show the function


def test_bottrace_max_events():
    """Test max-events functionality."""
    script = EXAMPLES_DIR / "many_calls.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script),
            "--calls",
            "--max-events",
            "5",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "MAX_EVENTS reached (5)" in result.stdout
    # Should have exactly 5 events before the limit message
    lines = result.stdout.strip().split("\n")
    event_lines = [l for l in lines if l.startswith("CALL") or l.startswith("RETURN")]
    assert len(event_lines) == 5, f"Expected 5 events, got {len(event_lines)}"


def test_bottrace_max_events_not_reached():
    """Test that normal execution works when max-events is not reached."""
    script = EXAMPLES_DIR / "calls.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script),
            "--calls",
            "--max-events",
            "100",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "MAX_EVENTS reached" not in result.stdout
    assert "CALL main" in result.stdout
    assert "RETURN main" in result.stdout


def test_bottrace_timeout_no_hang():
    """Test that timeout works without --calls."""
    script = EXAMPLES_DIR / "slow.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(script), "--timeout", "1"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 124


def test_bottrace_timeout_with_calls():
    """Test timeout combined with --calls."""
    script = EXAMPLES_DIR / "slow.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script),
            "--calls",
            "--timeout",
            "1",
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 124
    assert "TIMEOUT after 1s" in result.stdout
    # Should have some call tracing output before timeout
    assert "CALL" in result.stdout
