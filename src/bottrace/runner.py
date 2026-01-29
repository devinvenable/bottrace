"""Script runner for bottrace."""

import runpy
import sys
from pathlib import Path


def run_script(script_path: str, script_args: list[str] | None = None) -> int:
    """
    Run a Python script with the given arguments.

    Args:
        script_path: Path to the Python script to execute.
        script_args: Optional list of arguments to pass to the script.

    Returns:
        Exit code from the script (0 on success, 1 on error).
    """
    script_args = script_args or []

    path = Path(script_path)
    if not path.exists():
        print(f"bottrace: error: script not found: {script_path}", file=sys.stderr)
        return 1

    if not path.is_file():
        print(f"bottrace: error: not a file: {script_path}", file=sys.stderr)
        return 1

    # Set up sys.argv for the target script
    # sys.argv[0] should be the script path, followed by its arguments
    original_argv = sys.argv.copy()
    sys.argv = [str(path.resolve())] + script_args

    try:
        # Run the script using runpy, which handles __name__ == "__main__" correctly
        runpy.run_path(str(path), run_name="__main__")
        return 0
    except SystemExit as e:
        # Script called sys.exit() - propagate the exit code
        if e.code is None:
            return 0
        if isinstance(e.code, int):
            return e.code
        # Non-integer exit code (e.g., string message)
        print(e.code, file=sys.stderr)
        return 1
    except Exception as e:
        # Uncaught exception in the script
        print(f"bottrace: error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    finally:
        sys.argv = original_argv
