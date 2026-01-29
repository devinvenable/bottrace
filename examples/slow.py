#!/usr/bin/env python3
"""Example script for testing timeout functionality."""

import time


def slow_loop():
    """A slow loop that never terminates."""
    while True:
        time.sleep(0.1)


def main():
    """Main entry point."""
    slow_loop()


if __name__ == "__main__":
    main()
