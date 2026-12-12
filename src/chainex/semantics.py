"""The definitions of the README, as functions of the planning data.

They take the data *after* the active rules changed it, because the README says
that all calculations use the changed values (a changed demand changes what
"30 days of stock" means, a changed lead time changes the first arrival week).
"""

from __future__ import annotations

import math
from datetime import timedelta

from . import planner


def total_forecast(data: planner.Data, product_id: int, warehouse_id: int) -> int:
    return sum(data.demand.get((product_id, warehouse_id, week), 0) for week in data.weeks)


def days_to_units(data: planner.Data, days: float, product_id: int, warehouse_id: int, *, round_up: bool = True) -> int:
    """Units that make ``days`` of stock.

    A stock S has at least N days when S * 91 >= N * (sum of the weekly forecasts).
    The smallest such stock is ceil(N * total / 91). For an upper limit use
    ``round_up=False``: the largest stock that is at most N days is floor(...).
    """
    exact = days * total_forecast(data, product_id, warehouse_id) / 91
    # Guard against float noise such as 29.999999999999996 for an exact integer.
    nearest = round(exact)
    if abs(exact - nearest) < 1e-9:
        return int(nearest)
    return int(math.ceil(exact) if round_up else math.floor(exact))


def level_to_units(data: planner.Data, value: float, unit: str, product_id: int, warehouse_id: int, *, round_up: bool = True) -> int:
    if unit == "days":
        return days_to_units(data, value, product_id, warehouse_id, round_up=round_up)
    nearest = round(value)
    if abs(value - nearest) < 1e-9:
        return int(nearest)
    return int(math.ceil(value) if round_up else math.floor(value))


def first_arrival_week(data: planner.Data, product_id: int) -> int | None:
    """The first week in which a new order of the product can arrive: 1 + the shortest usable lead time."""
    lead_times = [lane["lead_time_weeks"] for (_, p), lane in data.lanes.items() if p == product_id]
    return 1 + min(lead_times) if lead_times else None


def week_month(data: planner.Data, week: int) -> tuple[int, int]:
    """The calendar month (year, month) of a plan week. A week belongs to the month of its Monday."""
    monday = data.planning_start + timedelta(days=7 * (week - 1))
    return monday.year, monday.month


def period_groups(data: planner.Data, weeks: list[int], per: str) -> list[list[int]]:
    """Split weeks into the groups that a "per week" or "per month" limit applies to. "total" is one group."""
    if per == "total":
        return [sorted(weeks)] if weeks else []
    groups: dict = {}
    for week in sorted(weeks):
        groups.setdefault(week if per == "week" else week_month(data, week), []).append(week)
    return list(groups.values())


def price_in_week(lane: dict, week: int) -> float:
    return lane.get("price_by_week", {}).get(week, lane["price"])
