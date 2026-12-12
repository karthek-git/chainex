"""Bonus track A: the rules nobody wrote down.

The planners never stated these rules. They only changed or rejected the software's suggestions, week after week.
This module reads the log of those suggestions and looks for patterns that a rule can express. It is plain
statistics, no AI, so the same log always gives the same patterns and every number can be checked by hand.

Each pattern comes with its evidence: how many rows support it and how many speak against it, and a sample of the
rows. A pattern becomes a *proposal* (a typed rule that the planner can approve) only when it is strong enough and
repeats. Everything else is listed as *not proposed*, with the reason, because a good system does not turn one-time
decisions into rules. Nothing here activates a rule: the planner approves each proposal in the normal way.
"""

from __future__ import annotations

import csv
import datetime as dt
import statistics
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..catalog import Catalog
from ..schema import Evidence, OrderLineMax, OrderMultiple, Rule, Where

LOG_FILE = "suggestion_log.csv"

# A pattern needs at least this many observations, and the share that follows it must be at least this high.
MIN_ROWS = 20
MIN_SHARE = 0.95
# The multiples that planners might round to. A larger multiple is preferred when it also holds.
MULTIPLES = [100, 200, 250, 400, 500, 600, 800, 1000, 1200, 1500, 2000, 2500, 5000]
# A closure needs to repeat in at least this many different years.
MIN_YEARS = 2


@dataclass
class Row:
    id: int
    date: dt.date
    supplier: int
    product: int
    warehouse: int
    suggested: int
    action: str
    final: int | None
    comment: str
    order_id: int | None = None  # the row of Purchase_Order that this suggestion became

    @property
    def iso(self) -> tuple[int, int]:
        year, week, _ = self.date.isocalendar()
        return year, week


@dataclass
class Pattern:
    id: str
    kind: str  # order_multiple | closure | cap | scattered
    status: str  # proposed | not_proposed
    title: str
    summary: str
    support: int = 0
    against: int = 0
    confidence: str = ""  # high | medium | low ("" for a pattern that is not proposed)
    sample_ids: list[int] = field(default_factory=list)  # a few SuggestionIds, to look the rows up
    in_horizon: bool = True  # whether the rule can change the 13 planned weeks
    reason: str = ""  # why it is not proposed, or why it cannot change this plan
    notes: list[str] = field(default_factory=list)
    rule: dict | None = None  # the typed rule, ready for the normal approval flow

    def to_json(self) -> dict:
        return asdict(self)


def load_log(path: str | Path) -> list[Row]:
    rows = []
    with open(path, newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            final = record["FinalQuantity"].strip()
            rows.append(Row(
                int(record["SuggestionId"]), dt.date.fromisoformat(record["SuggestedOrderDate"]), int(record["SupplierId"]),
                int(record["ProductId"]), int(record["WarehouseId"]), int(record["SuggestedQuantity"]), record["PlannerAction"].strip(),
                int(final) if final else None, record["Comment"].strip(),
                int(record["PurchaseOrderId"]) if record.get("PurchaseOrderId", "").strip() else None,
            ))
    return rows


def confirmed_by_orders(rows: list[Row], database_path: str) -> set[int]:
    """SuggestionIds whose order exists in the order database with the same supplier, product, warehouse and quantity."""
    import sqlite3

    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    try:
        orders = {row[0]: row[1:] for row in connection.execute("SELECT Id, SupplierId, ProductId, WarehouseId, Quantity FROM Purchase_Order")}
    except sqlite3.Error:
        return set()
    finally:
        connection.close()
    return {r.id for r in rows if r.order_id is not None and orders.get(r.order_id) == (r.supplier, r.product, r.warehouse, r.final)}


def _kept(rows: list[Row]) -> list[Row]:
    return [r for r in rows if r.final is not None]


def _confidence(support: int, against: int, years: int = 2) -> str:
    share = support / (support + against) if support + against else 0
    if against == 0 and support >= 30:
        return "high"
    if share >= 0.95 and support >= 8 and years >= 2:
        return "medium"
    return "low"


# --- pattern 1: planners round every order to a multiple ------------------------------------------------------------


def order_multiples(rows: list[Row], catalog: Catalog, confirmed: set[int] | None = None) -> tuple[list[Pattern], set[int]]:
    patterns, claimed = [], set()
    for supplier_id in sorted({r.supplier for r in rows}):
        kept = _kept([r for r in rows if r.supplier == supplier_id])
        if len(kept) < MIN_ROWS:
            continue
        # The largest multiple that (almost) all final quantities follow...
        holding = [m for m in MULTIPLES if sum(r.final % m == 0 for r in kept) / len(kept) >= MIN_SHARE]
        if not holding:
            continue
        multiple = max(holding)
        # ...and that the software did not already suggest, so that the planners must have done it.
        already = sum(r.suggested % multiple == 0 for r in kept) / len(kept)
        if already > 0.5:
            continue
        follow = [r for r in kept if r.final % multiple == 0]
        against = [r for r in kept if r.final % multiple]
        rounded = [r for r in kept if r.suggested % multiple and r.final % multiple == 0]
        pallet_notes = Counter(r.comment for r in rounded if r.comment)
        real = [r for r in follow if confirmed and r.id in confirmed]
        name = catalog.supplier_name(supplier_id)
        rule = Rule(
            name=f"{name}: order in multiples of {multiple:,}",
            description=f"Each order line to {name} is a multiple of {multiple:,} units.",
            constraints=[OrderMultiple(where=Where(supplier_ids=[supplier_id]), multiple=multiple)],
            assumptions=[f"The rule applies to every product of {name} and to both warehouses, as the log shows no exception."],
            evidence=[Evidence(
                file_name=LOG_FILE,
                quote=f"{len(follow)} of {len(kept)} final quantities for {name} are multiples of {multiple:,}; "
                      f"the software suggested a multiple in only {len(kept) - len([r for r in kept if r.suggested % multiple])} of them.",
                note=f"{len(rounded)} suggestions were changed to the next multiple.",
            )],
        )
        notes = [f"The software suggested a multiple of {multiple:,} for only {already:.0%} of these orders, so the planners rounded them up themselves."]
        if confirmed is not None:
            notes.append(f"{len(real)} of the {len(follow)} orders were checked against the order database: supplier, product, warehouse and quantity are the same.")
        if pallet_notes:
            comment, count = pallet_notes.most_common(1)[0]
            notes.append(f"{count} of the changes carry the comment \"{comment}\".")
        patterns.append(Pattern(
            id="", kind="order_multiple", status="proposed",
            title=f"{name} is always ordered in multiples of {multiple:,}",
            summary=f"{len(follow)} of {len(kept)} orders to {name} are multiples of {multiple:,} units; {len(rounded)} were rounded up by a planner.",
            support=len(follow), against=len(against), confidence=_confidence(len(follow), len(against)),
            sample_ids=[r.id for r in rounded[:8]], notes=notes, rule=rule.model_dump(mode="json", exclude_none=True),
        ))
        claimed |= {r.id for r in rounded}
    return patterns, claimed


# --- pattern 2: a supplier is closed in the same weeks every year -------------------------------------------------


def plan_week_of(catalog: Catalog, iso_week: int) -> int | None:
    """The plan week that has the given ISO week of the year, or None if it is not one of the planned weeks."""
    start = catalog.data.planning_start
    monday = dt.date.fromisocalendar(start.isocalendar()[0], iso_week, 1)
    week = (monday - start).days // 7 + 1
    return week if week in catalog.data.weeks else None


def closures(rows: list[Row], catalog: Catalog) -> tuple[list[Pattern], set[int]]:
    patterns, claimed = [], set()
    for supplier_id in sorted({r.supplier for r in rows}):
        mine = [r for r in rows if r.supplier == supplier_id]
        by_week: dict[tuple[int, int], list[Row]] = defaultdict(list)
        for row in mine:
            by_week[row.iso].append(row)
        # An ISO week of the year counts when every suggestion in it was rejected, in at least two different years,
        # and no suggestion in that week of any year was accepted or changed.
        weeks = sorted({week for (_, week) in by_week})
        closed = []
        for week in weeks:
            in_week = [(year, rs) for (year, w), rs in by_week.items() if w == week]
            rejected_years = [year for year, rs in in_week if all(r.action == "rejected" for r in rs)]
            spoken_against = [r for _, rs in in_week for r in rs if r.action != "rejected"]
            if len(rejected_years) >= MIN_YEARS and not spoken_against:
                closed.append(week)
        for window in _runs(closed):
            support = [r for week in window for (_, w), rs in by_week.items() if w == week for r in rs]
            years = sorted({r.date.year for r in support})
            name = catalog.supplier_name(supplier_id)
            plan_weeks = [w for w in (plan_week_of(catalog, week) for week in window) if w is not None]
            label = f"week {window[0]}" if len(window) == 1 else f"weeks {window[0]} to {window[-1]}"
            year = catalog.data.planning_start.isocalendar()[0]
            first_day, last_day = dt.date.fromisocalendar(year, window[0], 1), dt.date.fromisocalendar(year, window[-1], 7)
            when = f"{first_day:%d %b} to {last_day:%d %b}"
            comments = Counter(r.comment for r in support if r.comment)
            notes = [f"Every one of the {len(support)} suggestions in {label} of the year was rejected, in {len(years)} different years ({', '.join(map(str, years))})."]
            if comments:
                notes.append("The planners wrote: " + "; ".join(f"\"{c}\" ({n}x)" for c, n in comments.most_common(3)) + ".")
            notes.append(
                "The log only shows the weeks in which the software made a suggestion, so the real closure may be longer. "
                "Only the weeks that the log proves are blocked."
            )
            pattern = Pattern(
                id="", kind="closure", status="proposed",
                title=f"No orders to {name} in {label} of the year ({when} {year})",
                summary=f"{len(support)} suggestions to {name} in {label} were all rejected, in {len(years)} years. None was accepted.",
                support=len(support), against=0, confidence=_confidence(len(support), 0, len(years)),
                sample_ids=[r.id for r in support[:8]], notes=notes,
            )
            if plan_weeks:
                rule = Rule(
                    name=f"{name} closed in {label}",
                    description=f"No orders to {name} in plan {'week' if len(plan_weeks) == 1 else 'weeks'} {', '.join(map(str, plan_weeks))}.",
                    constraints=[OrderLineMax(where=Where(supplier_ids=[supplier_id], weeks=plan_weeks), max_units=0)],
                    assumptions=[
                        f"{label.capitalize()} of the year is plan {'week' if len(plan_weeks) == 1 else 'weeks'} {', '.join(map(str, plan_weeks))} "
                        f"(week 1 starts on {catalog.data.planning_start:%d %B %Y}).",
                    ],
                    evidence=[Evidence(file_name=LOG_FILE, quote=f"{len(support)} of {len(support)} suggestions to {name} in {label} were rejected, in {len(years)} years.")],
                )
                pattern.rule = rule.model_dump(mode="json", exclude_none=True)
            else:
                pattern.in_horizon = False
                pattern.reason = (
                    f"{label.capitalize()} of the year is outside the 13 planned weeks "
                    f"({catalog.data.planning_start:%d %b} to {catalog.data.planning_start + dt.timedelta(days=7 * len(catalog.data.weeks) - 1):%d %b %Y}), "
                    "so this rule cannot change the plan now. It is kept as a finding for the next planning period."
                )
            patterns.append(pattern)
            claimed |= {r.id for r in support}
    return patterns, claimed


def _runs(numbers: list[int]) -> list[list[int]]:
    """[7, 8, 33] -> [[7, 8], [33]]."""
    runs: list[list[int]] = []
    for number in sorted(numbers):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return runs


# --- pattern 3, checked and not found: a cap on the order size ----------------------------------------------------


def cap_on_order_size(rows: list[Row]) -> Pattern:
    """Do planners cut large suggestions down to a common ceiling? A cap would show as many reductions to the same top."""
    kept = _kept(rows)
    reduced = [r for r in kept if r.final < r.suggested]
    biggest = max(r.final for r in kept)
    above_5000 = sum(r.final > 5000 for r in kept)
    ceiling = max((r.final for r in reduced), default=0)
    # A cap exists when reductions are common and none of the other orders goes above the ceiling that they reach.
    untouched_above = sum(r.final > ceiling for r in kept if r not in reduced)
    found = len(reduced) >= 10 and untouched_above == 0
    return Pattern(
        id="", kind="cap", status="not_proposed",
        title="No cap on the size of an order",
        summary=(
            f"Planners cut only {len(reduced)} of {len(kept)} orders below the suggestion. "
            f"The largest order that they placed has {biggest:,} units, and {above_5000} orders have more than 5,000 units."
        ),
        support=len(reduced), against=above_5000,
        reason=(
            "A cap would show as many suggestions cut down to the same ceiling, with no larger order anywhere. "
            "Large orders are accepted as they are, so a rule like \"never more than 5,000 units\" would be invented, not found."
            if not found else "A possible cap, but it needs a person to judge."
        ),
        sample_ids=[r.id for r in reduced[:8]],
    )


# --- everything that is not a pattern ------------------------------------------------------------------------------


def _why_not_a_rule(subset: list[Row], rows: list[Row]) -> tuple[str, int]:
    """The reason that a group of rows with the same comment is not proposed, and how many rows speak against a rule."""
    suppliers = {r.supplier for r in subset}
    calendar_months = sorted({r.date.month for r in subset})
    sizes = [(r.final - r.suggested) / r.suggested for r in subset if r.final is not None and r.suggested]
    if len(subset) < 5:
        return "Too few rows, and not in the same place every time, to call it a pattern.", 0
    if len(calendar_months) <= 3 and len(suppliers) >= 2 and sizes:
        names = ", ".join(dt.date(2000, m, 1).strftime("%B") for m in calendar_months)
        # How many suggestions of the same suppliers in the same months went through unchanged?
        unchanged = [r for r in rows if r.supplier in suppliers and r.date.month in calendar_months and r.action == "accepted"]
        share = len(subset) / (len(subset) + len(unchanged))
        size = (
            f"a similar size ({min(sizes):+.0%} to {max(sizes):+.0%})" if max(sizes) - min(sizes) <= 0.05
            else f"very different sizes ({min(sizes):+.0%} to {max(sizes):+.0%})"
        )
        return (
            f"These cluster in {names}, so they may reflect a season, and the change has {size}. But only {share:.0%} of the "
            f"suggestions of these suppliers in those months were changed ({len(unchanged)} went through unchanged), so it is not a habit "
            "that a rule could apply to every order. It is also outside the planned weeks. It is listed for your judgement, not proposed."
        ), len(unchanged)
    return (
        "One-time decisions: the same reason appears again and again, but never for the same supplier, product or season, "
        "so there is nothing for a rule to say."
    ), 0


def one_time_decisions(rows: list[Row], catalog: Catalog, claimed: set[int]) -> list[Pattern]:
    """Changes and rejections that no pattern explains. They are listed with the reason that they are not rules."""
    left = [r for r in rows if r.id not in claimed]
    patterns = []
    comments = Counter(r.comment for r in left if r.comment)
    for comment, count in comments.most_common():
        subset = [r for r in left if r.comment == comment]
        suppliers = {r.supplier for r in subset}
        months = {(r.date.year, r.date.month) for r in subset}
        actions = Counter(r.action for r in subset)
        reason, against = _why_not_a_rule(subset, rows)
        spread = f"{len(suppliers)} supplier{'s' if len(suppliers) != 1 else ''} and {len(months)} different month{'s' if len(months) != 1 else ''}"
        patterns.append(Pattern(
            id="", kind="scattered", status="not_proposed", title=f"\"{comment}\" ({count} rows)",
            summary=f"{count} rows ({', '.join(f'{n} {a}' for a, n in actions.most_common())}), spread over {spread}.",
            support=count, against=against,
            reason=reason,
            sample_ids=[r.id for r in subset[:8]],
        ))
    silent = [r for r in left if not r.comment and r.action != "accepted"]
    if silent:
        up = [r for r in silent if r.final is not None and r.final > r.suggested]
        down = [r for r in silent if r.final is not None and r.final < r.suggested]
        rejected = [r for r in silent if r.action == "rejected"]
        change = [(r.final - r.suggested) / r.suggested for r in up + down]
        patterns.append(Pattern(
            id="", kind="scattered", status="not_proposed", title=f"Other changes without a comment ({len(silent)} rows)",
            summary=(
                f"{len(up)} raised, {len(down)} lowered, {len(rejected)} rejected. "
                + (f"The typical change is {statistics.median(change):+.0%}, over {len({r.supplier for r in silent})} suppliers." if change else "")
            ),
            support=len(silent), against=0,
            reason="No supplier, product, warehouse or season stands out, so these are the planners' individual judgement.",
            sample_ids=[r.id for r in silent[:8]],
        ))
    return patterns


# --- all patterns -----------------------------------------------------------------------------------------------


def mine(rows: list[Row], catalog: Catalog, database_path: str | None = None) -> list[Pattern]:
    """All findings, proposed ones first. Ids are A1, A2, ... in that order.

    With ``database_path`` the final quantities are also checked against the real orders in the database."""
    confirmed = confirmed_by_orders(rows, database_path) if database_path else None
    multiples, claimed_a = order_multiples(rows, catalog, confirmed)
    closed, claimed_b = closures(rows, catalog)
    proposed = multiples + closed
    others = [cap_on_order_size(rows), *one_time_decisions(rows, catalog, claimed_a | claimed_b)]
    ordered = sorted(proposed, key=lambda p: (not p.in_horizon, p.kind != "order_multiple", -p.support)) + others
    for number, pattern in enumerate(ordered, 1):
        pattern.id = f"A{number}"
        if pattern.rule is not None:
            pattern.rule["id"] = ""  # the session assigns the id when the planner reviews it
    return ordered


def log_path(kit_dir: Path) -> Path:
    return kit_dir / "bonus" / "a_planner_changes" / LOG_FILE
