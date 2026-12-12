"""The solver adapter: active rules become constraints of the CP-SAT model.

One function per constraint rule type. Each reads only the typed rule and the
planning data, never a rule's wording, so a new rule is a new combination of
the same parts. ``compile_checks`` writes the same rules in the format of
``tests/checker.py``, so that every plan can be verified against the
definitions of the README before it is returned.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from . import planner

from . import semantics
from .catalog import Catalog, Issue
from .changes import RuleError, apply_data_changes, catalog_with_rule_data, selection_or_raise
from .schema import (
    Aggregate,
    CostMax,
    LostSalesMax,
    OrderLineMax,
    OrderMultiple,
    OrderTotalMin,
    Rule,
    StockMaxOnArrival,
    StockMin,
    StockValueMax,
    Where,
)

# Prices are multiplied by this factor to give whole numbers to the solver.
SPEND_SCALE = 10_000


# --- helpers ------------------------------------------------------------------------------


def _is_all(values: list[int], universe) -> bool:
    return set(values) == set(universe)


def _need(selection_values: list, what: str, where_text: str = "") -> None:
    if not selection_values:
        raise RuleError([Issue("invalid", f"This rule matches no {what}{where_text}.", [what])])


def _first_week_for(data: planner.Data, product_id: int, weeks: list[int]) -> list[int]:
    """The weeks of a stock rule that a new order can still affect: from the first possible arrival on."""
    first = semantics.first_arrival_week(data, product_id)
    return [] if first is None else [week for week in weeks if week >= first]


def _arrivals(model: planner.Model, data: planner.Data, product_id: int, warehouse_id: int, week: int):
    """The units of new orders that arrive at the start of a week, as an expression."""
    terms = []
    for (supplier_id, lane_product), lane in data.lanes.items():
        if lane_product != product_id:
            continue
        key = (supplier_id, product_id, warehouse_id, week - lane["lead_time_weeks"])
        if key in model.quantity:
            terms.append(model.quantity[key])
    return sum(terms) if terms else 0


def _order_lines(model: planner.Model, selection) -> list[tuple]:
    """The order lines (supplier, product, warehouse, order week) that a selection is about."""
    suppliers, products, warehouses, weeks = map(set, (selection.suppliers, selection.products, selection.warehouses, selection.weeks))
    return [key for key in sorted(model.quantity) if key[0] in suppliers and key[1] in products and key[2] in warehouses and key[3] in weeks]


def _group_active(model: planner.Model, lines: list[tuple], cache: dict) -> dict[tuple, cp_model.IntVar]:
    """For each order (supplier, warehouse, week) among ``lines``: a 0/1 variable that is 1 when any of its lines is ordered."""
    groups: dict[tuple, list[tuple]] = {}
    for key in lines:
        groups.setdefault((key[0], key[2], key[3]), []).append(key)
    result = {}
    for group, members in groups.items():
        cache_key = (group, tuple(members))
        if cache_key not in cache:
            active = model.cp_model.new_bool_var(f"active_{group}_{len(cache)}")
            for key in members:
                model.cp_model.add(model.line_ordered[key] <= active)
            model.cp_model.add(sum(model.line_ordered[key] for key in members) >= active)
            cache[cache_key] = active
        result[group] = cache[cache_key]
    return result


def _spend_terms(model, data, lines, *, round_up: bool):
    rounder = math.ceil if round_up else math.floor
    return [
        rounder(round(semantics.price_in_week(data.lanes[key[0], key[1]], key[3]) * SPEND_SCALE * 1e6) / 1e6) * model.quantity[key]
        for key in lines
    ]


# --- one function per constraint rule type -------------------------------------------------------


def _stock_min(model, data, catalog, constraint: StockMin) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    _need(selection.products, "products")
    _need(selection.warehouses, "warehouses")
    _need(selection.weeks, "weeks")
    for product_id in selection.products:
        weeks = _first_week_for(data, product_id, selection.weeks)
        for warehouse_id in selection.warehouses:
            units = semantics.level_to_units(data, constraint.level.value, constraint.level.unit, product_id, warehouse_id)
            for week in weeks:
                key = (product_id, warehouse_id, week)
                stock = model.end_stock[key] if constraint.when == "end" else model.start_stock[key]
                model.cp_model.add(stock >= units)


def _stock_max_on_arrival(model, data, catalog, constraint: StockMaxOnArrival) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    _need(selection.products, "products")
    _need(selection.warehouses, "warehouses")
    _need(selection.weeks, "weeks")
    for product_id in selection.products:
        for warehouse_id in selection.warehouses:
            units = semantics.level_to_units(data, constraint.level.value, constraint.level.unit, product_id, warehouse_id, round_up=False)
            for week in _first_week_for(data, product_id, selection.weeks):
                key = (product_id, warehouse_id, week)
                arrivals = _arrivals(model, data, *key)
                if isinstance(arrivals, int):
                    continue
                arrives = model.cp_model.new_bool_var(f"arrives_{key}")
                model.cp_model.add(arrivals >= 1).only_enforce_if(arrives)
                model.cp_model.add(arrivals == 0).only_enforce_if(arrives.Not())
                model.cp_model.add(model.start_stock[key] <= units).only_enforce_if(arrives)


def _order_line_max(model, data, catalog, constraint: OrderLineMax) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    _need(selection.weeks, "weeks")
    lines = _order_lines(model, selection)
    for key in lines:
        supplier_id, product_id, warehouse_id, week = key
        if constraint.unless_start_stock_below is None:
            model.cp_model.add(model.quantity[key] <= constraint.max_units)
            continue
        threshold = semantics.level_to_units(
            data, constraint.unless_start_stock_below.value, constraint.unless_start_stock_below.unit, product_id, warehouse_id,
        )
        low = model.cp_model.new_bool_var(f"low_stock_{key}")
        start = model.start_stock[product_id, warehouse_id, week]
        model.cp_model.add(start <= threshold - 1).only_enforce_if(low)
        model.cp_model.add(start >= threshold).only_enforce_if(low.Not())
        model.cp_model.add(model.quantity[key] <= constraint.max_units).only_enforce_if(low.Not())


def _aggregate(model, data, catalog, constraint: Aggregate, cache: dict) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    lines = _order_lines(model, selection)
    if not lines:
        if constraint.op == ">=" and constraint.value > 0 and constraint.penalty_per_unit is None:
            raise RuleError([Issue("invalid", "No order can match this rule, so the minimum cannot be reached.", [])])
        return
    # "per week" and "per month": the same limit applies to each group of weeks on its own.
    for weeks in semantics.period_groups(data, selection.weeks, constraint.per):
        members = [key for key in lines if key[3] in weeks]
        if members:
            _aggregate_lines(model, data, constraint, members, cache)


def _aggregate_lines(model, data, constraint: Aggregate, lines: list[tuple], cache: dict) -> None:
    if constraint.measure == "quantity":
        total, scale = sum(model.quantity[key] for key in lines), 1
        limit = constraint.value
    elif constraint.measure == "spend":
        round_up = constraint.op == "<="  # stay on the safe side of the limit
        total, scale = sum(_spend_terms(model, data, lines, round_up=round_up)), SPEND_SCALE
        limit = constraint.value
    else:
        groups = _group_active(model, lines, cache)
        total, scale = sum(groups.values()), 1
        limit = constraint.value
    scaled_limit = limit * scale
    bound = math.floor(scaled_limit + 1e-6) if constraint.op == "<=" else math.ceil(scaled_limit - 1e-6)
    if constraint.penalty_per_unit is None:
        model.cp_model.add(total <= bound if constraint.op == "<=" else total >= bound)
        return
    # A soft limit: the amount over it, in whole units of the measure, costs the penalty.
    gap = model.cp_model.new_int_var(0, 10**9, f"gap_{len(model.cost_terms)}")
    if constraint.op == "<=":
        model.cp_model.add(gap * scale >= total - bound)
    else:
        model.cp_model.add(gap * scale >= bound - total)
    model.cost_terms.append(round(constraint.penalty_per_unit * planner.MONEY_SCALE) * gap)


def _order_multiple(model, data, catalog, constraint: OrderMultiple) -> None:
    if constraint.multiple < 1:
        raise RuleError([Issue("invalid", f"A multiple of {constraint.multiple} units is not possible.", [str(constraint.multiple)])])
    selection = selection_or_raise(constraint.where, catalog)
    for key in _order_lines(model, selection):
        factor = model.cp_model.new_int_var(0, 10**9 // constraint.multiple, f"multiple_{key}")
        model.cp_model.add(model.quantity[key] == constraint.multiple * factor)


def _order_total_min(model, data, catalog, constraint: OrderTotalMin, cache: dict) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    lines = _order_lines(model, selection)
    groups = _group_active(model, lines, cache)
    for group, active in groups.items():
        members = [key for key in lines if (key[0], key[2], key[3]) == group]
        model.cp_model.add(sum(model.quantity[key] for key in members) >= constraint.min_units * active)


def _lost_sales_max(model, data, catalog, constraint: LostSalesMax) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    keys = [(p, w, week) for p in selection.products for w in selection.warehouses for week in selection.weeks]
    model.cp_model.add(sum(model.lost_sales[key] for key in keys) <= constraint.max_units)


def stock_unit_values(data: planner.Data, products: list[int]) -> dict[int, float]:
    """The value of one unit of stock for a stock value limit: the lowest purchase price of the product."""
    return {product_id: data.lowest_price[product_id] for product_id in products}


def _stock_value_max(model, data, catalog, constraint: StockValueMax) -> None:
    selection = selection_or_raise(constraint.where, catalog)
    _need(selection.products, "products")
    _need(selection.warehouses, "warehouses")
    _need(selection.weeks, "weeks")
    values = stock_unit_values(data, selection.products)
    limit = math.floor(constraint.max_euros * SPEND_SCALE + 1e-6)
    for warehouse_id in selection.warehouses:
        for week in selection.weeks:
            # The value of a unit is rounded up, so that the limit holds for the exact values as well.
            model.cp_model.add(
                sum(math.ceil(round(values[p] * SPEND_SCALE * 1e6) / 1e6) * model.end_stock[p, warehouse_id, week] for p in selection.products)
                <= limit
            )


def _cost_max(model, constraint: CostMax) -> None:
    """The total cost: all cost terms added so far, which are the README's costs and the penalties of soft limits."""
    model.cp_model.add(sum(model.cost_terms) <= math.floor(constraint.max_euros * planner.MONEY_SCALE + 1e-6))


def add_constraints(model: planner.Model, data: planner.Data, catalog: Catalog, rules: list[Rule]) -> None:
    """Add every constraint of every active rule to the model."""
    cache: dict = {}
    cost_limits = []
    for rule in rules:
        for constraint in rule.constraints:
            if isinstance(constraint, CostMax):
                cost_limits.append(constraint)  # after all others, so that the penalties of soft limits are in the cost
            elif isinstance(constraint, StockValueMax):
                _stock_value_max(model, data, catalog, constraint)
            elif isinstance(constraint, StockMin):
                _stock_min(model, data, catalog, constraint)
            elif isinstance(constraint, StockMaxOnArrival):
                _stock_max_on_arrival(model, data, catalog, constraint)
            elif isinstance(constraint, OrderLineMax):
                _order_line_max(model, data, catalog, constraint)
            elif isinstance(constraint, Aggregate):
                _aggregate(model, data, catalog, constraint, cache)
            elif isinstance(constraint, OrderMultiple):
                _order_multiple(model, data, catalog, constraint)
            elif isinstance(constraint, OrderTotalMin):
                _order_total_min(model, data, catalog, constraint, cache)
            elif isinstance(constraint, LostSalesMax):
                _lost_sales_max(model, data, catalog, constraint)
            else:  # pragma: no cover - the schema only allows the kinds above
                raise RuleError([Issue("invalid", f"Unsupported constraint type {constraint.rule_type!r}.", [])])
    for constraint in cost_limits:
        _cost_max(model, constraint)


# --- solving ------------------------------------------------------------------------------------


@dataclass
class PlanResult:
    orders: list[dict]
    status: str  # OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN, ...
    cost: float | None = None
    lower_bound: float | None = None
    seconds: float | None = None
    checks: list[dict] = field(default_factory=list)
    data_changes: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status in ("OPTIMAL", "FEASIBLE")


# Euros per unit that an order differs from the active plan. Far below any real price (the cheapest is about 1 euro per
# unit), so it only decides between plans of equal cost: a new rule moves the lines it must, not a hundred others.
# Measured: 0.01 moved 28 to 32 lines where no tie-break moved 76 to 111, and scored 9.42 on the 10-turn case against
# 9.25 without it (one run each, so a difference of this size is within the noise of the solver's time limit).
STICKINESS = float(os.environ.get("CHAINEX_STICKINESS", "0.01"))


def add_stickiness(model: planner.Model, previous_orders: list[dict], euros_per_unit: float) -> None:
    """Prefer the active plan among plans of equal cost: add a tiny cost for every unit of difference from it."""
    weight = round(euros_per_unit * planner.MONEY_SCALE)
    if weight <= 0:
        return
    previous = {
        (o["SupplierId"], o["ProductId"], o["WarehouseId"], o["OrderWeek"]): int(o["Quantity"]) for o in previous_orders
    }
    for key, variable in model.quantity.items():
        before = previous.get(key, 0)
        if before == 0:
            model.cost_terms.append(weight * variable)  # the difference is the quantity itself
        else:
            upper = variable.proto.domain[-1]
            gap = model.cp_model.new_int_var(0, max(upper, before), f"gap_{key}")
            model.cp_model.add(gap >= variable - before)
            model.cp_model.add(gap >= before - variable)
            model.cost_terms.append(weight * gap)


def solve_rules(
    database_path: str, rules: list[Rule], *, deterministic_time: float = 60.0, hint_orders: list[dict] | None = None,
    catalog: Catalog | None = None, stickiness: float | None = None,
) -> PlanResult:
    """Plan with all active rules. Raises ``RuleError`` when a rule cannot be applied to the data.

    ``hint_orders`` (the active plan) is a warm start and, with ``stickiness``, also what the plan should stay close to.
    """
    catalog = catalog or Catalog.load(database_path)
    catalog = catalog_with_rule_data(catalog, rules)
    data, data_changes = apply_data_changes(catalog, rules)
    model = planner.build_model(data)
    add_constraints(model, data, catalog, rules)
    euros_per_unit = STICKINESS if stickiness is None else stickiness
    if hint_orders is not None:
        add_stickiness(model, hint_orders, euros_per_unit)
    result = planner.solve(model, deterministic_time, hint_orders)
    if result is None and model.solver_status == "INFEASIBLE" and hint_orders is not None and euros_per_unit > 0:
        # The tie-break only prefers one plan over another of equal cost, so it can never make a rule impossible.
        # But CP-SAT 9.15 presolve reports INFEASIBLE for some models that have its absolute-difference terms (found with
        # "30 days of Pantry stock"; the same rules without them are feasible). So decide feasibility without the tie-break.
        return solve_rules(
            database_path, rules, deterministic_time=deterministic_time, hint_orders=hint_orders, catalog=catalog, stickiness=0.0,
        )
    checks = compile_checks(data, catalog, rules)
    if result is None:
        return PlanResult([], model.solver_status or "UNKNOWN", checks=checks, data_changes=data_changes)
    return PlanResult(
        result["orders"], result["status"], result["cost"], result["lower_bound"], result["seconds"], checks, data_changes,
    )


# --- the same rules in the format of the checker --------------------------------------------------


def _filter(values: list[int], universe) -> list[int] | None:
    return None if _is_all(values, universe) else list(values)


def compile_checks(data: planner.Data, catalog: Catalog, rules: list[Rule]) -> list[dict]:
    """One entry per rule, each with the checks of ``tests/checker.py`` that express it."""
    compiled = []
    for index, rule in enumerate(rules, 1):
        checks = []
        for constraint in rule.constraints:
            selection = selection_or_raise(constraint.where, catalog)
            if isinstance(constraint, (StockMin, StockMaxOnArrival)):
                items = []
                is_min = isinstance(constraint, StockMin)
                for product_id in selection.products:
                    for warehouse_id in selection.warehouses:
                        units = semantics.level_to_units(
                            data, constraint.level.value, constraint.level.unit, product_id, warehouse_id, round_up=is_min,
                        )
                        items += [[product_id, warehouse_id, week, units] for week in _first_week_for(data, product_id, selection.weeks)]
                if not is_min:
                    kind = "start_stock_max_on_arrival"
                else:
                    kind = "end_stock_min" if constraint.when == "end" else "start_stock_min"
                checks.append({"type": kind, "items": items})
            elif isinstance(constraint, OrderLineMax):
                items = []
                for (supplier_id, product_id), _lane in sorted(data.lanes.items()):
                    if supplier_id not in selection.suppliers or product_id not in selection.products:
                        continue
                    for warehouse_id in selection.warehouses:
                        for week in selection.weeks:
                            unless = None
                            if constraint.unless_start_stock_below is not None:
                                unless = semantics.level_to_units(
                                    data, constraint.unless_start_stock_below.value, constraint.unless_start_stock_below.unit,
                                    product_id, warehouse_id,
                                )
                            items.append([supplier_id, product_id, warehouse_id, week, constraint.max_units, unless])
                checks.append({"type": "line_max", "items": items})
            elif isinstance(constraint, StockValueMax):
                checks.append({
                    "type": "stock_value_max",
                    "items": [[w, week, constraint.max_euros] for w in selection.warehouses for week in selection.weeks],
                    "unit_values": {str(p): v for p, v in stock_unit_values(data, selection.products).items()},
                })
            elif isinstance(constraint, CostMax):
                checks.append({"type": "cost_max", "value": constraint.max_euros})
            elif isinstance(constraint, Aggregate) and constraint.per != "total":
                for weeks in semantics.period_groups(data, selection.weeks, constraint.per):
                    checks.append({
                        "type": "sum", "measure": constraint.measure,
                        "suppliers": _filter(selection.suppliers, data.suppliers),
                        "products": _filter(selection.products, data.products),
                        "warehouses": _filter(selection.warehouses, data.warehouses),
                        "weeks": weeks, "op": constraint.op, "value": constraint.value, "penalty": constraint.penalty_per_unit,
                    })
            else:
                common = {
                    "suppliers": _filter(selection.suppliers, data.suppliers),
                    "products": _filter(selection.products, data.products),
                    "warehouses": _filter(selection.warehouses, data.warehouses),
                    "weeks": _filter(selection.weeks, data.weeks),
                }
                if isinstance(constraint, Aggregate):
                    checks.append({"type": "sum", "measure": constraint.measure, **common, "op": constraint.op, "value": constraint.value, "penalty": constraint.penalty_per_unit})
                elif isinstance(constraint, OrderMultiple):
                    checks.append({"type": "multiple", **common, "multiple": constraint.multiple})
                elif isinstance(constraint, OrderTotalMin):
                    checks.append({"type": "order_size_min", **common, "value": constraint.min_units})
                elif isinstance(constraint, LostSalesMax):
                    checks.append({"type": "lost_sales_max", "products": common["products"], "warehouses": common["warehouses"], "weeks": common["weeks"], "value": constraint.max_units})
        compiled.append({"rule": rule.id or f"R{index}", "description": rule.description or rule.name, "checks": checks})
    return compiled
