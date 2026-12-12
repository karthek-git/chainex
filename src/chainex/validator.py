"""From an interpretation to a reply: proposal, question, data gap or decline.

The AI step only says what the planner means. Everything that decides whether a
rule can be applied is checked here, with code and with the solver:

1. the rule's values are sane and the operation (add, replace, remove) is clear,
2. every selector resolves, without a missing value or a second meaning,
3. the rule does not contradict an active rule, and fits the warehouse capacity,
4. the solver finds a plan, and the checker confirms that the plan obeys every rule.

A rule that fails a check is never proposed. The reply names the cause.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import checker

from . import explain, semantics
from .catalog import Catalog, Issue
from .changes import RuleError, apply_data_changes, catalog_with_rule_data
from .engine import PlanResult, solve_rules
from .resolve import resolve
from .schema import (
    Aggregate,
    CostMax,
    Interpretation,
    LaneChange,
    LostSalesMax,
    OrderLineMax,
    OrderMultiple,
    OrderTotalMin,
    Rule,
    StockMaxOnArrival,
    StockMin,
    StockValueMax,
)

DEFAULT_SOLVE_TIME = float(os.environ.get("CHAINEX_SOLVE_TIME", "30"))
CHECK_SOLVE_TIME = 8.0  # for infeasibility attribution: only the status matters


@dataclass
class Previous:
    """The plan that is live now, and the rules behind it."""

    rules: list[Rule]
    orders: list[dict]
    metrics: dict
    data_changes: dict = field(default_factory=dict)


@dataclass
class Outcome:
    type: str  # proposal | question | data_gap | decline
    text: str
    rules: list[Rule] | None = None  # the active rules if the proposal is approved
    plan: PlanResult | None = None
    metrics: dict | None = None
    diff: dict | None = None
    explanation: str = ""
    summary: str = ""


# --- 1. the operation and the values ---------------------------------------------------------------------


def _rules_list_text(rules: list[Rule], catalog: Catalog) -> str:
    return " ".join(f"{r.id}: {explain.describe_rule(r, catalog)}" for r in rules) or "There are no active rules."


def apply_operation(active: list[Rule], interpretation: Interpretation, new_id: str, catalog: Catalog):
    """Return (candidate rules, new rule or None, outcome). The outcome is set when the operation is not clear."""
    operation = interpretation.operation
    targets = list(dict.fromkeys(interpretation.target_rule_ids))
    known = {r.id: r for r in active}
    if operation in ("replace", "remove"):
        missing = [t for t in targets if t not in known]
        if not targets or missing or (operation == "replace" and len(targets) != 1):
            return None, None, Outcome(
                "question",
                f"Which active rule do you mean? {_rules_list_text(active, catalog)}" if active else "There is no active rule to change.",
            )
    if operation == "remove":
        return [r for r in active if r.id not in targets], None, None
    if interpretation.rule is None or not (interpretation.rule.constraints or interpretation.rule.data_changes):
        return None, None, Outcome("question", "I could not turn this into a rule. What should the plan do differently?")
    if operation == "replace":
        rule = interpretation.rule.model_copy(update={"id": targets[0]})
        return [rule if r.id == targets[0] else r for r in active], rule, None
    rule = interpretation.rule.model_copy(update={"id": new_id})
    return [*active, rule], rule, None


def value_issues(rule: Rule) -> list[Issue]:
    issues = []
    for c in rule.constraints:
        if isinstance(c, (StockMin, StockMaxOnArrival)) and c.level.value < 0:
            issues.append(Issue("invalid", f"A stock level of {c.level.value:g} is not possible.", [f"{c.level.value:g}"]))
        if isinstance(c, OrderLineMax):
            if c.max_units < 0:
                issues.append(Issue("invalid", f"A maximum of {c.max_units} units is not possible.", [str(c.max_units)]))
            if c.unless_start_stock_below is not None and c.unless_start_stock_below.value < 0:
                issues.append(Issue("invalid", "The exception threshold is negative.", []))
        if isinstance(c, OrderMultiple) and c.multiple < 1:
            issues.append(Issue("invalid", f"A multiple of {c.multiple} units is not possible.", [str(c.multiple)]))
        if isinstance(c, (OrderTotalMin, LostSalesMax)) and (getattr(c, "min_units", 0) < 0 or getattr(c, "max_units", 0) < 0):
            issues.append(Issue("invalid", "A negative unit limit is not possible.", []))
        if isinstance(c, Aggregate) and c.value < 0:
            issues.append(Issue("invalid", f"A limit of {c.value:g} is not possible.", [f"{c.value:g}"]))
        if isinstance(c, (StockValueMax, CostMax)) and c.max_euros < 0:
            issues.append(Issue("invalid", f"A limit of {c.max_euros:g} euros is not possible.", [f"{c.max_euros:g}"]))
    for change in rule.data_changes:
        if isinstance(change, LaneChange):
            if change.price <= 0:
                issues.append(Issue("invalid", f"A price of {change.price:g} euros is not possible.", [f"{change.price:g}"]))
            if change.lead_time_weeks < 0:
                issues.append(Issue("invalid", f"A lead time of {change.lead_time_weeks} weeks is not possible.", [str(change.lead_time_weeks)]))
            if change.min_order_quantity < 1:
                issues.append(Issue("invalid", f"A minimum order quantity of {change.min_order_quantity} units is not possible.", [str(change.min_order_quantity)]))
    return issues


# --- 2. selectors --------------------------------------------------------------------------------------------


def issues_outcome(issues: list[Issue]) -> Outcome:
    """data gaps first, then unclear scope, then values that do not exist."""
    kind = "data_gap" if any(i.kind == "data_gap" for i in issues) else "question"
    chosen = [i for i in issues if i.kind == "data_gap"] if kind == "data_gap" else issues
    text = " ".join(dict.fromkeys(i.message for i in chosen))
    if kind == "data_gap":
        text += " Please tell me the value, or fix it in the data, and I will apply the rule."
    return Outcome(kind, text)


def selector_issues(rule: Rule, catalog: Catalog) -> list[Issue]:
    issues = []
    for change in rule.data_changes:
        if isinstance(change, LaneChange):
            if change.supplier_id not in catalog.data.suppliers:
                issues.append(Issue("invalid", f"There is no supplier with the id {change.supplier_id}.", [str(change.supplier_id)]))
            if change.product_id not in catalog.data.products:
                issues.append(Issue("invalid", f"There is no product with the id {change.product_id}.", [str(change.product_id)]))
    for c in rule.constraints:
        selection = resolve(c.where, catalog)
        issues += selection.issues
        if selection.issues:
            continue
        empty = [name for name, values in (("products", selection.products), ("suppliers", selection.suppliers),
                                          ("warehouses", selection.warehouses), ("weeks", selection.weeks)) if not values]
        if empty:
            issues.append(Issue("invalid", f"The rule matches no {', '.join(empty)} in the data. Which ones do you mean?", empty))
    return issues


# --- 3. conflicts and capacity ----------------------------------------------------------------------------------


def _first_weeks(data, product_id, weeks):
    first = semantics.first_arrival_week(data, product_id)
    return [] if first is None else [w for w in weeks if w >= first]


def static_conflicts(catalog: Catalog, data, rules: list[Rule]) -> list[dict]:
    """Rules that cannot hold together, found without the solver.

    A minimum stock above a maximum stock for the same product, warehouse and
    week, and minimum stocks that together do not fit into a warehouse.
    """
    mins: dict[tuple, list] = {}
    maxs: dict[tuple, list] = {}
    for rule in rules:
        for c in rule.constraints:
            if not isinstance(c, (StockMin, StockMaxOnArrival)):
                continue
            selection = resolve(c.where, catalog)
            for product_id in selection.products:
                for warehouse_id in selection.warehouses:
                    is_min = isinstance(c, StockMin)
                    units = semantics.level_to_units(data, c.level.value, c.level.unit, product_id, warehouse_id, round_up=is_min)
                    for week in _first_weeks(data, product_id, selection.weeks):
                        (mins if is_min else maxs).setdefault((product_id, warehouse_id, week), []).append((units, rule.id, c))
    conflicts, seen = [], set()
    for key, low in mins.items():
        for high_units, high_rule, high_c in maxs.get(key, []):
            for low_units, low_rule, low_c in low:
                if low_units > high_units and (low_rule, high_rule) not in seen:
                    seen.add((low_rule, high_rule))
                    conflicts.append({
                        "kind": "min_above_max", "rules": [low_rule, high_rule], "key": key,
                        "min_units": low_units, "max_units": high_units, "min": low_c, "max": high_c,
                    })
    required: dict[tuple, int] = {}
    contributors: dict[tuple, set] = {}
    for (product_id, warehouse_id, week), low in mins.items():
        if any(c.when == "start" for _, _, c in low):
            ends = [(u, r) for u, r, c in low if c.when == "end"]
        else:
            ends = [(u, r) for u, r, _ in low]
        if not ends:
            continue
        required[warehouse_id, week] = required.get((warehouse_id, week), 0) + max(u for u, _ in ends)
        contributors.setdefault((warehouse_id, week), set()).update(r for _, r in ends)
    for (warehouse_id, week), total in sorted(required.items()):
        warehouse = data.warehouses[warehouse_id]
        capacity = warehouse["capacity_by_week"].get(week, warehouse["capacity"])
        if total > capacity:
            conflicts.append({
                "kind": "capacity", "rules": sorted(contributors[warehouse_id, week]), "warehouse": warehouse_id, "week": week,
                "required": total, "capacity": capacity,
            })
            break
    return conflicts


def conflict_outcome(conflict: dict, catalog: Catalog, data, rules: list[Rule], new_id: str | None) -> Outcome:
    by_id = {r.id: r for r in rules}
    involved = conflict["rules"]
    others = [i for i in involved if i != new_id]
    alone = not others  # impossible without any other rule
    if conflict["kind"] == "min_above_max":
        product_id, warehouse_id, week = conflict["key"]
        text = (
            f"These stock levels cannot hold together: {catalog.product_name(product_id)} in {catalog.warehouse_name(warehouse_id)} "
            f"would need at least {conflict['min_units']:,} units (rule {involved[0]}: {explain.describe_rule(by_id[involved[0]], catalog)}) "
            f"and at most {conflict['max_units']:,} units in a week with a delivery (rule {involved[1]}: {explain.describe_rule(by_id[involved[1]], catalog)})."
        )
    else:
        warehouse = catalog.warehouse_name(conflict["warehouse"])
        text = (
            f"The stock levels of the rules {', '.join(involved)} need about {conflict['required']:,} units in {warehouse} at the end of "
            f"week {conflict['week']}, but the warehouse holds {conflict['capacity']:,} units."
        )
    if alone:
        return Outcome("decline", text + " This rule is impossible, so I cannot support it. A lower level would fit.")
    names = ", ".join(others)
    return Outcome(
        "question",
        text + f" It conflicts with the active rule {names}. Should I replace {names}, or should I limit the new rule to a scope that does not overlap?",
    )


# --- 4. the plan --------------------------------------------------------------------------------------------------


def verify(database_path: str, result: PlanResult) -> list[str]:
    """Check the plan with the checker, against the same rules in the checker's own format."""
    data = checker.load_data(database_path)
    outcome = checker.check_plan(data, result.orders, result.checks, result.data_changes)
    problems = list(outcome["basic_violations"])
    for name, rule in outcome["rules"].items():
        problems += [f"{name}: {v}" for v in rule["violations"]]
    return problems


def _solve(database_path, rules, hint, solve_time, catalog):
    return solve_rules(database_path, rules, deterministic_time=solve_time, hint_orders=hint, catalog=catalog)


def explain_infeasible(database_path: str, catalog: Catalog, candidate: list[Rule], new_rule: Rule | None, active: list[Rule]) -> Outcome:
    """The rules cannot all hold. Say which of them are the cause."""
    if new_rule is not None:
        alone = _solve(database_path, [new_rule], None, CHECK_SOLVE_TIME, catalog)
        if alone.status == "INFEASIBLE":
            return Outcome(
                "decline",
                f"This rule cannot be met by any plan: {explain.describe_rule(new_rule, catalog)} No purchase plan satisfies it together with the basic constraints (lead times, minimum order quantities, warehouse capacity).",
            )
    blockers = []
    for rule in candidate:
        if new_rule is not None and rule.id == new_rule.id:
            continue
        rest = [r for r in candidate if r.id != rule.id]
        if _solve(database_path, rest, None, CHECK_SOLVE_TIME, catalog).status in ("OPTIMAL", "FEASIBLE"):
            blockers.append(rule)
    if blockers:
        listed = " ".join(f"{r.id}: {explain.describe_rule(r, catalog)}" for r in blockers)
        names = ", ".join(r.id for r in blockers)
        return Outcome(
            "question",
            f"No plan can satisfy all rules together. The new rule conflicts with the active rule {names}. {listed} "
            f"Should I replace {names} with the new rule?",
        )
    return Outcome("decline", "No plan can satisfy all active rules together, and I could not isolate a single cause.")


def evaluate(
    database_path: str,
    catalog: Catalog,
    active: list[Rule],
    interpretation: Interpretation,
    new_id: str,
    previous: Previous,
    solve_time: float = DEFAULT_SOLVE_TIME,
) -> Outcome:
    """The decision for one interpretation. The reply is a proposal only if a verified plan exists."""
    if interpretation.decision != "proposal":
        return Outcome(interpretation.decision, interpretation.reply or "I need more information to apply this rule.")

    candidate, new_rule, outcome = apply_operation(active, interpretation, new_id, catalog)
    if outcome is not None:
        return outcome

    catalog = catalog_with_rule_data(catalog, candidate)
    if new_rule is not None:
        issues = value_issues(new_rule) + selector_issues(new_rule, catalog)
        if issues:
            return issues_outcome(issues)
    try:
        data, _ = apply_data_changes(catalog, candidate)
    except RuleError as error:
        return issues_outcome(error.issues)

    for conflict in static_conflicts(catalog, data, candidate):
        return conflict_outcome(conflict, catalog, data, candidate, new_rule.id if new_rule else None)

    try:
        result = _solve(database_path, candidate, previous.orders, solve_time, catalog)
        if result.status == "UNKNOWN":
            result = _solve(database_path, candidate, previous.orders, solve_time * 3, catalog)
    except RuleError as error:
        return issues_outcome(error.issues)
    if result.status == "INFEASIBLE":
        return explain_infeasible(database_path, catalog, candidate, new_rule, active)
    if not result.ok:
        return Outcome(
            "decline",
            "I could not find a plan that meets all rules within the time limit, so I cannot promise this rule. "
            "Please try a smaller change, or tell me which rule matters most.",
        )
    problems = verify(database_path, result)
    if problems:
        return Outcome(
            "decline",
            "I found a plan, but my own check says it breaks a rule, so I will not propose it: " + problems[0],
        )

    metrics = explain.plan_metrics(database_path, result.orders, result.data_changes)
    diff = explain.diff_plans(catalog, previous.orders, result.orders, previous.metrics, metrics)
    explanation = explain.explanation(catalog, active, candidate, diff)
    return Outcome(
        "proposal", "", rules=candidate, plan=result, metrics=metrics, diff=diff, explanation=explanation,
        summary=proposal_text(catalog, active, candidate, new_rule, interpretation, diff),
    )


def proposal_text(catalog: Catalog, active: list[Rule], candidate: list[Rule], new_rule: Rule | None, interpretation: Interpretation, diff: dict) -> str:
    by_id = {r.id: r for r in active}
    if interpretation.operation == "remove":
        gone = " ".join(f"{t}: {explain.describe_rule(by_id[t], catalog)}" for t in interpretation.target_rule_ids if t in by_id)
        head = f"I understood: remove the rule {gone}"
    elif interpretation.operation == "replace":
        old = by_id[new_rule.id]
        head = f"I understood: replace rule {new_rule.id} ({explain.describe_rule(old, catalog)}) with: {explain.describe_rule(new_rule, catalog)}"
    else:
        head = f"I understood: {explain.describe_rule(new_rule, catalog)}"
    assumptions = list(new_rule.assumptions) if new_rule else []
    if new_rule is not None and any(
        (c.where.supplier_countries or c.where.product_supplier_countries) for c in new_rule.constraints
    ):
        assumptions += [i.message for i in catalog.audit() if i.kind == "assumption"]
    parts = [head]
    if assumptions:
        parts.append("Assumptions: " + " ".join(dict.fromkeys(assumptions)))
    parts.append(explain.diff_text(catalog, diff, max_lines=3))
    parts.append("Approve to activate.")
    return " ".join(parts)

