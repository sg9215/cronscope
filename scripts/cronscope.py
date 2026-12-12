#!/usr/bin/env python3
"""CronScope entry point: python3 scripts/cronscope.py <command> ..."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cronscope.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
