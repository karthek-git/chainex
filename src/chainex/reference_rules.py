"""The rules of the example cases, written in the rule schema by hand.

They answer one question: can the schema and the solver adapter express and
solve every rule of the examples? Interpreting the planner's words is the job
of the AI step; here the words are already turned into data. After each turn of
a case, ``RULES[case][turn]`` is the list of active rules.
"""

from __future__ import annotations

from .schema import (
    Aggregate, CapacityChange, OrderLineMax, OrderMultiple, Rule, StockMaxOnArrival, StockMin, SupplierCountryChange, Threshold, Where,
)

HAMBURG, MUNICH = 1, 2
LOTAVANA, BRENKHOF, MEKORALIS, SIAMELLE, WISZELKA, CASTORELLA = 1, 2, 3, 4, 5, 6
JASMINE_RICE, RED_CURRY, GINGER_SHOT, OAT_DRINK, OLIVE_OIL, TOOTHPASTE = 13, 15, 8, 10, 17, 23


def days(value: float) -> Threshold:
    return Threshold(value=value, unit="days")


def units(value: float) -> Threshold:
    return Threshold(value=value, unit="units")


def safety(rule_id: str, where: Where, level: Threshold) -> Rule:
    return Rule(id=rule_id, name=rule_id, constraints=[StockMin(where=where, level=level)])


def closed(rule_id: str, supplier: int, weeks: list[int]) -> Rule:
    return Rule(id=rule_id, name=rule_id, constraints=[OrderLineMax(where=Where(supplier_ids=[supplier], weeks=weeks), max_units=0)])


def only_in_weeks(rule_id: str, supplier: int, allowed: list[int], below_days: float | None = None) -> Rule:
    forbidden = [week for week in range(1, 14) if week not in allowed]
    unless = days(below_days) if below_days is not None else None
    return Rule(id=rule_id, name=rule_id, constraints=[
        OrderLineMax(where=Where(supplier_ids=[supplier], weeks=forbidden), max_units=0, unless_start_stock_below=unless),
    ])


THAI = Where(product_supplier_countries=["Thailand"], product_supplier_match="any")

_ex16_t1 = safety("R1", Where(product_ids=[JASMINE_RICE, RED_CURRY]), days(20))
_ex16_closure = closed("R2", SIAMELLE, [3, 4, 5])
_ex16_multiple = Rule(id="R3", name="R3", constraints=[OrderMultiple(where=Where(supplier_ids=[WISZELKA]), multiple=100)])
_ex16_budget = Rule(id="R4", name="R4", constraints=[Aggregate(
    where=Where(from_week=1, to_week=6, exclude_product_categories=["Personal Care"]), measure="spend", op="<=", value=110000)])
_ex16_hamburg = safety("R5", Where(product_ids=[JASMINE_RICE, RED_CURRY], warehouse_ids=[HAMBURG]), days(30))
_ex16_castorella = only_in_weeks("R6", CASTORELLA, [1, 3, 5, 7, 9, 11], below_days=5)
_ex16_household = Rule(id="R7", name="R7", constraints=[StockMaxOnArrival(where=Where(product_categories=["Household"]), level=days(28))])
_ex16_lotavana = Rule(id="R8", name="R8", constraints=[Aggregate(
    where=Where(supplier_ids=[LOTAVANA], product_categories=["Pantry"]), measure="quantity", op="<=", value=5000)])
_ex16_ginger = safety("R10", Where(product_ids=[GINGER_SHOT], warehouse_ids=[MUNICH]), units(300))

# RULES[case id] = [rules after turn 1, rules after turn 2, ...]
RULES: dict[str, list[list[Rule]]] = {
    "ex-01": [[safety("R1", Where(product_categories=["Drinks"]), days(30))]],
    "ex-02": [[closed("R1", WISZELKA, [4, 5, 6])]],
    "ex-03": [[safety("R1", Where(product_ids=[OLIVE_OIL]), units(500))]],
    "ex-04": [[only_in_weeks("R1", BRENKHOF, [1, 3, 5, 7, 9, 11, 13], below_days=10)]],
    "ex-05": [
        [safety("R1", Where(product_categories=["Snacks"], warehouse_ids=[HAMBURG]), days(25)),
         safety("R2", Where(product_categories=["Snacks"], warehouse_ids=[MUNICH]), days(15))],
        [safety("R1", Where(product_categories=["Snacks"], warehouse_ids=[HAMBURG]), days(25)),
         safety("R2", Where(product_categories=["Snacks"], warehouse_ids=[MUNICH]), days(15)),
         safety("R3", Where(product_categories=["Snacks"], from_week=8), days(35))],
    ],
    "ex-06": [[Rule(id="R1", name="R1", constraints=[Aggregate(
        where=Where(from_week=1, to_week=4, exclude_product_categories=["Drinks"]), measure="spend", op="<=", value=90000)])]],
    "ex-07": [[closed("R1", CASTORELLA, [2, 3, 4])], [closed("R1", CASTORELLA, [6, 7, 8])], []],
    "ex-08": [[closed("R1", BRENKHOF, [4, 5])]],
    "ex-09": [[safety("R1", Where(product_categories=["Pantry"]), days(28))]],
    "ex-10": [[Rule(id="R1", name="R1", constraints=[OrderMultiple(where=Where(supplier_ids=[SIAMELLE]), multiple=600)])]],
    "ex-11": [[], [
        # The planner states the missing country in the same message.
        Rule(id="D1", name="Mekoralis Trading is in Vietnam", data_changes=[SupplierCountryChange(supplier_id=MEKORALIS, country="Vietnam")]),
        safety("R1", THAI, days(45)), safety("R2", Where(exclude_products_like=THAI), days(20)),
    ]],
    "ex-12": [
        [safety("R1", Where(product_categories=["Snacks"]), days(45))],
        [safety("R1", Where(product_categories=["Snacks"]), days(45))],
        [safety("R1", Where(product_categories=["Snacks"]), days(45)),
         Rule(id="R2", name="R2", constraints=[StockMaxOnArrival(where=Where(exclude_product_categories=["Snacks"]), level=days(30))])],
    ],
    "ex-13": [[], [safety("R1", Where(), days(25))]],
    "ex-14": [[Rule(id="R1", name="R1", constraints=[Aggregate(
        where=Where(supplier_ids=[LOTAVANA], product_name_contains=["coconut"]), measure="quantity", op="<=", value=3000)])]],
    "ex-15": [[Rule(id="R1", name="R1", data_changes=[CapacityChange(where=Where(warehouse_ids=[HAMBURG], from_week=7, to_week=10), mode="multiply", value=0.4)])]],
    "ex-16": [
        [_ex16_t1],
        [_ex16_t1, _ex16_closure],
        [_ex16_t1, _ex16_closure, _ex16_multiple],
        [_ex16_t1, _ex16_closure, _ex16_multiple, _ex16_budget],
        [_ex16_closure, _ex16_multiple, _ex16_budget, _ex16_hamburg],
        [_ex16_closure, _ex16_multiple, _ex16_budget, _ex16_hamburg, _ex16_castorella],
        [_ex16_closure, _ex16_multiple, _ex16_budget, _ex16_hamburg, _ex16_castorella, _ex16_household],
        [_ex16_closure, _ex16_multiple, _ex16_budget, _ex16_hamburg, _ex16_castorella, _ex16_household, _ex16_lotavana],
        [_ex16_multiple, _ex16_budget, _ex16_hamburg, _ex16_castorella, _ex16_household, _ex16_lotavana],
        [_ex16_multiple, _ex16_budget, _ex16_hamburg, _ex16_castorella, _ex16_household, _ex16_lotavana, _ex16_ginger],
    ],
    "ex-17": [[
        safety("R1", Where(product_ids=[OAT_DRINK], warehouse_ids=[HAMBURG]), units(600)),
        safety("R2", Where(product_ids=[OAT_DRINK], warehouse_ids=[MUNICH]), units(400)),
        safety("R3", Where(product_ids=[TOOTHPASTE], warehouse_ids=[MUNICH]), units(250)),
    ]],
}
