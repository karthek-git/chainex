"""Calculate the plan without rules and cache it (run at image build time).

    python -m chainex.precompute [--db data/db.sqlite]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chainex.catalog import Catalog  # noqa: E402
from chainex.session import basic_plan_orders  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(Path(__file__).resolve().parents[2] / "challenge" / "data" / "db.sqlite"))
    arguments = parser.parse_args()
    orders = basic_plan_orders(arguments.db, Catalog.load(arguments.db))
    print(f"Basic plan cached: {len(orders)} order lines.")
