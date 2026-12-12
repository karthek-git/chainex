"""Rules that change data: price, lead time, capacity, demand and master data.

``apply_data_changes`` returns the planning data with all changes applied, so
that the solver, the days-of-stock conversion and the cost use the changed
values. ``checker_changes`` describes the same changes in the format of
``tests/checker.py``, so that the checker judges a plan on the same data.
"""

from __future__ import annotations

import copy
from dataclasses import replace

from .catalog import Catalog, Issue
from .resolve import Selection, resolve
from .schema import CapacityChange, DemandChange, LaneChange, LeadTimeChange, MinOrderQuantityChange, PriceChange, Rule, SupplierCountryChange, Where


class RuleError(Exception):
    """A rule cannot be applied. ``issues`` say why, in words for the planner."""

    def __init__(self, issues):
        self.issues = list(issues)
        super().__init__("; ".join(issue.message for issue in self.issues))


def selection_or_raise(where: Where, catalog: Catalog) -> Selection:
    selection = resolve(where, catalog)
    if selection.issues:
        raise RuleError(selection.issues)
    return selection


def catalog_with_rule_data(catalog: Catalog, rules: list[Rule]) -> Catalog:
    """The catalog with the master data that active rules state: supplier countries and new supplier-product lanes."""
    overrides = dict(catalog.country_overrides)
    all_lanes = dict(catalog.all_lanes)
    for rule in rules:
        for change in rule.data_changes:
            if isinstance(change, SupplierCountryChange):
                overrides[change.supplier_id] = change.country
            elif isinstance(change, LaneChange):
                all_lanes[change.supplier_id, change.product_id] = {
                    "price": change.price, "lead_time_weeks": change.lead_time_weeks, "min_order_quantity": change.min_order_quantity,
                }
    return replace(catalog, country_overrides=overrides, all_lanes=all_lanes)


def _lane_selection(change, catalog: Catalog) -> list[tuple[int, int]]:
    """The supplier and product pairs a price, lead time or minimum order quantity change is about."""
    selection = selection_or_raise(change.where, catalog)
    pairs = [(s, p) for (s, p) in catalog.all_lanes if s in selection.suppliers and p in selection.products]
    if not pairs:
        raise RuleError([Issue("invalid", "No supplier offers a product that this rule is about.", [])])
    return sorted(pairs)


def _apply_value(old: float, mode: str, value: float) -> float:
    return value if mode == "set" else old * value


def apply_data_changes(catalog: Catalog, rules: list[Rule]):
    """Return (data, list of checker-format changes). The catalog's own data is not modified."""
    catalog = catalog_with_rule_data(catalog, rules)
    data = copy.deepcopy(catalog.data)
    changes: dict[str, list[dict]] = {}
    last_week = data.weeks[-1]
    # New lanes come first, like in the checker, so that price and other changes can refer to them in any order.
    for rule in rules:
        for change in rule.data_changes:
            if isinstance(change, LaneChange):
                data.lanes[change.supplier_id, change.product_id] = {
                    "price": change.price, "price_by_week": {}, "lead_time_weeks": change.lead_time_weeks,
                    "min_order_quantity": change.min_order_quantity,
                }
                data.skipped_lanes = [s for s in data.skipped_lanes if (s["SupplierId"], s["ProductId"]) != (change.supplier_id, change.product_id)]
                changes.setdefault("lane", []).append({
                    "supplier": change.supplier_id, "product": change.product_id, "price": change.price,
                    "lead_time_weeks": change.lead_time_weeks, "min_order_quantity": change.min_order_quantity,
                })
    for rule in rules:
        for change in rule.data_changes:
            if isinstance(change, (SupplierCountryChange, LaneChange)):
                continue  # country: master data for the selectors only; lane: applied above
            if isinstance(change, CapacityChange):
                selection = selection_or_raise(change.where, catalog)
                for warehouse_id in selection.warehouses:
                    warehouse = data.warehouses[warehouse_id]
                    for week in selection.weeks:
                        current = warehouse["capacity_by_week"].get(week, warehouse["capacity"])
                        capacity = int(_apply_value(current, change.mode, change.value))
                        warehouse["capacity_by_week"][week] = capacity
                        changes.setdefault("capacity", []).append({"warehouse": warehouse_id, "week": week, "capacity": capacity})
            elif isinstance(change, PriceChange):
                explicit_weeks = bool(change.where.weeks or change.where.from_week or change.where.to_week or change.where.exclude_weeks)
                weeks = resolve(change.where, catalog).weeks
                for supplier_id, product_id in _lane_selection(change, catalog):
                    lane = data.lanes.get((supplier_id, product_id))
                    if lane is None:
                        continue  # a lane without a lead time is not planned
                    if explicit_weeks:
                        for week in weeks:
                            lane["price_by_week"][week] = round(_apply_value(lane["price_by_week"].get(week, lane["price"]), change.mode, change.value), 4)
                        # The checker sets one price for all listed weeks, so list the weeks one by one.
                        for week in weeks:
                            changes.setdefault("price", []).append(
                                {"supplier": supplier_id, "product": product_id, "weeks": [week], "price": lane["price_by_week"][week]}
                            )
                    else:
                        lane["price"] = round(_apply_value(lane["price"], change.mode, change.value), 4)
                        changes.setdefault("price", []).append({"supplier": supplier_id, "product": product_id, "price": lane["price"]})
            elif isinstance(change, LeadTimeChange):
                for supplier_id, product_id in _lane_selection(change, catalog):
                    lane = data.lanes.get((supplier_id, product_id))
                    if lane is None:
                        raw = catalog.all_lanes[supplier_id, product_id]
                        if raw["price"] is None or raw["min_order_quantity"] is None:
                            continue
                        lane = data.lanes[supplier_id, product_id] = {
                            "price": raw["price"], "price_by_week": {}, "lead_time_weeks": change.weeks_value,
                            "min_order_quantity": raw["min_order_quantity"],
                        }
                        data.skipped_lanes = [s for s in data.skipped_lanes if (s["SupplierId"], s["ProductId"]) != (supplier_id, product_id)]
                    lane["lead_time_weeks"] = change.weeks_value
                    changes.setdefault("lead_time", []).append({"supplier": supplier_id, "product": product_id, "lead_time_weeks": change.weeks_value})
            elif isinstance(change, MinOrderQuantityChange):
                for supplier_id, product_id in _lane_selection(change, catalog):
                    lane = data.lanes.get((supplier_id, product_id))
                    if lane is None:
                        continue
                    lane["min_order_quantity"] = change.units
                    changes.setdefault("min_order_quantity", []).append({"supplier": supplier_id, "product": product_id, "min_order_quantity": change.units})
            elif isinstance(change, DemandChange):
                selection = selection_or_raise(change.where, catalog)
                for product_id in selection.products:
                    for warehouse_id in selection.warehouses:
                        for week in selection.weeks:
                            key = (product_id, warehouse_id, week)
                            quantity = max(0, round(_apply_value(data.demand.get(key, 0), change.mode, change.value)))
                            data.demand[key] = quantity
                            changes.setdefault("demand", []).append({"product": product_id, "warehouse": warehouse_id, "week": week, "quantity": quantity})
    # The remaining stock is worth 80% of the lowest price in the last week, over all lanes of the product.
    data.lowest_price = _lowest_prices(catalog, data, last_week)
    return data, changes


def _lowest_prices(catalog: Catalog, data, last_week: int) -> dict[int, float]:
    lowest: dict[int, float] = {}
    for (supplier_id, product_id), raw in catalog.all_lanes.items():
        lane = data.lanes.get((supplier_id, product_id))
        price = lane["price_by_week"].get(last_week, lane["price"]) if lane else raw["price"]
        if price is not None:
            lowest[product_id] = min(price, lowest.get(product_id, price))
    return lowest
