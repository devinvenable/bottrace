#!/usr/bin/env python3
"""Example script for testing include/exclude filters."""

import sys
from pathlib import Path

# Add examples dir to path so subdir.helper can be imported
sys.path.insert(0, str(Path(__file__).parent))

from subdir.helper import helper_func


def main_func() -> int:
    """Main function that calls helper."""
    return helper_func()


if __name__ == "__main__":
    raise SystemExit(main_func())
