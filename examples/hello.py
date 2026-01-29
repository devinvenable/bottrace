#!/usr/bin/env python3
"""Example script for testing bottrace run command."""

import argparse
import sys


def greet(name: str) -> str:
    """Return a greeting message."""
    return f"Hello, {name}!"


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(description="A simple greeting script")
    parser.add_argument(
        "--name",
        default="world",
        help="Name to greet (default: world)",
    )
    parser.add_argument(
        "--exit-code",
        type=int,
        default=0,
        help="Exit code to return (default: 0)",
    )
    args = parser.parse_args()

    print(greet(args.name))
    return args.exit_code


if __name__ == "__main__":
    sys.exit(main())
