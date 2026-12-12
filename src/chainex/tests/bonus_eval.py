"""How well does the language model read track B? It is compared with the correct answers in ``reference_signals``.

    python -m chainex.tests.bonus_eval            # calls the model: needs OPENAI_API_KEY (or .env)

A rule is compared by what it does, not by its wording: each constraint and data change becomes a "fingerprint" with the
suppliers, products, warehouses and weeks that its selector resolves to. Two rules that do the same thing match even
if the model writes the weeks as a list or as a range.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SRC))

import chainex  # noqa: E402,F401
from chainex.bonus import signals  # noqa: E402
from chainex.catalog import Catalog  # noqa: E402
from chainex.resolve import resolve  # noqa: E402
from chainex.schema import Rule  # noqa: E402
from chainex.tests.reference_signals import ReferenceAnalyst, gold_candidates  # noqa: E402

KIT = SRC.parent / "challenge"
BONUS = KIT / "bonus" / "b_external_signal"

# What is an acceptable risk level for each news item (two levels where reasonable people differ).
ACCEPTABLE = {
    "2027-01-04_cocoa_record.md": {"none"}, "2027-01-05_packaging_regulation.md": {"none"},
    "2027-01-05_thai_coconut_harvest.md": {"high"}, "2027-01-06_spanish_olive_oil.md": {"low", "medium"},
    "2027-01-07_retail_sales.md": {"none"}, "2027-01-08_vendimora_app.md": {"none", "low"},
}


def _where(where, catalog: Catalog) -> tuple:
    selection = resolve(where, catalog)
    universe = (set(catalog.data.suppliers), set(catalog.data.products), set(catalog.data.warehouses), set(catalog.data.weeks))
    parts = (selection.suppliers, selection.products, selection.warehouses, selection.weeks)
    return tuple("all" if set(p) == u else tuple(sorted(p)) for p, u in zip(parts, universe))


def fingerprints(rule: Rule, catalog: Catalog) -> set[tuple]:
    """What the rule does, as a set of comparable tuples."""
    prints = set()
    for c in rule.constraints:
        base = (c.rule_type, _where(c.where, catalog))
        if c.rule_type == "aggregate":
            prints.add((*base, c.measure, c.op, c.value, c.per, c.penalty_per_unit))
        elif c.rule_type == "order_multiple":
            prints.add((*base, c.multiple))
        elif c.rule_type == "order_line_max":
            prints.add((*base, c.max_units, c.unless_start_stock_below is not None))
        else:
            prints.add((*base, json.dumps(c.model_dump(exclude={"where", "note", "rule_type"}, mode="json"), sort_keys=True)))
    for d in rule.data_changes:
        if d.rule_type == "lane":
            prints.add(("lane", d.supplier_id, d.product_id, d.price, d.lead_time_weeks, d.min_order_quantity))
        elif d.rule_type == "supplier_country":
            prints.add(("country", d.supplier_id, d.country))
        else:
            where = _where(d.where, catalog)
            value = getattr(d, "value", None) if d.rule_type != "lead_time" else d.weeks_value
            prints.add((d.rule_type, where, getattr(d, "mode", None), value if value is not None else getattr(d, "units", None)))
    return prints


def evaluate_triage(analyst, catalog: Catalog) -> list[dict]:
    news = signals.load_news(BONUS / "news")
    rows = []
    for a in analyst.triage(news, catalog):
        rows.append({"file": a.file_name, "risk": a.risk, "ok": a.risk in ACCEPTABLE[a.file_name], "why": a.why, "ask": a.ask_supplier_ids})
    return rows


def evaluate_replies(analyst, catalog: Catalog) -> list[dict]:
    replies = signals.load_replies(BONUS / "supplier_replies", catalog)
    readings = signals.read_all_replies(analyst, replies, catalog, {r.supplier_id: "coconut products" for r in replies})
    gold = gold_candidates()
    rows = []
    for reply, reading in zip(replies, readings):
        expected = set().union(*[fingerprints(c.rule, catalog) for c in gold[reply.supplier_id]]) if gold[reply.supplier_id] else set()
        found = set().union(*[fingerprints(c.rule, catalog) for c in reading.candidates]) if reading.candidates else set()
        rows.append({
            "supplier": reply.supplier_name, "useful": reading.useful, "expected_useful": bool(gold[reply.supplier_id]),
            "expected": len(expected), "found": len(found), "matched": len(expected & found),
            "missing": sorted(map(str, expected - found)), "extra": sorted(map(str, found - expected)),
            "quotes_are_real": all(c.quote.strip() in reply.text for c in reading.candidates),
            "candidates": len(reading.candidates), "assumed": [c.title for c in reading.candidates if c.certainty == "assumed"],
        })
    return rows


def main() -> None:
    from chainex.server import load_env_file  # reads .env like the service does

    load_env_file(SRC.parent / ".env")
    catalog = Catalog.load(str(KIT / "data" / "db.sqlite"))
    analyst = ReferenceAnalyst() if "--reference" in sys.argv else signals.OpenAIAnalyst()
    started = time.time()
    triage = evaluate_triage(analyst, catalog)
    replies = evaluate_replies(analyst, catalog)
    print(f"News: {sum(r['ok'] for r in triage)} of {len(triage)} items at an acceptable risk level")
    for r in triage:
        print(f"  {'ok ' if r['ok'] else 'BAD'} {r['risk']:<6} {r['file']}")
    expected, matched, found = (sum(r[k] for r in replies) for k in ("expected", "matched", "found"))
    print(f"Replies: {matched} of {expected} expected constraints found; {found - matched} extra")
    for r in replies:
        print(f"  {r['supplier']:<22} expected {r['expected']:>2} found {r['found']:>2} matched {r['matched']:>2}"
              f"  useful={r['useful']} (expected {r['expected_useful']})  quotes real={r['quotes_are_real']}")
        for m in r["missing"]:
            print(f"      missing: {m}")
        for m in r["extra"]:
            print(f"      extra:   {m}")
    print(f"{time.time() - started:.0f} s")
    out = Path("bonus_eval.json")
    out.write_text(json.dumps({"triage": triage, "replies": replies}, indent=1, default=str))
    print(f"Full result: {out.resolve()}")


if __name__ == "__main__":
    main()
