"""Tests for bottrace CLI."""

import subprocess
import sys
from pathlib import Path

import pytest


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


def test_bottrace_run_backend_settrace():
    """Test explicitly selecting the settrace backend."""
    call_script = EXAMPLES_DIR / "calls.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(call_script), "--backend", "settrace", "--calls"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "CALL main" in result.stdout


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sys.monitoring requires Python 3.12+")
def test_bottrace_run_backend_monitoring():
    """Test explicitly selecting the sys.monitoring backend."""
    call_script = EXAMPLES_DIR / "calls.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(call_script), "--backend", "monitoring", "--calls"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "CALL main" in result.stdout


def test_bottrace_run_comprehensions_present():
    """Test that comprehension frames appear by default."""
    comp_script = EXAMPLES_DIR / "comprehensions.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(comp_script), "--calls"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    # Note: Python 3.13+ inlines list/dict/set comprehensions, only genexpr is traced
    assert "<genexpr>" in result.stdout


def test_bottrace_run_no_comprehensions():
    """Test --no-comprehensions skips comprehension frames."""
    comp_script = EXAMPLES_DIR / "comprehensions.py"
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(comp_script), "--calls", "--no-comprehensions"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    # Note: Python 3.13+ inlines list/dict/set comprehensions, only genexpr is traced
    assert "<genexpr>" not in result.stdout
    assert "CALL helper" in result.stdout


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


def test_bottrace_max_depth():
    """Test --max-depth limits call tracing depth."""
    call_script = EXAMPLES_DIR / "calls.py"
    # calls.py has: <module> -> main -> outer -> inner
    # With max-depth 2, we should see <module> (depth 1) and main (depth 2) only
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(call_script), "--calls", "--max-depth", "2"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "CALL <module>" in result.stdout
    assert "CALL main" in result.stdout
    assert "RETURN main" in result.stdout
    assert "RETURN <module>" in result.stdout
    # Should NOT see outer or inner
    assert "CALL outer" not in result.stdout
    assert "CALL inner" not in result.stdout


def test_bottrace_max_depth_3():
    """Test --max-depth 3 includes one more level."""
    call_script = EXAMPLES_DIR / "calls.py"
    # With max-depth 3, we should see <module>, main, outer, but not inner
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(call_script), "--calls", "--max-depth", "3"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "CALL outer" in result.stdout
    assert "RETURN outer" in result.stdout
    # Should NOT see inner
    assert "CALL inner" not in result.stdout


def test_bottrace_exclude_filter():
    """Test --exclude filters out specified paths."""
    filter_script = EXAMPLES_DIR / "filter_test.py"
    subdir_path = str(EXAMPLES_DIR / "subdir")
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(filter_script), "--calls", "--exclude", subdir_path],
        capture_output=True,
        text=True,
    )
    # filter_test.py calls helper_func from subdir/helper.py
    # With --exclude subdir, helper_func should not appear
    assert "CALL main_func" in result.stdout
    assert "helper_func" not in result.stdout


def test_bottrace_include_filter():
    """Test --include adds additional paths to trace."""
    filter_script = EXAMPLES_DIR / "filter_test.py"
    subdir_path = str(EXAMPLES_DIR / "subdir")
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", str(filter_script), "--calls", "--include", subdir_path],
        capture_output=True,
        text=True,
    )
    # With --include subdir, helper_func should appear
    assert "CALL main_func" in result.stdout
    assert "helper_func" in result.stdout


def test_bottrace_run_call_counts_limit(tmp_path):
    """Test --call-counts with custom limit."""
    # Create a script with 15 functions
    script_content = """
def f1(): pass
def f2(): pass
def f3(): pass
def f4(): pass
def f5(): pass
def f6(): pass
def f7(): pass
def f8(): pass
def f9(): pass
def f10(): pass
def f11(): pass
def f12(): pass
def f13(): pass
def f14(): pass
def f15(): pass

def main():
    f1(); f2(); f3(); f4(); f5()
    f6(); f7(); f8(); f9(); f10()
    f11(); f12(); f13(); f14(); f15()

if __name__ == "__main__":
    main()
"""
    script_file = tmp_path / "many_funcs.py"
    script_file.write_text(script_content)

    # Test limit 5
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script_file),
            "--call-counts",
            "5",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Call Counts (Top 5):" in result.stdout

    # Test limit 20
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            str(script_file),
            "--call-counts",
            "20",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Call Counts (Top 20):" in result.stdout


def test_bottrace_double_dash_separator(tmp_path):
    """Test -- separator passes args to script, not bottrace."""
    # Create a script that prints its args
    script_content = """
import sys
print(f"args={sys.argv[1:]}")
"""
    script_file = tmp_path / "print_args.py"
    script_file.write_text(script_content)

    # Without separator, --calls would be consumed by bottrace (normal behavior)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "bottrace",
            "run",
            "--calls",
            "--",
            str(script_file),
            "--windowed",
            "--other",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    # Args after -- should be passed to script
    assert "--windowed" in result.stdout
    assert "--other" in result.stdout
    # --calls should have been consumed by bottrace (we should see CALL traces)
    assert "CALL <module>" in result.stdout


def test_bottrace_default_timeout_in_help():
    """Test that --help shows the default timeout value."""
    import os
    import re
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parent.parent / "src")
    result = subprocess.run(
        [sys.executable, "-m", "bottrace", "run", "--help"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0
    assert "default: 60" in result.stdout
    # Check for "0 for unlimited" (may be split across lines with extra spaces)
    normalized = re.sub(r'\s+', ' ', result.stdout)
    assert "0 for unlimited" in normalized


def test_bottrace_timeout_zero_means_unlimited(tmp_path):
    """Test that --timeout 0 means no timeout (unlimited)."""
    from bottrace.cli import _extract_run_flags

    # --timeout 0 should set flags.timeout to 0 (which becomes None in main)
    flags, _ = _extract_run_flags(["--timeout", "0", "script.py"])
    assert flags.timeout == 0


def test_bottrace_default_timeout_applied():
    """Test that default timeout of 60s is applied when not specified."""
    from bottrace.cli import _extract_run_flags, DEFAULT_TIMEOUT

    # No timeout specified -> should get default
    flags, _ = _extract_run_flags(["script.py"])
    assert flags.timeout == DEFAULT_TIMEOUT
    assert flags.timeout == 60


def test_bottrace_explicit_timeout_overrides_default():
    """Test that explicit --timeout overrides the default."""
    from bottrace.cli import _extract_run_flags

    # Explicit timeout should override default
    flags, _ = _extract_run_flags(["--timeout", "120", "script.py"])
    assert flags.timeout == 120
