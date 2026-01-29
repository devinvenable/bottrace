#!/usr/bin/env python3
"""Example script that blocks SIGALRM (simulating pygame/SDL/OpenGL behavior).

This demonstrates the problem that the watchdog timeout fix solves:
- SDL/pygame/OpenGL often install their own signal handlers
- This can block/override SIGALRM, causing signal.alarm() timeouts to fail
- The watchdog thread approach works regardless of signal handler state
"""

import signal
import time


def block_alarm_signal():
    """Block SIGALRM by installing a no-op handler (like SDL does)."""
    # This simulates what pygame/SDL does - it installs its own SIGALRM handler
    # which effectively prevents signal.alarm() from working
    signal.signal(signal.SIGALRM, signal.SIG_IGN)


def infinite_loop():
    """A loop that never terminates."""
    while True:
        time.sleep(0.1)


def main():
    """Main entry point."""
    # Block SIGALRM to simulate pygame/SDL behavior
    block_alarm_signal()
    # Now enter infinite loop - old signal.alarm() would never terminate this
    infinite_loop()


if __name__ == "__main__":
    main()
