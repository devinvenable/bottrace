#!/usr/bin/env python3
"""Example script for testing max-events functionality."""


def inner():
    """Do nothing."""
    pass


def outer():
    """Call inner many times."""
    for _ in range(100):
        inner()


def main():
    """Main entry point."""
    outer()


if __name__ == "__main__":
    main()
