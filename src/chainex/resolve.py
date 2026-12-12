"""Turn a ``Where`` selector into concrete product, supplier, warehouse and week sets.

The resolver never guesses. When the selector depends on a value that is
missing, or has more than one reasonable meaning, it returns an ``Issue``
that names the cause, and the caller answers with a data gap or a question.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import Catalog, Issue, canonical_country
from .schema import Where


@dataclass
class Selection:
    products: list[int]
    suppliers: list[int]
    warehouses: list[int]
    weeks: list[int]
    issues: list[Issue] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return bool(self.issues)


def _list(values):
    return list(values) if values else None


def resolve_weeks(where: Where, catalog: Catalog) -> tuple[list[int], list[Issue]]:
    issues = []
    plan_weeks = catalog.weeks
    first, last = plan_weeks[0], plan_weeks[-1]
    asked = [*(where.weeks or []), *([where.from_week] if where.from_week else []), *([where.to_week] if where.to_week else [])]
    outside = sorted({week for week in asked if week < first or week > last})
    if outside:
        issues.append(Issue("invalid", f"Week {', '.join(map(str, outside))} is outside the plan (weeks {first} to {last}).", [f"week {outside[0]}"]))
    weeks = set(plan_weeks)
    if where.weeks:
        weeks &= set(where.weeks)
    if where.from_week:
        weeks &= {week for week in plan_weeks if week >= where.from_week}
    if where.to_week:
        weeks &= {week for week in plan_weeks if week <= where.to_week}
    if where.exclude_weeks:
        weeks -= set(where.exclude_weeks)
    return sorted(weeks), issues


def _unknown_ids(kind: str, ids, known, name_of) -> list[Issue]:
    return [Issue("invalid", f"There is no {kind} with id {i}.", [f"{kind} {i}"]) for i in ids or [] if i not in known]


def resolve_suppliers(where: Where, catalog: Catalog) -> tuple[list[int], list[Issue]]:
    issues = _unknown_ids("supplier", [*(where.supplier_ids or []), *(where.exclude_supplier_ids or [])], catalog.data.suppliers, None)
    suppliers = set(catalog.data.suppliers)
    if where.supplier_ids:
        suppliers &= set(where.supplier_ids)
    if where.supplier_countries:
        wanted = {canonical_country(c) for c in where.supplier_countries}
        matched = set()
        for supplier_id in suppliers:
            country = catalog.supplier_country(supplier_id)
            if country is None:
                name = catalog.supplier_name(supplier_id)
                issues.append(Issue("data_gap", f"Your rule covers suppliers in {', '.join(sorted(wanted))}. The country of supplier {name} is missing, so I cannot tell whether the rule covers it.", [name]))
            elif country in wanted:
                matched.add(supplier_id)
        suppliers = matched
    if where.exclude_supplier_ids:
        suppliers -= set(where.exclude_supplier_ids)
    return sorted(suppliers), issues


def resolve_warehouses(where: Where, catalog: Catalog) -> tuple[list[int], list[Issue]]:
    issues = _unknown_ids("warehouse", [*(where.warehouse_ids or []), *(where.exclude_warehouse_ids or [])], catalog.data.warehouses, None)
    warehouses = set(catalog.data.warehouses)
    if where.warehouse_ids:
        warehouses &= set(where.warehouse_ids)
    if where.exclude_warehouse_ids:
        warehouses -= set(where.exclude_warehouse_ids)
    return sorted(warehouses), issues


def resolve_products(where: Where, catalog: Catalog) -> tuple[list[int], list[Issue]]:
    issues = _unknown_ids("product", [*(where.product_ids or []), *(where.exclude_product_ids or [])], catalog.data.products, None)
    products = set(catalog.data.products)
    if where.product_ids:
        products &= set(where.product_ids)
    if where.product_categories:
        written = {c.strip().lower(): c.strip() for c in where.product_categories}
        categories = set(written)
        known = {p["category"].lower() for p in catalog.data.products.values()}
        for missing in sorted(categories - known):
            issues.append(Issue("invalid", f"There is no product category '{written[missing]}'. The categories are {', '.join(sorted({p['category'] for p in catalog.data.products.values()}))}.", [written[missing]]))
        products = {p for p in products if catalog.data.products[p]["category"].lower() in categories}
    if where.product_name_contains:
        needles = [n.strip().lower() for n in where.product_name_contains if n.strip()]
        found = {p for p in products if any(n in catalog.product_name(p).lower() for n in needles)}
        if not found:
            issues.append(Issue("invalid", f"No product name contains {', '.join(repr(n) for n in where.product_name_contains)}.", list(where.product_name_contains)))
        products = found
    if where.product_shelf_life_days_max is not None or where.product_shelf_life_days_min is not None:
        bad = sorted(p for p in products if not (catalog.shelf_life_days.get(p) or 0) > 0)
        if bad:
            names = [catalog.product_name(p) for p in bad]
            issues.append(Issue("data_gap", f"The shelf life of {', '.join(names)} is missing or wrong ({catalog.shelf_life_days.get(bad[0])} days), so I cannot tell whether it counts.", names))
        products -= set(bad)
        if where.product_shelf_life_days_max is not None:
            products = {p for p in products if catalog.shelf_life_days[p] <= where.product_shelf_life_days_max}
        if where.product_shelf_life_days_min is not None:
            products = {p for p in products if catalog.shelf_life_days[p] >= where.product_shelf_life_days_min}
    if where.product_supplier_countries:
        products, country_issues = _filter_by_supplier_country(products, where, catalog)
        issues += country_issues
    if where.exclude_product_ids:
        products -= set(where.exclude_product_ids)
    if where.exclude_product_categories:
        excluded = {c.strip().lower() for c in where.exclude_product_categories}
        products = {p for p in products if catalog.data.products[p]["category"].lower() not in excluded}
    like = getattr(where, "exclude_products_like", None)
    if like is not None:
        # Issues of the inner selector count: "all others" depends on what "those" are.
        inner, inner_issues = resolve_products(like, catalog)
        issues += inner_issues
        products -= set(inner)
    return sorted(products), issues


def _filter_by_supplier_country(products: set[int], where: Where, catalog: Catalog) -> tuple[set[int], list[Issue]]:
    """Products by the country of their suppliers. A product with a supplier of unknown country, or with suppliers in and outside the countries, needs a decision."""
    wanted = {canonical_country(c) for c in where.product_supplier_countries}
    issues, matched = [], set()
    unknown_country_suppliers: dict[int, list[str]] = {}
    mixed: dict[int, tuple[list[str], list[str]]] = {}
    for product_id in sorted(products):
        inside, outside, unknown = [], [], []
        for supplier_id in catalog.product_suppliers(product_id):
            country = catalog.supplier_country(supplier_id)
            name = catalog.supplier_name(supplier_id)
            (unknown if country is None else inside if country in wanted else outside).append(name)
        if unknown:
            unknown_country_suppliers[product_id] = unknown
            # A supplier in the countries would settle "any" for this product.
            if inside and where.product_supplier_match == "any":
                matched.add(product_id)
            continue
        if inside and outside and where.product_supplier_match is None:
            mixed[product_id] = (inside, outside)
            continue
        if where.product_supplier_match == "all":
            ok = bool(inside) and not outside
        else:
            ok = bool(inside)
        if ok:
            matched.add(product_id)
    if unknown_country_suppliers:
        suppliers = sorted({s for names in unknown_country_suppliers.values() for s in names})
        products_named = [catalog.product_name(p) for p in unknown_country_suppliers]
        issues.append(Issue(
            "data_gap",
            f"The country of {', '.join(suppliers)} is missing, so I cannot tell where {', '.join(products_named)} come from.",
            [*suppliers, *products_named],
        ))
    if mixed:
        examples = "; ".join(f"{catalog.product_name(p)} (from {', '.join(i)} and {', '.join(o)})" for p, (i, o) in list(mixed.items())[:3])
        issues.append(Issue(
            "ambiguous",
            f"Some products have suppliers in {', '.join(sorted(wanted))} and elsewhere: {examples}. "
            "Should a product count when at least one supplier is there, or only when all suppliers are?",
            [catalog.product_name(p) for p in mixed],
        ))
    return matched, issues


def resolve(where: Where, catalog: Catalog) -> Selection:
    products, product_issues = resolve_products(where, catalog)
    suppliers, supplier_issues = resolve_suppliers(where, catalog)
    warehouses, warehouse_issues = resolve_warehouses(where, catalog)
    weeks, week_issues = resolve_weeks(where, catalog)
    return Selection(products, suppliers, warehouses, weeks, [*product_issues, *supplier_issues, *warehouse_issues, *week_issues])
