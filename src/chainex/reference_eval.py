"""Solve the rules of the example cases and judge the plans with the kit's checker.

    python -m chainex.reference_eval            # all cases
    python -m chainex.reference_eval ex-01 ex-14 --time 20

For each turn that expects a proposal it prints whether the plan obeys the
basic constraints and every reference rule, and how far its cost is above the
reference cost of the case.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

KIT = Path(__file__).resolve().parents[2] / "challenge"  # the starter kit
SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import checker  # noqa: E402

from chainex.engine import solve_rules  # noqa: E402
from chainex.reference_rules import RULES  # noqa: E402

DB = str(KIT / "data" / "db.sqlite")


def evaluate_turn(case_id: str, turn_index: int, deterministic_time: float = 60.0) -> dict | None:
    case = json.loads((KIT / "examples" / "cases" / f"{case_id}.json").read_text())
    approval = case["turns"][turn_index].get("after_approval")
    if not approval:
        return None
    started = time.time()
    result = solve_rules(DB, RULES[case_id][turn_index], deterministic_time=deterministic_time)
    elapsed = time.time() - started
    if not result.ok:
        return {"case": case_id, "turn": turn_index + 1, "status": result.status, "seconds": elapsed}
    data = checker.load_data(DB)
    reference = checker.check_plan(data, result.orders, approval["rules"], approval.get("data_changes"))
    ours = checker.check_plan(data, result.orders, result.checks, result.data_changes)
    over = (reference["cost"] / approval["reference_cost"] - 1) if approval.get("reference_cost") else None
    return {
        "case": case_id, "turn": turn_index + 1, "status": result.status, "seconds": elapsed,
        "valid": reference["valid"], "rules_obeyed": reference["all_rules_obeyed"], "own_checks_obeyed": ours["all_rules_obeyed"],
        "cost": reference["cost"], "reference_cost": approval.get("reference_cost"), "over_reference": over,
        "violations": [v for r in reference["rules"].values() for v in r["violations"]][:3] + reference["basic_violations"][:3],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*", help="case ids; default: all")
    parser.add_argument("--time", type=float, default=60.0, help="solver limit in deterministic time")
    arguments = parser.parse_args()
    for case_id in arguments.cases or sorted(RULES):
        for turn_index in range(len(RULES[case_id])):
            row = evaluate_turn(case_id, turn_index, arguments.time)
            if row is None:
                continue
            if "valid" not in row:
                print(f"{case_id} turn {row['turn']}: NO PLAN ({row['status']}) after {row['seconds']:.0f} s", flush=True)
                continue
            over = f"{row['over_reference']:+.2%}" if row["over_reference"] is not None else "n/a"
            ok = row["valid"] and row["rules_obeyed"]
            print(
                f"{case_id} turn {row['turn']}: {'OK ' if ok else 'FAIL'} {row['status']:8} cost {row['cost']:>10,.0f} "
                f"vs ref {row['reference_cost'] or 0:>10,.0f} ({over}) own checks {'ok' if row['own_checks_obeyed'] else 'DIFFER'} "
                f"{row['seconds']:.0f} s {row['violations'] if not ok else ''}", flush=True,
            )


if __name__ == "__main__":
    main()
