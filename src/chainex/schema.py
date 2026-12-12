"""The rule format: general parts that combine in new ways.

A rule is data. It has a list of *constraints* (what the plan must obey) and a
list of *data changes* (values that the rule changes before planning). Every
constraint and data change picks the things it is about with the same
``Where`` selector, so a new rule is a new combination of the same parts, not
new code.

Selector semantics:
- A field that is ``None`` (or an empty list) does not filter.
- Different fields combine with AND. The values inside one list combine with OR.
- ``exclude_*`` fields remove things after the include filters.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProductFilter(Strict):
    """Which products. Fields combine with AND; the values inside one list combine with OR."""

    product_ids: list[int] | None = None
    product_categories: list[str] | None = None
    # Case-insensitive; a product matches when its name contains any of these.
    # Use it for groups that the data does not name, such as "coconut products".
    product_name_contains: list[str] | None = None
    # A product matches when its suppliers are in these countries.
    product_supplier_countries: list[str] | None = None
    # "any": at least one supplier of the product is in a listed country.
    # "all": every supplier is. None: the planner did not say; if it matters, the system asks.
    product_supplier_match: Literal["any", "all"] | None = None
    # Shelf life of the product in days (at most / at least). A missing or wrong shelf life is a data gap.
    product_shelf_life_days_max: int | None = None
    product_shelf_life_days_min: int | None = None
    exclude_product_ids: list[int] | None = None
    exclude_product_categories: list[str] | None = None


class Where(ProductFilter):
    """Which products, suppliers, warehouses and weeks a constraint is about.

    A field that is ``None`` (or an empty list) does not filter. Different
    fields combine with AND; the values inside one list combine with OR;
    ``exclude_*`` fields remove things after the include filters.
    """

    # Remove every product that this filter matches. This is the complement:
    # "all other products" is "all products, excluding those like ...".
    exclude_products_like: ProductFilter | None = None

    # Suppliers
    supplier_ids: list[int] | None = None
    supplier_countries: list[str] | None = None
    exclude_supplier_ids: list[int] | None = None

    # Warehouses
    warehouse_ids: list[int] | None = None
    exclude_warehouse_ids: list[int] | None = None

    # Weeks (calendar weeks of the plan, 1 to 13). An explicit list, a range, or both: they combine with AND.
    weeks: list[int] | None = None
    from_week: int | None = None
    to_week: int | None = None
    exclude_weeks: list[int] | None = None


class Threshold(Strict):
    """A stock level in units, or in days of forecast demand."""

    value: float
    unit: Literal["units", "days"] = "units"


class _Constraint(Strict):
    where: Where = Field(default_factory=Where)
    note: str = ""


class StockMin(_Constraint):
    """Stock must not fall below a level.

    ``when="end"``: the stock at the end of each week (safety stock). It applies
    from the first week in which a new order of the product can arrive, or from
    ``where.from_week`` if that is later. ``when="start"``: the stock at the
    start of the week, after deliveries.
    """

    rule_type: Literal["stock_min"] = "stock_min"
    level: Threshold
    when: Literal["end", "start"] = "end"


class StockMaxOnArrival(_Constraint):
    """In a week in which a new order arrives, the start stock (after deliveries) stays at or below a level."""

    rule_type: Literal["stock_max_on_arrival"] = "stock_max_on_arrival"
    level: Threshold


class OrderLineMax(_Constraint):
    """Each matching order line has at most ``max_units`` units. Zero forbids the order.

    ``unless_start_stock_below`` lifts the limit for a product in a week in
    which its start stock is below the threshold (an exception).
    """

    rule_type: Literal["order_line_max"] = "order_line_max"
    max_units: int = 0
    unless_start_stock_below: Threshold | None = None


class Aggregate(_Constraint):
    """A limit on a total over all matching order lines: units, spend in euros, or number of orders."""

    rule_type: Literal["aggregate"] = "aggregate"
    measure: Literal["quantity", "spend", "orders"]
    op: Literal["<=", ">="]
    value: float
    # If set, the limit is soft: each unit over it costs this many euros.
    penalty_per_unit: float | None = None
    # "total": one limit for all matching weeks together. "week" or "month": the same limit applies to each week or
    # each calendar month on its own (a week belongs to the month of its Monday), for example "at most 1,500 units a week".
    per: Literal["total", "week", "month"] = "total"


class OrderMultiple(_Constraint):
    """Each matching order line is a multiple of this many units."""

    rule_type: Literal["order_multiple"] = "order_multiple"
    multiple: int


class OrderTotalMin(_Constraint):
    """Each order (all matching lines of one supplier, warehouse and week) has at least this many units."""

    rule_type: Literal["order_total_min"] = "order_total_min"
    min_units: int


class LostSalesMax(_Constraint):
    """The matching products, warehouses and weeks lose at most this many units of sales together."""

    rule_type: Literal["lost_sales_max"] = "lost_sales_max"
    max_units: int


class StockValueMax(_Constraint):
    """The value of the stock at the end of each matching week, per matching warehouse, is at most ``max_euros``.

    The value of a unit is the lowest purchase price of its product over all its suppliers (the same price that the
    README uses for the remaining stock, but at 100%).
    """

    rule_type: Literal["stock_value_max"] = "stock_value_max"
    max_euros: float


class CostMax(_Constraint):
    """The total cost of the plan (the README's total cost, with the penalties of soft limits) is at most ``max_euros``.

    ``where`` is ignored: the limit is about the whole plan.
    """

    rule_type: Literal["cost_max"] = "cost_max"
    max_euros: float


Constraint = Annotated[
    StockMin | StockMaxOnArrival | OrderLineMax | Aggregate | OrderMultiple | OrderTotalMin | LostSalesMax | StockValueMax | CostMax,
    Field(discriminator="rule_type"),
]


class _Change(Strict):
    note: str = ""


class CapacityChange(_Change):
    """The capacity of the matching warehouses in the matching weeks."""

    rule_type: Literal["capacity"] = "capacity"
    where: Where = Field(default_factory=Where)
    mode: Literal["set", "multiply"] = "set"
    value: float  # units for "set", a factor for "multiply" (0.4 = 40%)


class PriceChange(_Change):
    """The price of the matching supplier and product pairs, optionally only in some weeks."""

    rule_type: Literal["price"] = "price"
    where: Where = Field(default_factory=Where)
    mode: Literal["set", "multiply"] = "set"
    value: float


class LeadTimeChange(_Change):
    rule_type: Literal["lead_time"] = "lead_time"
    where: Where = Field(default_factory=Where)
    weeks_value: int


class MinOrderQuantityChange(_Change):
    rule_type: Literal["min_order_quantity"] = "min_order_quantity"
    where: Where = Field(default_factory=Where)
    units: int


class DemandChange(_Change):
    """The forecast of the matching products, warehouses and weeks."""

    rule_type: Literal["demand"] = "demand"
    where: Where = Field(default_factory=Where)
    mode: Literal["set", "multiply"] = "multiply"
    value: float


class SupplierCountryChange(_Change):
    """Fills or corrects a master-data value that the planner states, such as a missing country."""

    rule_type: Literal["supplier_country"] = "supplier_country"
    supplier_id: int
    country: str


class LaneChange(_Change):
    """A supplier that offers a product from now on (a new supplier and product pair), or new terms for an existing pair.

    Use it with all three values. For a later start ("first order in week 3") add an ``order_line_max`` with
    ``max_units`` 0 for the earlier weeks.
    """

    rule_type: Literal["lane"] = "lane"
    supplier_id: int
    product_id: int
    price: float
    lead_time_weeks: int
    min_order_quantity: int


DataChange = Annotated[
    CapacityChange | PriceChange | LeadTimeChange | MinOrderQuantityChange | DemandChange | SupplierCountryChange | LaneChange,
    Field(discriminator="rule_type"),
]


class Evidence(Strict):
    """Where in a document a rule comes from."""

    file_name: str | None = None
    quote: str
    note: str | None = None


class Rule(Strict):
    id: str = ""
    name: str = ""
    description: str = ""
    constraints: list[Constraint] = Field(default_factory=list)
    data_changes: list[DataChange] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Interpretation(Strict):
    """What the AI step returns for one message of the planner."""

    # proposal: the rule is clear; the application validates it, plans, and asks the planner to approve.
    # question: the rule is unclear. data_gap: it depends on a missing or wrong value. decline: it cannot be supported.
    decision: Literal["proposal", "question", "data_gap", "decline"]
    # For a question, data_gap or decline: the words for the planner. For a proposal: a short summary.
    reply: str = ""
    operation: Literal["add", "replace", "remove"] = "add"
    # The ids of the active rules to replace or remove.
    target_rule_ids: list[str] = Field(default_factory=list)
    # The new rule for "add" and "replace". None for "remove".
    rule: Rule | None = None
