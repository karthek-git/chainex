"""Words for the planner: what a rule means, and what it changed in the plan.

Everything here is deterministic and built from the data that is applied, not
from a model's description, so an explanation cannot claim something that the
plan does not do.
"""

from __future__ import annotations

import checker

from .catalog import Catalog
from .changes import apply_data_changes
from .resolve import resolve
from .schema import (
    Aggregate,
    CapacityChange,
    CostMax,
    DemandChange,
    LaneChange,
    LeadTimeChange,
    LostSalesMax,
    MinOrderQuantityChange,
    OrderLineMax,
    OrderMultiple,
    OrderTotalMin,
    PriceChange,
    Rule,
    StockMaxOnArrival,
    StockMin,
    StockValueMax,
    SupplierCountryChange,
    Threshold,
    Where,
)


# --- small formatters ---------------------------------------------------------------------------------


def ranges(numbers: list[int]) -> str:
    """[1, 2, 3, 5, 7, 8] -> '1-3, 5, 7-8'."""
    numbers = sorted(set(numbers))
    parts, start, previous = [], None, None
    for number in numbers + [None]:
        if start is None:
            start = previous = number
        elif number is not None and number == previous + 1:
            previous = number
        else:
            parts.append(str(start) if start == previous else f"{start}-{previous}")
            start = previous = number
    return ", ".join(parts)


def weeks_text(weeks: list[int], all_weeks: list[int]) -> str:
    if set(weeks) == set(all_weeks):
        return "in every week"
    return ("in week " if len(weeks) == 1 else "in weeks ") + ranges(weeks)


def euros(value: float) -> str:
    return f"{value:,.0f} euros"


def threshold_text(level: Threshold) -> str:
    value = int(level.value) if float(level.value).is_integer() else level.value
    return f"{value:,} {'days of stock' if level.unit == 'days' else 'units'}"


def names_text(names: list[str], limit: int = 4) -> str:
    if len(names) <= limit:
        return ", ".join(names)
    return f"{', '.join(names[:limit])} and {len(names) - limit} more"


def products_text(product_ids: list[int], catalog: Catalog) -> str:
    """'all Drinks products', 'Olive Oil 500 ml', '11 products (Coconut Chips 100 g, ...)'."""
    if len(product_ids) == len(catalog.data.products):
        return "all products"
    categories: dict[str, list[int]] = {}
    for product_id in catalog.data.products:
        categories.setdefault(catalog.data.products[product_id]["category"], []).append(product_id)
    chosen = set(product_ids)
    whole = [name for name, members in categories.items() if set(members) <= chosen]
    covered = {p for name in whole for p in categories[name]}
    rest = sorted(chosen - covered)
    parts = [f"all {name} products" for name in whole] + [catalog.product_name(p) for p in rest]
    if len(parts) > 4:
        return f"{len(product_ids)} products ({names_text([catalog.product_name(p) for p in product_ids], 3)})"
    return " and ".join(parts) if len(parts) <= 2 else ", ".join(parts)


def suppliers_text(supplier_ids: list[int], catalog: Catalog) -> str:
    if len(supplier_ids) == len(catalog.data.suppliers):
        return "all suppliers"
    return names_text([catalog.supplier_name(s) for s in supplier_ids])


def warehouses_text(warehouse_ids: list[int], catalog: Catalog) -> str:
    if len(warehouse_ids) == len(catalog.data.warehouses):
        return "both warehouses" if len(warehouse_ids) == 2 else "all warehouses"
    return " and ".join(catalog.warehouse_name(w) for w in warehouse_ids)


# --- rules in words -----------------------------------------------------------------------------------


def describe_constraint(constraint, catalog: Catalog) -> str:
    selection = resolve(constraint.where, catalog)
    products = products_text(selection.products, catalog)
    suppliers = suppliers_text(selection.suppliers, catalog)
    warehouses = warehouses_text(selection.warehouses, catalog)
    weeks = weeks_text(selection.weeks, catalog.weeks)
    if isinstance(constraint, StockMin):
        when = "at the end of each week" if constraint.when == "end" else "at the start of each week, after deliveries"
        return f"{products} keep at least {threshold_text(constraint.level)} {when} in {warehouses}, {weeks}"
    if isinstance(constraint, StockMaxOnArrival):
        return (
            f"{products} never have more than {threshold_text(constraint.level)} at the start of a week in which "
            f"a new order arrives, in {warehouses}, {weeks}"
        )
    if isinstance(constraint, OrderLineMax):
        exception = ""
        if constraint.unless_start_stock_below is not None:
            exception = f", unless the product has less than {threshold_text(constraint.unless_start_stock_below)} at the start of that week"
        if constraint.max_units == 0:
            return f"no order for {products} goes to {suppliers} {weeks}{exception}"
        return f"each order line for {products} to {suppliers} has at most {constraint.max_units:,} units {weeks}{exception}"
    if isinstance(constraint, Aggregate):
        measure = {"quantity": "units ordered", "spend": "purchase spend", "orders": "number of orders"}[constraint.measure]
        value = euros(constraint.value) if constraint.measure == "spend" else f"{constraint.value:,.0f}"
        direction = "at most" if constraint.op == "<=" else "at least"
        soft = f" (soft limit: each unit over costs {constraint.penalty_per_unit} euros)" if constraint.penalty_per_unit is not None else ""
        each = {"total": "", "week": " in each week", "month": " in each calendar month"}[constraint.per]
        if constraint.per == "total" and set(selection.weeks) == set(catalog.weeks):
            weeks = "over all weeks together"  # "in every week" would read like a limit per week
        elif constraint.per != "total":
            weeks = weeks if set(selection.weeks) != set(catalog.weeks) else "in the plan"
        return f"the {measure} for {products} from {suppliers} {weeks} is {direction} {value}{each}{soft}"
    if isinstance(constraint, StockValueMax):
        return f"the value of the stock in {warehouses} is at most {euros(constraint.max_euros)} at the end of each week, {weeks} (each unit counts at the lowest price of its product)"
    if isinstance(constraint, CostMax):
        return f"the total cost of the plan is at most {euros(constraint.max_euros)}"
    if isinstance(constraint, OrderMultiple):
        return f"each order line for {products} to {suppliers} is a multiple of {constraint.multiple} units"
    if isinstance(constraint, OrderTotalMin):
        return f"each order to {suppliers} has at least {constraint.min_units:,} units"
    if isinstance(constraint, LostSalesMax):
        return f"{products} lose at most {constraint.max_units:,} units of sales in {warehouses}, {weeks}"
    return constraint.rule_type


def describe_change(change, catalog: Catalog) -> str:
    if isinstance(change, SupplierCountryChange):
        return f"the country of {catalog.supplier_name(change.supplier_id)} is {change.country}"
    if isinstance(change, LaneChange):
        return (
            f"{catalog.supplier_name(change.supplier_id)} offers {catalog.product_name(change.product_id)} at {change.price:g} euros, "
            f"with a lead time of {change.lead_time_weeks} weeks and a minimum order of {change.min_order_quantity:,} units"
        )
    selection = resolve(change.where, catalog)
    weeks = weeks_text(selection.weeks, catalog.weeks)
    if isinstance(change, CapacityChange):
        how = f"{change.value:.0%} of its capacity" if change.mode == "multiply" else f"{change.value:,.0f} units"
        return f"{warehouses_text(selection.warehouses, catalog)} can hold {how}, {weeks}"
    if isinstance(change, PriceChange):
        how = f"x{change.value:g}" if change.mode == "multiply" else f"{change.value:g} euros"
        return f"the price of {products_text(selection.products, catalog)} from {suppliers_text(selection.suppliers, catalog)} is {how}, {weeks}"
    if isinstance(change, LeadTimeChange):
        return f"the lead time of {products_text(selection.products, catalog)} from {suppliers_text(selection.suppliers, catalog)} is {change.weeks_value} weeks"
    if isinstance(change, MinOrderQuantityChange):
        return f"the minimum order quantity of {products_text(selection.products, catalog)} from {suppliers_text(selection.suppliers, catalog)} is {change.units} units"
    if isinstance(change, DemandChange):
        how = f"x{change.value:g}" if change.mode == "multiply" else f"{change.value:g} units"
        return f"the forecast of {products_text(selection.products, catalog)} in {warehouses_text(selection.warehouses, catalog)} is {how}, {weeks}"
    return change.rule_type


def describe_rule(rule: Rule, catalog: Catalog) -> str:
    """One sentence per constraint and data change, from the typed rule itself."""
    parts = [describe_constraint(c, catalog) for c in rule.constraints] + [describe_change(c, catalog) for c in rule.data_changes]
    text = "; ".join(parts)
    return (text[:1].upper() + text[1:] + ".") if text else "(no effect)"


# --- plans --------------------------------------------------------------------------------------------


def plan_metrics(database_path: str, orders: list[dict], data_changes: dict) -> dict:
    """Cost parts and lost sales of a plan, calculated by the checker."""
    data = checker.apply_changes(checker.load_data(database_path), data_changes)
    lines, _ = checker.read_orders(data, orders)
    simulation = checker.simulate(data, lines)
    parts = checker.plan_cost(data, lines, simulation)
    return {"cost": sum(parts.values()), "parts": parts, "lost_sales": sum(simulation["lost_sales"].values())}


def _lines(orders: list[dict]) -> dict:
    lines = {}
    for order in orders:
        key = (order["SupplierId"], order["ProductId"], order["WarehouseId"], order["OrderWeek"])
        lines[key] = lines.get(key, 0) + order["Quantity"]
    return lines


def diff_plans(catalog: Catalog, old_orders: list[dict], new_orders: list[dict], old_metrics: dict, new_metrics: dict, max_lines: int = 6) -> dict:
    old, new = _lines(old_orders), _lines(new_orders)
    added = sorted(k for k in new if k not in old)
    removed = sorted(k for k in old if k not in new)
    changed = sorted(k for k in new if k in old and new[k] != old[k])
    by_supplier = {}
    for supplier_id in catalog.data.suppliers:
        before = sum(q for k, q in old.items() if k[0] == supplier_id)
        after = sum(q for k, q in new.items() if k[0] == supplier_id)
        if before != after:
            by_supplier[supplier_id] = (before, after)
    return {
        "added": added, "removed": removed, "changed": changed, "by_supplier": by_supplier,
        "cost_before": old_metrics["cost"], "cost_after": new_metrics["cost"],
        "parts_before": old_metrics["parts"], "parts_after": new_metrics["parts"],
        "lost_before": old_metrics["lost_sales"], "lost_after": new_metrics["lost_sales"],
        "old": old, "new": new,
    }


def diff_text(catalog: Catalog, diff: dict, max_lines: int = 5) -> str:
    delta = diff["cost_after"] - diff["cost_before"]
    sentences = []
    n_changes = len(diff["added"]) + len(diff["removed"]) + len(diff["changed"])
    if n_changes == 0:
        sentences.append(f"The plan does not change; its cost stays at {euros(diff['cost_after'])}.")
    else:
        direction = "raises" if delta > 0 else "lowers"
        if abs(delta) < 0.5:
            sentences.append(f"The total cost stays at {euros(diff['cost_after'])}.")
        else:
            sentences.append(f"The total cost {direction} by {euros(abs(delta))}, from {euros(diff['cost_before'])} to {euros(diff['cost_after'])}.")
        sentences.append(
            f"{len(diff['added'])} order lines are added, {len(diff['removed'])} are removed and {len(diff['changed'])} change in quantity."
        )
        parts = []
        labels = {"purchase": "purchases", "order": "order fees", "storage": "storage", "shortage": "lost sales", "remaining_stock_value": "value of remaining stock"}
        for name, label in labels.items():
            change = diff["parts_after"].get(name, 0) - diff["parts_before"].get(name, 0)
            if abs(change) >= 1:
                parts.append(f"{label} {'+' if change > 0 else '-'}{abs(change):,.0f}")
        if parts:
            sentences.append("Cost change by part: " + ", ".join(parts) + " euros.")
        if diff["by_supplier"]:
            moves = [
                f"{catalog.supplier_name(s)} {before:,} -> {after:,} units"
                for s, (before, after) in sorted(diff["by_supplier"].items(), key=lambda item: -abs(item[1][1] - item[1][0]))[:4]
            ]
            sentences.append("Units ordered by supplier: " + "; ".join(moves) + ".")
        if diff["lost_after"] != diff["lost_before"]:
            sentences.append(f"Lost sales change from {diff['lost_before']:,} to {diff['lost_after']:,} units.")
        examples = []
        for key in (diff["added"] + diff["changed"])[:max_lines]:
            supplier_id, product_id, warehouse_id, week = key
            old_q = diff["old"].get(key, 0)
            examples.append(
                f"{catalog.supplier_name(supplier_id)}: {catalog.product_name(product_id)} for {catalog.warehouse_name(warehouse_id)}, "
                f"week {week}, {old_q:,} -> {diff['new'][key]:,} units"
            )
        if examples:
            sentences.append("For example: " + "; ".join(examples) + ".")
    return " ".join(sentences)


def explanation(catalog: Catalog, rules_before: list[Rule], rules_after: list[Rule], diff: dict, *, first_plan: bool = False) -> str:
    """The text that comes with a plan: which rules apply, and what they changed."""
    before_ids = {r.id for r in rules_before}
    after_ids = {r.id for r in rules_after}
    lines = []
    new_rules = [r for r in rules_after if r.id not in before_ids]
    changed_rules = [r for r in rules_after if r.id in before_ids and next(b for b in rules_before if b.id == r.id) != r]
    removed_rules = [r for r in rules_before if r.id not in after_ids]
    for rule in new_rules:
        lines.append(f"Added rule {rule.id}: {describe_rule(rule, catalog)}")
    for rule in changed_rules:
        lines.append(f"Replaced rule {rule.id}: {describe_rule(rule, catalog)}")
    for rule in removed_rules:
        lines.append(f"Removed rule {rule.id}: {describe_rule(rule, catalog)}")
    header = " ".join(lines) if lines else (
        f"Basic plan with no custom rules." if not rules_after else f"{len(rules_after)} active rules."
    )
    if first_plan:
        return f"{header} Cost: {euros(diff['cost_after'])}."
    return f"{header} {diff_text(catalog, diff)}"


# --- the same information as JSON, for the web app --------------------------------------------------------------


def _line_json(catalog: Catalog, key: tuple, quantity: int, before: int | None = None) -> dict:
    supplier_id, product_id, warehouse_id, week = key
    line = {
        "supplier_id": supplier_id, "supplier": catalog.supplier_name(supplier_id),
        "product_id": product_id, "product": catalog.product_name(product_id),
        "warehouse_id": warehouse_id, "warehouse": catalog.warehouse_name(warehouse_id),
        "week": week, "quantity": quantity,
    }
    if before is not None:
        line["before"] = before
    return line


def diff_to_json(catalog: Catalog, diff: dict) -> dict:
    """The comparison of two plans, with names, as plain JSON."""
    labels = {"purchase": "Purchases", "order": "Order fees", "storage": "Storage", "shortage": "Lost sales", "remaining_stock_value": "Value of remaining stock"}
    parts = [
        {"name": name, "label": label, "before": diff["parts_before"].get(name, 0), "after": diff["parts_after"].get(name, 0)}
        for name, label in labels.items()
    ]
    return {
        "cost_before": diff["cost_before"], "cost_after": diff["cost_after"], "delta": diff["cost_after"] - diff["cost_before"],
        "parts": parts,
        "lost_before": diff["lost_before"], "lost_after": diff["lost_after"],
        "counts": {"added": len(diff["added"]), "removed": len(diff["removed"]), "changed": len(diff["changed"])},
        "added": [_line_json(catalog, k, diff["new"][k]) for k in diff["added"][:200]],
        "removed": [_line_json(catalog, k, 0, diff["old"][k]) for k in diff["removed"][:200]],
        "changed": [_line_json(catalog, k, diff["new"][k], diff["old"][k]) for k in diff["changed"][:200]],
        "by_supplier": [
            {"supplier_id": s, "supplier": catalog.supplier_name(s), "before": before, "after": after}
            for s, (before, after) in sorted(diff["by_supplier"].items())
        ],
    }


def plan_lines(database_path: str, catalog: Catalog, orders: list[dict], data_changes: dict) -> list[dict]:
    """Every order line of a plan with names, and its price and spend by the checker's definition."""
    data = checker.apply_changes(checker.load_data(database_path), data_changes)
    lines = []
    for order in sorted(orders, key=lambda o: (o["OrderWeek"], o["SupplierId"], o["ProductId"], o["WarehouseId"])):
        key = (order["SupplierId"], order["ProductId"], order["WarehouseId"], order["OrderWeek"])
        lane = data["lanes"].get((order["SupplierId"], order["ProductId"]))
        price = checker.price_in_week(lane, order["OrderWeek"]) if lane else None
        line = _line_json(catalog, key, order["Quantity"])
        line["price"] = price
        line["spend"] = round(price * order["Quantity"], 2) if price is not None else None
        line["arrival_week"] = order["OrderWeek"] + lane["lead_time_weeks"] if lane and lane["lead_time_weeks"] is not None else None
        lines.append(line)
    return lines
