"""The decisions that need no solver: operations, values, missing data, conflicts and capacity."""

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2]
KIT = SRC.parent / "challenge"  # the starter kit
sys.path.insert(0, str(SRC))

import chainex  # noqa: E402,F401
from chainex import validator  # noqa: E402
from chainex.catalog import Catalog  # noqa: E402
from chainex.schema import Interpretation, OrderMultiple, ProductFilter, Rule, StockMaxOnArrival, StockMin, Threshold, Where  # noqa: E402
from chainex.tests.oracle import SPECIAL  # noqa: E402

DB = str(KIT / "data" / "db.sqlite")


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(DB)


def snack_rule(rule_id="R1"):
    return Rule(id=rule_id, constraints=[StockMin(where=Where(product_categories=["Snacks"]), level=Threshold(value=45, unit="days"))])


def run(catalog, active, interpretation):
    previous = validator.Previous(active, [], {"cost": 0, "parts": {}, "lost_sales": 0})
    return validator.evaluate(DB, catalog, active, interpretation, "R9", previous, solve_time=1)


def test_a_missing_country_is_a_data_gap_before_any_planning(catalog):
    outcome = run(catalog, [], SPECIAL["ex-11", 0])  # "45 days for products from Thailand, 20 for all others"
    assert outcome.type == "data_gap"
    assert "Mekoralis Trading" in outcome.text


def test_a_stock_maximum_below_an_active_minimum_is_a_question_that_names_both(catalog):
    outcome = run(catalog, [snack_rule()], SPECIAL["ex-12", 1])  # "never more than 30 days of any product"
    assert outcome.type == "question"
    assert "45" in outcome.text and "Snacks" in outcome.text and "R1" in outcome.text


def test_a_minimum_that_does_not_fit_the_warehouse_is_declined(catalog):
    outcome = run(catalog, [], SPECIAL["ex-13", 0])  # "90 days of safety stock for every product"
    assert outcome.type == "decline"
    assert "capacity" in outcome.text or "holds" in outcome.text


def test_the_same_rule_with_a_possible_level_is_not_declined_by_the_static_checks(catalog):
    # 25 days fits; the static checks must let it through (the solver decides the rest).
    interpretation = Interpretation(decision="proposal", rule=Rule(constraints=[StockMin(where=Where(), level=Threshold(value=25, unit="days"))]))
    data, _ = validator.apply_data_changes(catalog, [])
    assert validator.static_conflicts(catalog, data, [Rule(id="R9", constraints=interpretation.rule.constraints)]) == []


def test_replace_and_remove_need_a_known_rule(catalog):
    for operation in ("replace", "remove"):
        outcome = run(catalog, [snack_rule()], Interpretation(decision="proposal", operation=operation, target_rule_ids=["R7"], rule=snack_rule()))
        assert outcome.type == "question" and "R1" in outcome.text


def test_an_impossible_value_is_asked_about(catalog):
    rule = Rule(constraints=[OrderMultiple(where=Where(supplier_ids=[4]), multiple=0)])
    outcome = run(catalog, [], Interpretation(decision="proposal", rule=rule))
    assert outcome.type == "question" and "multiple" in outcome.text


def test_an_unknown_product_group_is_asked_about(catalog):
    rule = Rule(constraints=[StockMin(where=Where(product_categories=["Furniture"]), level=Threshold(value=10, unit="days"))])
    outcome = run(catalog, [], Interpretation(decision="proposal", rule=rule))
    assert outcome.type == "question" and "Furniture" in outcome.text


def test_a_decision_of_the_ai_step_other_than_proposal_is_passed_on(catalog):
    outcome = run(catalog, [], Interpretation(decision="decline", reply="I cannot send emails."))
    assert (outcome.type, outcome.text) == ("decline", "I cannot send emails.")


def test_shelf_life_filter_reports_the_wrong_shelf_life(catalog):
    rule = Rule(constraints=[StockMaxOnArrival(where=Where(product_shelf_life_days_max=300), level=Threshold(value=20, unit="days"))])
    outcome = run(catalog, [], Interpretation(decision="proposal", rule=rule))
    assert outcome.type == "data_gap" and "Kitchen Roll" in outcome.text


def test_both_rules_in_words(catalog):
    from chainex import explain

    text = explain.describe_rule(snack_rule(), catalog)
    assert "Snacks" in text and "45 days of stock" in text and "end of each week" in text
