"""docs/schema.json must be the schema that the code defines."""

import json
from pathlib import Path

from chainex.schema import Interpretation

DOC = Path(__file__).resolve().parents[3] / "docs" / "schema.json"


def test_the_published_json_schema_matches_the_code():
    published = json.loads(DOC.read_text())
    assert published == Interpretation.model_json_schema(), (
        "docs/schema.json is out of date; regenerate it as described in docs/schema.md, section 9"
    )


def test_every_rule_type_in_the_code_is_in_the_published_schema():
    text = DOC.read_text()
    for name in ("stock_min", "stock_max_on_arrival", "order_line_max", "aggregate", "order_multiple", "order_total_min",
                 "lost_sales_max", "stock_value_max", "cost_max", "capacity", "price", "lead_time", "min_order_quantity", "demand",
                 "supplier_country", "lane"):
        assert f'"{name}"' in text
