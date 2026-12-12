# The rule schema

Code: `src/chainex/schema.py`. This page explains it with examples.

## 1. The idea

A planner's rule is **data**, not code. The AI step reads the planner's message (and any attached document) and fills in a typed form. Code that exists before the test validates the form, adds it to the solver and checks the plan. A new rule is a new combination of the same small parts, so supporting it needs no new code unless it uses something the vocabulary lacks.

Three parts make up a rule:

| Part | Question it answers | Where |
|---|---|---|
| **`Where`** (selector) | Which products, suppliers, warehouses and weeks? | inside every constraint and data change |
| **Constraints** | What must the plan obey? | `Rule.constraints` |
| **Data changes** | Which input values change before planning? | `Rule.data_changes` |

Around them sit the `Rule` (the container) and the `Interpretation` (what the AI returns for one message).

All models reject unknown fields (`extra="forbid"`). The AI therefore cannot invent a field, and a misspelled or misplaced field is an error and not a silent no-op.

## 2. `Where`: choosing what a rule is about

Combination rules, which hold everywhere:

- A field that is unset (or an empty list) **does not filter**.
- Different fields combine with **AND**. Values inside one list combine with **OR**.
- `exclude_*` fields remove things **after** the include filters.

| Group | Field | Meaning |
|---|---|---|
| Products | `product_ids` | These products |
| | `product_categories` | Products in these categories (case as in the data, for example "Drinks") |
| | `product_name_contains` | Case-insensitive name match; use it for groups the data does not name, such as "coconut products" |
| | `product_supplier_countries` + `product_supplier_match` | Products whose suppliers are in these countries; `any` = at least one supplier, `all` = every supplier. If it matters and the planner did not say, the system asks |
| | `product_shelf_life_days_min` / `_max` | Shelf life in days. A missing or wrong shelf life is a data gap |
| | `exclude_product_ids`, `exclude_product_categories` | Remove these |
| | `exclude_products_like` | Remove everything that another product filter matches: "all other products" is "all products, excluding those like …" |
| Suppliers | `supplier_ids`, `supplier_countries`, `exclude_supplier_ids` | |
| Warehouses | `warehouse_ids`, `exclude_warehouse_ids` | Hamburg = 1, Munich = 2 |
| Weeks | `weeks`, `from_week`, `to_week`, `exclude_weeks` | Weeks 1 to 13. A list and a range combine with AND |

Example: "Thai suppliers, drinks, weeks 5 to 8, but not warehouse 2":

```json
{ "supplier_countries": ["Thailand"], "product_categories": ["Drinks"],
  "from_week": 5, "to_week": 8, "exclude_warehouse_ids": [2] }
```

## 3. Constraints

Every constraint has a `rule_type` (which kind it is), a `where` and an optional `note`. The fields beside `rule_type` depend on the type.

| `rule_type` | Fields | Meaning |
|---|---|---|
| `stock_min` | `level`, `when` (`end` or `start`) | Stock stays at or above a level. `end` is the stock at the end of each week (safety stock); `start` is the stock at the start of the week, after deliveries |
| `stock_max_on_arrival` | `level` | In a week in which a new order arrives, the start stock (after deliveries) stays at or below the level |
| `order_line_max` | `max_units`, `unless_start_stock_below` | Each order line has at most `max_units`. `0` forbids ordering. The optional exception lifts the limit for a product in a week in which its start stock is below the threshold |
| `aggregate` | `measure` (`quantity`, `spend`, `orders`), `op` (`<=`, `>=`), `value`, `penalty_per_unit` | A limit on a total over all matching lines: units, euros or number of orders. With `penalty_per_unit` the limit is soft: each unit over it costs that many euros |
| `order_multiple` | `multiple` | Each matching order line is a multiple of this many units |
| `order_total_min` | `min_units` | Each order (all matching lines of one supplier, warehouse and week) has at least this many units |
| `lost_sales_max` | `max_units` | The matching products, warehouses and weeks lose at most this many units of sales together |

A **level** (`Threshold`) is a `value` with a `unit` of `units` or `days`.

### How the numbers are meant (the kit's definitions)

- **Days of stock.** A stock S has at least N days when `S × 91 ≥ N × (sum of the 13 weekly forecasts)`. The smallest such stock is `ceil(N × total ÷ 91)`; for an upper limit the code rounds down.
- **Safety stock (`stock_min`, end)** applies from the first week in which a new order of the product can arrive, or from `where.from_week` if that is later.
- **`stock_max_on_arrival`** applies only in weeks with a new arrival. Existing stock and open orders alone do not break it.
- **Order-based rules** (`order_line_max`, `aggregate`, `order_multiple`, `order_total_min`) count each order in the week in which it is **placed**, not the week it arrives. Spend uses the price of the order week.

## 4. Data changes

A data change alters an input value on a copy of the data before planning. All use a `where`, except the country change.

| `rule_type` | Fields | Effect |
|---|---|---|
| `capacity` | `mode` (`set`, `multiply`), `value` | Capacity of the matching warehouses in the matching weeks. `multiply` takes a factor: 0.4 means 40% |
| `price` | `mode`, `value` | Price of the matching supplier–product pairs, optionally only in some weeks |
| `lead_time` | `weeks_value` | Lead time in weeks. It can also give a lane that had no lead time one |
| `min_order_quantity` | `units` | Minimum order quantity |
| `demand` | `mode` (default `multiply`), `value` | The forecast of the matching products, warehouses and weeks |
| `supplier_country` | `supplier_id`, `country` | Fills or corrects a value the planner states, such as a missing country: "Mekoralis Trading is in Vietnam" |

## 5. The rule and the AI's answer

```json
{
  "decision": "proposal",
  "operation": "add",
  "target_rule_ids": [],
  "rule": {
    "id": "", "name": "", "description": "",
    "constraints": [ ... ],
    "data_changes": [ ... ],
    "assumptions": ["What the AI filled in that the planner did not say"],
    "evidence": [{ "file_name": "policy.pdf", "quote": "the sentence the rule comes from" }]
  },
  "reply": ""
}
```

- **`decision`**
  - `proposal`: the rule is clear. The system validates it, plans and asks for approval.
  - `question`: the rule is unclear. `reply` holds the question.
  - `data_gap`: the rule depends on a missing or wrong value. `reply` names it.
  - `decline`: the rule cannot be supported. `reply` says why.
- **`operation`**: `add`, `replace` or `remove`. For `replace` and `remove`, `target_rule_ids` lists the active rules (for example `["R2"]`). `remove` has no `rule`.
- **`assumptions`** and **`evidence`** are shown to the planner before approval, so nothing the AI guessed is hidden.
- The system sets the rule `id` (R1, R2, …).

## 6. Examples

**"Keep 30 days of safety stock for all drinks."**

```json
{ "rule_type": "stock_min",
  "where": { "product_categories": ["Drinks"] },
  "level": { "value": 30, "unit": "days" }, "when": "end" }
```

**"Order from Brenkhof only every second week, starting in week 1, except for products with less than 10 days of stock."**

```json
{ "rule_type": "order_line_max",
  "where": { "supplier_ids": [2], "weeks": [2, 4, 6, 8, 10, 12] },
  "max_units": 0,
  "unless_start_stock_below": { "value": 10, "unit": "days" } }
```

The AI lists the **forbidden** weeks; "every second week starting in week 1" means orders are allowed in 1, 3, 5, … and forbidden in 2, 4, ….

**"Spend at most 40,000 euros on Thai suppliers in weeks 1 to 4."**

```json
{ "rule_type": "aggregate", "measure": "spend", "op": "<=", "value": 40000,
  "where": { "supplier_countries": ["Thailand"], "from_week": 1, "to_week": 4 } }
```

**"Coconut products from Thailand cost 8% more from week 5."** (a data change)

```json
{ "rule_type": "price", "mode": "multiply", "value": 1.08,
  "where": { "product_name_contains": ["coconut"], "supplier_countries": ["Thailand"], "from_week": 5 } }
```

**One rule with several parts.** A rule may list several constraints and data changes, for example a country fix and the rule that depends on it:

```json
{ "constraints": [ { "rule_type": "order_line_max", "max_units": 0,
                     "where": { "supplier_countries": ["Vietnam"], "weeks": [3] } } ],
  "data_changes": [ { "rule_type": "supplier_country", "supplier_id": 3, "country": "Vietnam" } ] }
```

## 7. What happens to a rule after the AI fills it in

1. **Operation check:** replace and remove need known target rules, otherwise the system asks.
2. **Value check:** negative or impossible numbers are caught.
3. **Selector check:** unknown ids, categories, names or weeks, an empty selection, a missing supplier country (a data gap) and a mixed-origin product without `any` or `all` (a question).
4. **Static conflicts:** a minimum above a maximum, or minimums that exceed a warehouse's capacity.
5. **Solve:** all active rules plus the new one go into the CP-SAT model.
6. **Infeasible:** the system tests the new rule alone and then each active rule, to say who conflicts with whom.
7. **Verification:** the kit's checker confirms that the plan obeys every rule before anything is proposed.
8. **Approval:** the planner approves; only then does the rule become active.

## 8. What the vocabulary cannot say yet

- A cap on the total value of stock
- A cap on total cost
- A new supplier lane (a supplier–product pair that does not exist in the data)
- Soft preferences ("prefer supplier X") other than the soft limit in `aggregate`

For these the AI answers with a question or a decline. Adding one means a new class in `schema.py`, its encoding in `engine.py` (`add_constraints`), its description in `explain.py`, and its check in `compile_checks`.

## 9. The complete JSON Schema

The full machine-readable schema of `Interpretation` (the AI's answer, with the `Rule`, all constraints, all data changes and the `Where` selector inside it) is in [`schema.json`](schema.json). It is generated from `src/chainex/schema.py`, not written by hand:

```
PYTHONPATH=src python -c "import json; from chainex.schema import Interpretation; print(json.dumps(Interpretation.model_json_schema(), indent=2, ensure_ascii=False))" > docs/schema.json
```

A test (`test_schema_doc.py`) fails when the file differs from the code, so the two cannot drift apart. The constraint and data-change lists are discriminated unions on `rule_type`; in the JSON Schema they appear as `oneOf` with a `discriminator`. The version sent to OpenAI is a stricter transformation of the same schema (`strict_schema()` in `interpreter.py`: `anyOf` instead of `oneOf`, no defaults, every property required).

## 10. Why `rule_type`

The field names which kind of constraint or data change a part is. It is called `rule_type` and not `type` because the server's reply already uses `type` for the reply category (`proposal`, `question`, …), and not `kind` or `req_type` because those read as less precise. Previously saved rules use the old name `kind` and are discarded when the service starts.
