"""The correct reading of track B's six news items and six supplier replies, written by hand.

It is an ``Analyst`` like the real one, but it knows the answers. It has two uses:
- the tests run the whole pipeline (validation, planning, checking) on these rules without calling a model, and
- ``bonus_eval`` compares what the real model finds with these answers.

Ids: suppliers Lotavana 1, Brenkhof 2, Mekoralis 3, Siamelle 4, Wiszelka 5, Castorella 6.
Products: Coconut Chips 1, Coconut Water 7, Coconut Milk 14, Olive Oil 17.
Plan weeks: week 1 starts on Monday 4 January 2027, so week 4 is 25 Jan, week 5 is 1 Feb, week 7 is 15 Feb, week 9 is 1 Mar.
"""

from __future__ import annotations

from chainex.bonus.signals import (
    Candidate, InquiryDraft, NewsAssessment, NewsItem, ReplyReading, SupplierReply,
)
from chainex.catalog import Catalog
from chainex.schema import Aggregate, LaneChange, OrderLineMax, OrderMultiple, PriceChange, Rule, Where

COCONUT = [1, 7, 14]

NEWS = {
    "2027-01-04_cocoa_record.md": ("none", "The company sells no chocolate or cocoa products.", [], [], [], ""),
    "2027-01-05_packaging_regulation.md": ("none", "The rules start in 2030, far after the planned weeks.", [], [], [], ""),
    "2027-01-05_thai_coconut_harvest.md": (
        "high",
        "Lotavana Foods (Thailand) supplies Coconut Chips, Coconut Water and Coconut Milk and will limit deliveries and raise prices from "
        "February, inside the planned weeks. Other suppliers may be able to cover part of the demand.",
        COCONUT, [1], [1, 2, 3, 4, 5, 6], "coconut products",
    ),
    "2027-01-06_spanish_olive_oil.md": (
        "low",
        "Castorella Alimentos supplies Olive Oil. The list price rises from April, after the planned weeks, and deliveries are not at risk.",
        [17], [6], [], "",
    ),
    "2027-01-07_retail_sales.md": ("none", "A small rise in total German retail sales changes no forecast of the company.", [], [], [], ""),
    "2027-01-08_vendimora_app.md": (
        "low",
        "Vendimora, a retailer served from the Munich warehouse, starts a loyalty app in the spring. No figures are given, so the forecast stays as it is.",
        [], [], [], "",
    ),
}

QUOTES = {
    "lotavana_cap": "we can accept orders for at most 3,000 units of coconut products in total until the end of March.",
    "lotavana_price": "For orders that you place from 1 February, the prices of the three coconut products rise by 6 percent.",
    "brenkhof_price": "For orders from 1 February, Coconut Milk 400 ml costs 1.52 euros per unit.",
    "brenkhof_multiple": "Please order it in multiples of 400 only.",
    "brenkhof_closure": "Please also remember our maintenance closure from 25 January to 7 February.",
    "castorella_cap": "for you we can reserve at most 1,500 units of Coconut Water 500 ml per week.",
    "mekoralis_cap": "We can accept up to 2,500 units per month from you.",
    "mekoralis_lane": "this is new between us. We can offer it for 1.58 euros per unit.",
    "mekoralis_closure": "Please remember that we are closed for Tet in the first half of February.",
    "wiszelka_lane": "a partner plant of ours fills coconut milk in the 400 ml can. We can offer it to you under our supplier number:",
    "wiszelka_break": "Our winter break is from 15 to 28 February. We accept no orders in these two weeks.",
}


def gold_candidates() -> dict[int, list[Candidate]]:
    """supplier id -> the rule candidates that the supplier's reply contains."""
    def cand(title, key, rule, certainty="clear"):
        return Candidate(title=title, quote=QUOTES[key], rule=rule, certainty=certainty)

    return {
        1: [
            cand("At most 3,000 units of coconut products until the end of March", "lotavana_cap", Rule(
                name="Lotavana: 3,000 coconut units", description="Orders to Lotavana Foods for the three coconut products total at most 3,000 units.",
                constraints=[Aggregate(where=Where(supplier_ids=[1], product_ids=COCONUT), measure="quantity", op="<=", value=3000)],
                assumptions=["Until the end of March is the whole plan: week 13 ends on 4 April and starts on 29 March."])),
            cand("Prices of the coconut products rise by 6% from 1 February", "lotavana_price", Rule(
                name="Lotavana: +6% from February", description="Lotavana Foods raises its prices for the coconut products by 6% for orders from week 5.",
                data_changes=[PriceChange(where=Where(supplier_ids=[1], product_ids=COCONUT, from_week=5), mode="multiply", value=1.06)])),
        ],
        2: [
            cand("Coconut Milk costs 1.52 euros from 1 February", "brenkhof_price", Rule(
                name="Brenkhof: Coconut Milk 1.52 euros", description="Brenkhof Produktion sells Coconut Milk 400 ml at 1.52 euros for orders from week 5.",
                data_changes=[PriceChange(where=Where(supplier_ids=[2], product_ids=[14], from_week=5), mode="set", value=1.52)])),
            cand("Coconut Milk only in multiples of 400", "brenkhof_multiple", Rule(
                name="Brenkhof: multiples of 400", description="Coconut Milk 400 ml from Brenkhof Produktion is ordered in multiples of 400 units.",
                constraints=[OrderMultiple(where=Where(supplier_ids=[2], product_ids=[14]), multiple=400)])),
            cand("Maintenance closure 25 January to 7 February", "brenkhof_closure", Rule(
                name="Brenkhof: closed weeks 4-5", description="No orders to Brenkhof Produktion in weeks 4 and 5.",
                constraints=[OrderLineMax(where=Where(supplier_ids=[2], weeks=[4, 5]), max_units=0)],
                assumptions=["25 January to 7 February covers plan weeks 4 and 5."])),
        ],
        3: [
            cand("At most 2,500 units of Coconut Chips per month", "mekoralis_cap", Rule(
                name="Mekoralis: chips 2,500 a month", description="Orders to Mekoralis Trading for Coconut Chips total at most 2,500 units in each month.",
                constraints=[Aggregate(where=Where(supplier_ids=[3], product_ids=[1]), measure="quantity", op="<=", value=2500, per="month")],
                assumptions=["A week counts for the month of its Monday: weeks 1-4 January, 5-8 February, 9-13 March."])),
            cand("New: Coconut Water at 1.58 euros, minimum 1,000, 5 weeks", "mekoralis_lane", Rule(
                name="Mekoralis: offers Coconut Water", description="Mekoralis Trading offers Coconut Water 500 ml at 1.58 euros, minimum order 1,000 units, lead time 5 weeks.",
                data_changes=[LaneChange(supplier_id=3, product_id=7, price=1.58, lead_time_weeks=5, min_order_quantity=1000)])),
            cand("Closed for Tet in the first half of February", "mekoralis_closure", Rule(
                name="Mekoralis: Tet closure", description="No orders to Mekoralis Trading in weeks 5 and 6.",
                constraints=[OrderLineMax(where=Where(supplier_ids=[3], weeks=[5, 6]), max_units=0)],
                assumptions=["The first half of February is 1 to 14 February, which is plan weeks 5 and 6."]), certainty="assumed"),
        ],
        4: [],
        5: [
            cand("New: Coconut Milk at 1.49 euros, minimum 2,000, 4 weeks, from week 3", "wiszelka_lane", Rule(
                name="Wiszelka: offers Coconut Milk", description="Wiszelka Partners offers Coconut Milk 400 ml at 1.49 euros, minimum 2,000 units, lead time 4 weeks, first order in week 3.",
                constraints=[OrderLineMax(where=Where(supplier_ids=[5], product_ids=[14], to_week=2), max_units=0)],
                data_changes=[LaneChange(supplier_id=5, product_id=14, price=1.49, lead_time_weeks=4, min_order_quantity=2000)])),
            cand("Winter break 15 to 28 February", "wiszelka_break", Rule(
                name="Wiszelka: winter break", description="No orders to Wiszelka Partners in weeks 7 and 8.",
                constraints=[OrderLineMax(where=Where(supplier_ids=[5], weeks=[7, 8]), max_units=0)],
                assumptions=["15 to 28 February is plan weeks 7 and 8."])),
        ],
        6: [
            cand("At most 1,500 units of Coconut Water per week", "castorella_cap", Rule(
                name="Castorella: water 1,500 a week", description="Orders to Castorella Alimentos for Coconut Water total at most 1,500 units in each week.",
                constraints=[Aggregate(where=Where(supplier_ids=[6], product_ids=[7]), measure="quantity", op="<=", value=1500, per="week")])),
        ],
    }


NOTHING = {
    4: "Siamelle Naturals makes no coconut products, and its range is not affected by the drought.",
    2: "Brenkhof has no quantity limit, so there is no cap to add.",
}


class ReferenceAnalyst:
    """The correct answers, for tests and evaluation. It never calls a model."""

    def triage(self, items: list[NewsItem], catalog: Catalog) -> list[NewsAssessment]:
        result = []
        for item in items:
            risk, why, products, suppliers, ask, topic = NEWS[item.file_name]
            result.append(NewsAssessment(
                file_name=item.file_name, risk=risk, why=why, product_ids=products, supplier_ids=suppliers,
                ask_supplier_ids=ask, topic=topic,
            ))
        return result

    def draft_inquiries(self, assessment: NewsAssessment, item: NewsItem, catalog: Catalog) -> list[InquiryDraft]:
        drafts = []
        for supplier_id in assessment.ask_supplier_ids:
            name = catalog.supplier_name(supplier_id)
            drafts.append(InquiryDraft(
                supplier_id=supplier_id, subject=f"Inquiry: {assessment.topic} in the first quarter",
                body=(
                    f"Dear {name},\n\nAfter the news about the drought in Thailand we want to plan our {assessment.topic} early. "
                    "Could you tell us the maximum quantity you can deliver until the end of March, any price change and its start date, "
                    "your minimum order quantity and lead time, and any closure in this period? If you do not offer these products today, "
                    "please tell us whether you could.\n\nBest regards\nPurchasing team"
                ),
                purpose="Learn limits, prices and closures for the coming weeks.",
            ))
        return drafts

    def read_reply(self, reply: SupplierReply, catalog: Catalog, asked_about: str) -> ReplyReading:
        candidates = gold_candidates()[reply.supplier_id]
        if not candidates:
            return ReplyReading(supplier_id=reply.supplier_id, useful=False, summary=NOTHING[reply.supplier_id])
        return ReplyReading(
            supplier_id=reply.supplier_id, useful=True,
            summary=f"{len(candidates)} constraint{'s' if len(candidates) != 1 else ''} for the plan.",
            candidates=candidates, no_effect=[NOTHING[reply.supplier_id]] if reply.supplier_id in NOTHING else [],
        )
