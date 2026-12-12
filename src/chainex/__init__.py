"""Chainex: rules in plain language become data, and data becomes a purchase plan."""

import sys
from pathlib import Path

# The checker of the starter kit is a plain module (challenge/tests/checker.py); we use it unchanged.
# The planning program is our own copy, chainex/planner.py, which adds per-week prices and capacities.
_path = str(Path(__file__).resolve().parents[2] / "challenge" / "tests")
if _path not in sys.path:
    sys.path.insert(0, _path)
