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
    # Timeout message goes to stderr (watchdog thread uses os._exit)
    assert "TIMEOUT after 1s" in result.stderr
    assert "slow_loop" in result.stderr  # Stack dump should show the function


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
    # MAX_EVENTS message goes to stderr (commentary), trace data to stdout
    assert "MAX_EVENTS reached (5)" in result.stderr
    # Should have exactly 5 events in stdout (data only)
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
    # No limit message when max-events not reached (would be in stderr)
    assert "MAX_EVENTS reached" not in result.stderr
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


def test_bottrace_timeout_with_signal_blocker():
    """Test timeout works even when script blocks SIGALRM (like pygame/SDL).

    This tests the core fix: using a watchdog thread instead of signal.alarm()
    ensures timeout works even when:
    - Pygame/SDL installs its own signal handlers
    - OpenGL drivers block signals
    - C extensions mask SIGALRM
    """
    script = EXAMPLES_DIR / "signal_blocker.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(script), "--timeout", "2"],
        capture_output=True,
        text=True,
        timeout=10,  # Generous timeout in case of slow CI
    )
    assert result.returncode == 124, f"Expected exit code 124, got {result.returncode}"
    assert "TIMEOUT after 2s" in result.stderr
    # Stack dump should show the infinite_loop function
    assert "infinite_loop" in result.stderr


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
    # Timeout message goes to stderr (watchdog thread uses os._exit)
    assert "TIMEOUT after 1s" in result.stderr
    # Call tracing output goes to stdout before timeout kills the process
    # (may be empty if timeout happens before any traced calls complete)


def test_bottrace_timeout_with_call_counts():
    """Test --call-counts summary is printed even when script times out.

    This was a bug where the watchdog's os._exit() would bypass the finally
    block that prints the summary. The fix gives the watchdog access to the
    tracer so it can print the summary to stderr before exiting.
    """
    script = EXAMPLES_DIR / "slow.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script),
            "--call-counts",
            "--timeout",
            "2",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 124
    assert "TIMEOUT after 2s" in result.stderr
    # The call counts summary is printed to stderr on timeout (stdout pipes
    # may not flush properly before os._exit())
    assert "Call Counts" in result.stderr
    # Should show the slow_loop function was called
    assert "slow_loop" in result.stderr
