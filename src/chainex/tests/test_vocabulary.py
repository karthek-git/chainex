"""The rule types that the bonus tracks need: caps per week and month, new supplier lanes, stock value and cost caps.

Every plan is verified with the kit's own checker, in the format that ``engine.compile_checks`` writes.
"""

import json
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2]
KIT = SRC.parent / "challenge"
sys.path.insert(0, str(SRC))

import chainex  # noqa: E402,F401
import checker  # noqa: E402
from chainex import engine, validator  # noqa: E402
from chainex.catalog import Catalog  # noqa: E402
from chainex.schema import Aggregate, CostMax, LaneChange, OrderLineMax, Rule, StockValueMax, Where  # noqa: E402

DB = str(KIT / "data" / "db.sqlite")
TIME = 6.0


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(DB)


def solve(catalog, rules):
    result = engine.solve_rules(DB, rules, deterministic_time=TIME, catalog=catalog)
    assert result.ok, result.status
    assert validator.verify(DB, result) == []  # the checker agrees that every rule and the basic constraints hold
    return result


def total(result, supplier=None, product=None, weeks=None):
    return sum(
        o["Quantity"] for o in result.orders
        if (supplier is None or o["SupplierId"] == supplier) and (product is None or o["ProductId"] == product)
        and (weeks is None or o["OrderWeek"] in weeks)
    )


def test_a_cap_per_week_applies_to_every_week(catalog):
    # Castorella (6) fills Coconut Water (7). Cap: 1,500 units per week.
    rule = Rule(id="R1", constraints=[Aggregate(where=Where(supplier_ids=[6], product_ids=[7]), measure="quantity", op="<=", value=1500, per="week")])
    result = solve(catalog, [rule])
    for week in range(1, 14):
        assert total(result, 6, 7, {week}) <= 1500
    checks = result.checks[0]["checks"]
    assert len(checks) == 13 and all(c["type"] == "sum" and len(c["weeks"]) == 1 for c in checks)


def test_a_cap_per_month_groups_weeks_by_the_monday(catalog):
    # Weeks 1-4 start in January, 5-8 in February, 9-13 in March (week 1 starts on 4 January 2027).
    rule = Rule(id="R1", constraints=[Aggregate(where=Where(supplier_ids=[3], product_ids=[1]), measure="quantity", op="<=", value=2500, per="month")])
    result = solve(catalog, [rule])
    groups = [c["weeks"] for c in result.checks[0]["checks"]]
    assert groups == [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12, 13]]
    for weeks in groups:
        assert total(result, 3, 1, set(weeks)) <= 2500


def test_a_new_lane_can_be_used_and_obeys_its_terms(catalog):
    # Wiszelka (5) offers Coconut Milk (14) at a very low price, minimum 2,000, lead time 4, first order in week 3.
    rule = Rule(id="R1", constraints=[OrderLineMax(where=Where(supplier_ids=[5], product_ids=[14], to_week=2), max_units=0)],
                data_changes=[LaneChange(supplier_id=5, product_id=14, price=0.5, lead_time_weeks=4, min_order_quantity=2000)])
    result = solve(catalog, [rule])
    lines = [o for o in result.orders if (o["SupplierId"], o["ProductId"]) == (5, 14)]
    assert lines, "a much cheaper new lane should be used"
    assert all(o["OrderWeek"] >= 3 and o["Quantity"] >= 2000 for o in lines)
    assert result.data_changes["lane"] == [{"supplier": 5, "product": 14, "price": 0.5, "lead_time_weeks": 4, "min_order_quantity": 2000}]


def test_a_rule_can_change_the_price_of_a_lane_that_another_rule_creates(catalog):
    new_lane = Rule(id="R1", data_changes=[LaneChange(supplier_id=3, product_id=7, price=1.58, lead_time_weeks=5, min_order_quantity=1000)])
    data, changes = __import__("chainex.changes", fromlist=["x"]).apply_data_changes(catalog, [new_lane])
    assert data.lanes[3, 7]["price"] == 1.58 and changes["lane"][0]["supplier"] == 3
    assert (3, 7) not in catalog.data.lanes  # the catalog itself is not modified


def test_a_stock_value_cap_holds_in_every_week(catalog):
    rule = Rule(id="R1", constraints=[StockValueMax(where=Where(warehouse_ids=[1]), max_euros=97_000)])
    # The plan without rules peaks at 97,005 euros in week 3 (lower caps are impossible: the weeks before are fixed by
    # stock and open orders), so this cap really changes the plan.
    basic = [o for o in json.loads((SRC / "chainex" / "cache" / "basic_plan.json").read_text())["orders"]]
    checks = engine.compile_checks(catalog.data, catalog, [rule])
    assert checker.check_plan(checker.load_data(DB), basic, checks, {})["rules"]["R1"]["violation_count"] > 0
    result = solve(catalog, [rule])  # solve() lets the checker verify the new plan
    assert result.checks[0]["checks"][0]["type"] == "stock_value_max"


def test_a_cost_cap_is_obeyed_or_proved_impossible(catalog):
    base = solve(catalog, [])
    generous = Rule(id="R1", constraints=[CostMax(max_euros=base.cost * 1.05)])
    result = solve(catalog, [generous])
    assert result.cost <= base.cost * 1.05 + 1
    impossible = Rule(id="R1", constraints=[CostMax(max_euros=base.lower_bound * 0.5)])
    assert engine.solve_rules(DB, [impossible], deterministic_time=TIME, catalog=catalog).status == "INFEASIBLE"


def test_the_tie_break_never_makes_a_possible_rule_impossible(catalog):
    """30 days of Pantry stock is possible. With the tie-break CP-SAT 9.15 once said INFEASIBLE for it, so the engine
    must fall back to solving without the tie-break (found by the full run of the 17 cases: 5 of them failed)."""
    from chainex.schema import StockMin, Threshold

    rule = Rule(id="R1", constraints=[StockMin(where=Where(product_categories=["Pantry"]), level=Threshold(value=28, unit="days"))])
    basic = json.loads((SRC / "chainex" / "cache" / "basic_plan.json").read_text())["orders"]
    result = engine.solve_rules(DB, [rule], deterministic_time=TIME, hint_orders=basic, catalog=catalog, stickiness=0.01)
    assert result.ok, result.status
    assert validator.verify(DB, result) == []


def test_an_impossible_cost_cap_does_not_crash_the_solver(catalog):
    """CP-SAT 9.15 aborts the whole process for this model when it has a hint and interleaved workers ('Check failed:
    heuristics.fixed_search != nullptr'). The hinted solve runs in a process of its own, so the service answers INFEASIBLE."""
    from chainex.schema import CostMax

    basic = json.loads((SRC / "chainex" / "cache" / "basic_plan.json").read_text())["orders"]
    result = engine.solve_rules(DB, [Rule(id="R1", constraints=[CostMax(max_euros=50000)])], deterministic_time=TIME, hint_orders=basic, catalog=catalog)
    assert result.status == "INFEASIBLE"
    assert not result.ok
