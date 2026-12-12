"""A stand-in for the AI step, for tests only.

It knows the example messages and returns the interpretation that a correct AI
step should return. With it, everything *after* the AI step (validation,
planning, approval, explanations, the HTTP interface) can be tested with the
kit's own test script and without an API key. It is not used by the service.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]
KIT = SRC.parent / "challenge"  # the starter kit
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import chainex  # noqa: E402,F401
from chainex.interpreter import Request  # noqa: E402
from chainex.reference_rules import RULES  # noqa: E402
from chainex.schema import Interpretation, ProductFilter, Rule, StockMaxOnArrival, StockMin, Threshold, Where  # noqa: E402

THAI_COUNTRY = ["Thailand"]

# Turns where a correct AI step returns a proposal that the validator must reject or question.
SPECIAL = {
    ("ex-11", 0): Interpretation(decision="proposal", rule=Rule(constraints=[
        StockMin(where=Where(product_supplier_countries=THAI_COUNTRY), level=Threshold(value=45, unit="days")),
        StockMin(where=Where(exclude_products_like=ProductFilter(product_supplier_countries=THAI_COUNTRY)), level=Threshold(value=20, unit="days")),
    ])),
    ("ex-12", 1): Interpretation(decision="proposal", rule=Rule(constraints=[
        StockMaxOnArrival(where=Where(), level=Threshold(value=30, unit="days")),
    ])),
    ("ex-13", 0): Interpretation(decision="proposal", rule=Rule(constraints=[
        StockMin(where=Where(), level=Threshold(value=90, unit="days")),
    ])),
}


def _merge(rules: list[Rule]) -> Rule:
    return Rule(
        name=" + ".join(r.name for r in rules),
        constraints=[c for r in rules for c in r.constraints],
        data_changes=[c for r in rules for c in r.data_changes],
    )


def build_table() -> dict[str, Interpretation]:
    table: dict[str, Interpretation] = {}
    for path in sorted((KIT / "examples" / "cases").glob("*.json")):
        case = json.loads(path.read_text())
        case_id = case["id"]
        states = RULES[case_id]
        previous: list[Rule] = []
        session_id: dict[str, str] = {}  # reference rule id -> id that the session gives it
        counter = 1
        for index, turn in enumerate(case["turns"]):
            if (case_id, index) in SPECIAL:
                table[turn["say"]] = SPECIAL[case_id, index]
                continue
            current = states[index]
            before = {r.id: r for r in previous}
            after = {r.id: r for r in current}
            added = [r for i, r in after.items() if i not in before]
            removed = [i for i in before if i not in after]
            changed = [i for i in after if i in before and after[i] != before[i]]
            if removed and added and len(removed) == 1 and len(added) == 1:  # replace
                target = session_id[removed[0]]
                table[turn["say"]] = Interpretation(decision="proposal", operation="replace", target_rule_ids=[target], rule=_merge(added))
                session_id[added[0].id] = target
            elif changed:  # same id, new content: replace
                target = session_id[changed[0]]
                table[turn["say"]] = Interpretation(decision="proposal", operation="replace", target_rule_ids=[target], rule=_merge([after[changed[0]]]))
            elif removed:
                table[turn["say"]] = Interpretation(decision="proposal", operation="remove", target_rule_ids=[session_id[i] for i in removed])
            elif added:
                table[turn["say"]] = Interpretation(decision="proposal", operation="add", rule=_merge(added))
                for rule in added:
                    session_id[rule.id] = f"R{counter}"
                counter += 1
            previous = current
    return table


class OracleInterpreter:
    def __init__(self):
        self.table = build_table()

    def interpret(self, request: Request) -> Interpretation:
        found = self.table.get(request.text)
        if found is None:
            return Interpretation(decision="decline", reply="The oracle does not know this message.")
        return found
