"""The data catalog: the database as the rule layer sees it, with its gaps and errors made visible.

The planning program drops what it cannot use (for example a supplier lane
without a lead time). The rule layer must not: when a rule depends on a gap, it
has to say so. This module keeps the raw values and lists the gaps.
"""

from __future__ import annotations

import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

KIT = Path(__file__).resolve().parents[2] / "challenge"  # the starter kit, never modified: tests/, data/, examples/

from . import planner, semantics  # noqa: E402

# Country names and codes that mean the same country. The first entry is the
# canonical name. A value that needed this table is reported as an assumption.
_COUNTRY_ALIASES = {
    "Thailand": ["th", "tha", "thai", "thailand"],
    "Germany": ["de", "deu", "ger", "germany", "deutschland"],
    "Poland": ["pl", "pol", "poland", "polska"],
    "Spain": ["es", "esp", "spain", "espana", "españa"],
    "Vietnam": ["vn", "vnm", "vietnam", "viet nam"],
    "Italy": ["it", "ita", "italy"],
    "France": ["fr", "fra", "france"],
    "Netherlands": ["nl", "nld", "netherlands", "holland"],
    "China": ["cn", "chn", "china"],
    "India": ["in", "ind", "india"],
    "Indonesia": ["id", "idn", "indonesia"],
    "Turkey": ["tr", "tur", "turkey", "türkiye"],
    "United Kingdom": ["uk", "gb", "gbr", "united kingdom", "great britain"],
    "United States": ["us", "usa", "united states"],
    "Brazil": ["br", "bra", "brazil"],
    "Portugal": ["pt", "prt", "portugal"],
    "Greece": ["gr", "grc", "greece"],
    "Austria": ["at", "aut", "austria"],
    "Belgium": ["be", "bel", "belgium"],
    "Denmark": ["dk", "dnk", "denmark"],
    "Sweden": ["se", "swe", "sweden"],
}
_ALIAS_TO_COUNTRY = {alias: name for name, aliases in _COUNTRY_ALIASES.items() for alias in aliases}


def canonical_country(value: str | None) -> str | None:
    """The canonical country name, or None when the value is empty. An unknown value is returned as written."""
    if value is None or not value.strip():
        return None
    return _ALIAS_TO_COUNTRY.get(value.strip().lower(), value.strip())


@dataclass
class Issue:
    """Something the planner must hear about before a rule can be applied.

    kind: "data_gap" (a value is missing or wrong), "ambiguous" (the rule has
    more than one reasonable meaning) or "invalid" (the rule cannot hold).
    ``mention`` lists names that the reply text should contain, so that the
    planner sees which product, supplier or value is the cause.
    """

    kind: str
    message: str
    mention: list[str] = field(default_factory=list)


@dataclass
class Catalog:
    data: planner.Data
    shelf_life_days: dict[int, int | None]
    # Every supplier-product pair of the database, also those without a lead time.
    all_lanes: dict[tuple[int, int], dict]
    # Master-data values that the planner stated, such as {supplier id: country}.
    country_overrides: dict[int, str] = field(default_factory=dict)

    # --- loading -------------------------------------------------------------

    @staticmethod
    def load(database_path: str, country_overrides: dict[int, str] | None = None) -> "Catalog":
        data = planner.load_data(database_path)
        connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        shelf_life = {row["Id"]: row["ShelfLifeDays"] for row in connection.execute("SELECT Id, ShelfLifeDays FROM Product")}
        all_lanes = {
            (row["SupplierId"], row["ProductId"]): {
                "price": row["Price"], "lead_time_weeks": row["LeadTimeWeeks"], "min_order_quantity": row["MinOrderQuantity"],
            }
            for row in connection.execute("SELECT * FROM Supplier_Product")
        }
        connection.close()
        return Catalog(data, shelf_life, all_lanes, dict(country_overrides or {}))

    # --- lookups -------------------------------------------------------------

    @property
    def weeks(self) -> list[int]:
        return self.data.weeks

    def product_name(self, product_id: int) -> str:
        return self.data.products[product_id]["name"]

    def supplier_name(self, supplier_id: int) -> str:
        return self.data.suppliers[supplier_id]["name"]

    def warehouse_name(self, warehouse_id: int) -> str:
        return self.data.warehouses[warehouse_id]["name"]

    def supplier_country(self, supplier_id: int) -> str | None:
        """The canonical country of a supplier, using what the planner stated if the data has none."""
        if supplier_id in self.country_overrides:
            return canonical_country(self.country_overrides[supplier_id])
        return canonical_country(self.data.suppliers[supplier_id]["country"])

    def raw_country(self, supplier_id: int) -> str | None:
        return self.data.suppliers[supplier_id]["country"]

    def product_suppliers(self, product_id: int) -> list[int]:
        """All suppliers that offer the product, including lanes the planner cannot use."""
        return sorted(supplier_id for (supplier_id, lane_product) in self.all_lanes if lane_product == product_id)

    def first_arrival_week(self, product_id: int) -> int | None:
        return semantics.first_arrival_week(self.data, product_id)

    def total_forecast(self, product_id: int, warehouse_id: int) -> int:
        return semantics.total_forecast(self.data, product_id, warehouse_id)

    def days_to_units(self, days: float, product_id: int, warehouse_id: int, *, round_up: bool = True) -> int:
        return semantics.days_to_units(self.data, days, product_id, warehouse_id, round_up=round_up)

    # --- data quality ---------------------------------------------------------

    def audit(self) -> list[Issue]:
        """All gaps and errors in the data that a rule might depend on."""
        issues = []
        for supplier_id, supplier in self.data.suppliers.items():
            raw = supplier["country"]
            if supplier_id in self.country_overrides:
                continue
            if raw is None or not raw.strip():
                issues.append(Issue("data_gap", f"The country of supplier {supplier['name']} is missing.", [supplier["name"]]))
            elif canonical_country(raw) != raw.strip():
                issues.append(Issue(
                    "assumption",
                    f"The country of supplier {supplier['name']} is written as '{raw}'. I read it as {canonical_country(raw)}.",
                    [supplier["name"], raw],
                ))
        for (supplier_id, product_id), lane in sorted(self.all_lanes.items()):
            where = f"{self.supplier_name(supplier_id)} / {self.product_name(product_id)}"
            if lane["lead_time_weeks"] is None:
                issues.append(Issue("data_gap", f"The lead time of {where} is missing.", [self.supplier_name(supplier_id), self.product_name(product_id)]))
            elif lane["lead_time_weeks"] < 0:
                issues.append(Issue("data_gap", f"The lead time of {where} is negative.", [self.supplier_name(supplier_id), self.product_name(product_id)]))
            if lane["price"] is None or lane["price"] <= 0:
                issues.append(Issue("data_gap", f"The price of {where} is missing or not positive.", [self.supplier_name(supplier_id), self.product_name(product_id)]))
            if lane["min_order_quantity"] is None or lane["min_order_quantity"] <= 0:
                issues.append(Issue("data_gap", f"The minimum order quantity of {where} is missing or not positive.", [self.supplier_name(supplier_id), self.product_name(product_id)]))
        for product_id, days in self.shelf_life_days.items():
            if days is None or days <= 0:
                issues.append(Issue("data_gap", f"The shelf life of {self.product_name(product_id)} is missing or not positive ({days}).", [self.product_name(product_id)]))
        return issues
