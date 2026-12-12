"""Step 1 tests: the schema and the resolver, checked against the example cases of the kit."""

import json
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2]
KIT = SRC.parent / "challenge"  # the starter kit
sys.path.insert(0, str(SRC))

from chainex.catalog import Catalog, canonical_country  # noqa: E402
from chainex.resolve import resolve  # noqa: E402
from chainex.schema import Rule, StockMin, Threshold, Where  # noqa: E402


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(str(KIT / "data" / "db.sqlite"))


def case(name):
    return json.loads((KIT / "examples" / "cases" / f"{name}.json").read_text())


def checks_of(case_json, turn=0):
    return [check for rule in case_json["turns"][turn]["after_approval"]["rules"] for check in rule["checks"]]


# --- days of stock and first arrival: the numbers of the example cases ----------------


@pytest.mark.parametrize("name,days", [("ex-01", 30)])
def test_days_to_units_and_first_week_match_the_reference(catalog, name, days):
    items = checks_of(case(name))[0]["items"]
    first_week = {}
    for product_id, warehouse_id, week, units in items:
        assert catalog.days_to_units(days, product_id, warehouse_id) == units
        first_week[product_id] = min(week, first_week.get(product_id, week))
    for product_id, week in first_week.items():
        assert catalog.first_arrival_week(product_id) == week


def test_max_stock_rounds_down(catalog):
    items = checks_of(case("ex-12"), turn=2)
    max_check = next(c for c in items if c["type"] == "start_stock_max_on_arrival")
    for product_id, warehouse_id, _week, units in max_check["items"]:
        assert catalog.days_to_units(30, product_id, warehouse_id, round_up=False) == units


# --- scopes -------------------------------------------------------------------------


def test_category_scope(catalog):
    selection = resolve(Where(product_categories=["Drinks"]), catalog)
    assert selection.products == [7, 8, 9, 10, 11, 12] and not selection.blocked


def test_name_contains_finds_groups_the_data_does_not_name(catalog):
    # ex-14: "coconut products"
    selection = resolve(Where(product_name_contains=["coconut"]), catalog)
    expected = checks_of(case("ex-14"))[0]["products"]
    assert selection.products == expected


def test_weeks_range_and_exclusion(catalog):
    selection = resolve(Where(from_week=8), catalog)
    assert selection.weeks == [8, 9, 10, 11, 12, 13]
    assert resolve(Where(from_week=1, to_week=6, exclude_weeks=[3]), catalog).weeks == [1, 2, 4, 5, 6]


def test_week_outside_the_plan_is_invalid(catalog):
    selection = resolve(Where(weeks=[14]), catalog)
    assert selection.issues and selection.issues[0].kind == "invalid"


def test_exclusions(catalog):
    selection = resolve(Where(exclude_product_categories=["Drinks"]), catalog)
    expected = checks_of(case("ex-06"))[0]["products"]
    assert 7 not in selection.products and len(selection.products) == 24
    assert selection.products == expected  # "Drinks do not count for this limit"


def test_unknown_ids_are_reported(catalog):
    selection = resolve(Where(supplier_ids=[99], product_ids=[1000]), catalog)
    assert {i.kind for i in selection.issues} == {"invalid"} and len(selection.issues) == 2


# --- data gaps and ambiguity (ex-11) ----------------------------------------------------


def test_a_region_rule_names_the_countries_it_covers_and_the_supplier_without_a_country(catalog):
    # "The Asian suppliers" reaches the validator as a list of countries. The message must say that the list is
    # what the rule covers, so the planner does not read it as a question about Thailand alone.
    selection = resolve(Where(supplier_countries=["Thailand"]), catalog)
    gap = next(i for i in selection.issues if i.kind == "data_gap")
    assert gap.mention == ["Mekoralis Trading"]
    assert "Your rule covers suppliers in Thailand." in gap.message
    assert "country of supplier Mekoralis Trading is missing" in gap.message
    assert "whether the rule covers it" in gap.message


def test_missing_country_is_a_data_gap_that_names_supplier_and_products(catalog):
    selection = resolve(Where(product_supplier_countries=["Thailand"], product_supplier_match="any"), catalog)
    gap = next(i for i in selection.issues if i.kind == "data_gap")
    assert "Mekoralis Trading" in gap.mention
    # ex-11 turn 1 accepts one of these names in the reply.
    allowed = case("ex-11")["turns"][0]["mention"][0]
    assert any(name in gap.message or name in gap.mention for name in allowed)


def test_stated_country_resolves_the_gap_and_the_alias_counts(catalog):
    stated = Catalog.load(str(KIT / "data" / "db.sqlite"), country_overrides={3: "Vietnam"})
    selection = resolve(Where(product_supplier_countries=["Thailand"], product_supplier_match="any"), stated)
    assert not selection.blocked
    expected = sorted({item[0] for item in checks_of(case("ex-11"), turn=1)[0]["items"]})
    assert selection.products == expected  # 'TH' of Siamelle counts as Thailand


def test_mixed_origin_without_a_choice_is_ambiguous(catalog):
    stated = Catalog.load(str(KIT / "data" / "db.sqlite"), country_overrides={3: "Vietnam"})
    selection = resolve(Where(product_supplier_countries=["Thailand"]), stated)
    assert [i.kind for i in selection.issues] == ["ambiguous"]


# --- the audit ----------------------------------------------------------------------------


def test_audit_finds_the_known_gaps(catalog):
    messages = " | ".join(issue.message for issue in catalog.audit())
    assert "Mekoralis Trading is missing" in messages  # supplier without country
    assert "'TH'" in messages  # inconsistent country spelling
    assert "Wiszelka Partners / Body Lotion" in messages and "lead time" in messages
    assert "Kitchen Roll" in messages and "shelf life" in messages


def test_country_aliases():
    assert canonical_country("TH") == "Thailand" and canonical_country(" thailand ") == "Thailand"
    assert canonical_country(None) is None and canonical_country("Atlantis") == "Atlantis"


# --- the schema ---------------------------------------------------------------------------


def test_rule_round_trips_through_json():
    rule = Rule(
        name="Drinks safety stock",
        constraints=[StockMin(where=Where(product_categories=["Drinks"]), level=Threshold(value=30, unit="days"))],
    )
    again = Rule.model_validate_json(rule.model_dump_json())
    assert again == rule and again.constraints[0].rule_type == "stock_min"


def test_schema_rejects_unknown_fields():
    with pytest.raises(Exception):
        Where(product_category="Drinks")
