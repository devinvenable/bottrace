#!/usr/bin/env python3
"""Example script for call tracing."""


def inner() -> int:
    """Return a constant value."""
    return 0


def outer() -> int:
    """Call inner and return its value."""
    return inner()


def main() -> int:
    """Main entry point."""
    return outer()


if __name__ == "__main__":
    raise SystemExit(main())
