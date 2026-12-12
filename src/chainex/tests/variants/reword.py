"""Reworded copies of the example cases, as the kit suggests: same checks and reference cost, only `say` changes.

    python src/chainex/tests/variants/reword.py      # writes cases/ex-NN-a.json and cases/ex-NN-b.json
    python challenge/tests/run_tests.py --url http://127.0.0.1:8000 --cases src/chainex/tests/variants/cases

Two wordings per case: "a" is short and casual, "b" is long and formal, with different words for the same meaning.
ex-16 (ten turns) is not reworded. The meaning of every message stays the same as the original.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[3] / "challenge" / "examples" / "cases"

WORDINGS = {
    "ex-01": (["Drinks: hold a month of safety stock, 30 days."],
              ["Our policy requires a safety stock of thirty days of demand for every product in the Drinks category."]),
    "ex-02": (["Wiszelka is moving factories, so no orders to them in weeks 4-6."],
              ["Because Wiszelka Partners is relocating to a new factory, please make sure that no purchase orders are placed with them in weeks 4, 5 and 6."]),
    "ex-03": (["Olive Oil 500 ml: end every week with 500 units or more, in both warehouses."],
              ["For Olive Oil 500 ml, the stock at the end of each week should never fall below 500 units in any of our warehouses."]),
    "ex-04": (["Brenkhof only every other week from week 1, unless a product has under 10 days of stock."],
              ["We would like to place orders with Brenkhof Produktion only in alternating weeks, beginning with week 1. Products that have fewer than 10 days of stock are exempt from this."]),
    "ex-05": (["Snacks: 25 days in Hamburg, 15 in Munich.", "Also, starting week 8 snacks need 35 days in both warehouses; earlier weeks unchanged."],
              ["For snacks we want 25 days of safety stock at the Hamburg warehouse, while 15 days are sufficient at Munich.",
               "In addition, beginning in week 8 the snack safety stock should be 35 days at both warehouses. The weeks before week 8 keep their current values."]),
    "ex-06": (["Cap purchase spending at 90k euros over weeks 1 to 4. Leave drinks out of it."],
              ["Over weeks 1 through 4 the total spent on purchases must not exceed 90,000 euros. Purchases of drinks are excluded from this limit."]),
    "ex-07": (["No Castorella orders in weeks 2-4.", "Plans changed: the Castorella shutdown is weeks 6-8 now, instead of 2-4. Swap out the old rule.", "Castorella sorted it out, drop the closure rule entirely."],
              ["Please do not place any orders with Castorella Alimentos in weeks 2, 3 and 4.",
               "The Castorella closure has been rescheduled to weeks 6 through 8 instead of weeks 2 to 4. Please replace the previous rule with this one.",
               "Castorella has resolved the issue, so the closure rule can be removed altogether."]),
    "ex-08": (["Go through the Brenkhof email thread and make the plan match it."],
              ["I have attached our correspondence with Brenkhof. Kindly read it and ensure that the purchase plan reflects what was agreed in it."]),
    "ex-09": (["Here is the new purchasing policy, enforce its stock rules."],
              ["Our updated purchasing policy is attached. Please translate the stock requirements it contains into rules for the plan."]),
    "ex-10": (["Meeting notes attached. Put the Siamelle decision in the plan."],
              ["Attached are the minutes of Monday's operations meeting. Please make sure that the decision regarding Siamelle is reflected in the purchase plan."]),
    "ex-11": (["45 days of safety stock for anything from Thailand, 20 days for the rest.", "Mekoralis is Vietnamese. A product with at least one Thai supplier gets 45 days."],
              ["Products sourced from Thailand need 45 days of safety stock; every other product needs 20 days.",
               "To clarify, Mekoralis Trading is located in Vietnam. Any product that has at least one supplier in Thailand should get the 45-day level."]),
    "ex-12": (["Snacks: 45 days of safety stock.", "No product may ever hold more than 30 days of stock.", "Snack rule stays. The 30-day cap applies to the other categories only."],
              ["We want a safety stock of 45 days for every snack product.",
               "Stock of any product must never exceed 30 days.",
               "The snack rule remains in force. Apply the 30-day maximum solely to the categories other than snacks."]),
    "ex-13": (["90 days of safety stock on everything.", "Actually make that 25 days on everything."],
              ["Every product should be kept at a safety stock of 90 days.",
               "Next, please set the safety stock of every product to 25 days."]),
    "ex-14": (["Bad coconut harvest: Lotavana can only supply 3,000 units of coconut products this quarter. Source the remainder from other suppliers, price is no object."],
              ["Due to a poor coconut harvest, Lotavana Foods is limited to 3,000 units of coconut products over this quarter. The remaining quantity should be bought from other suppliers, even if that costs more."]),
    "ex-15": (["Hamburg warehouse is under renovation in weeks 7-10, with just 40% of the capacity usable."],
              ["The Hamburg warehouse will be renovated during weeks 7 to 10. In that period only 40 percent of its capacity can be used."]),
    "ex-17": (["Use the warehouse team's minimum stock list, but only the approved lines."],
              ["The warehouse team maintains a list of minimum stock levels, attached. Please apply those minimums that have been approved."]),
}

if __name__ == "__main__":
    out = HERE / "cases"
    out.mkdir(exist_ok=True)
    for case_id, variants in WORDINGS.items():
        original = json.loads((KIT / f"{case_id}.json").read_text())
        for letter, says in zip("ab", variants):
            assert len(says) == len(original["turns"]), case_id
            case = json.loads(json.dumps(original))
            case["id"] = f"{case_id}-{letter}"
            for turn, say in zip(case["turns"], says):
                turn["say"] = say
            (out / f"{case_id}-{letter}.json").write_text(json.dumps(case, indent=2, ensure_ascii=False) + "\n")
    print("wrote", len(list(out.glob("*.json"))), "cases")
