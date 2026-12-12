"""The bonus tracks: the patterns in the planners' log (A), and the news, drafts, replies and candidates (B)."""

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2]
KIT = SRC.parent / "challenge"
sys.path.insert(0, str(SRC))

import chainex  # noqa: E402,F401
from chainex import validator  # noqa: E402
from chainex.bonus import patterns as A  # noqa: E402
from chainex.bonus import signals as B  # noqa: E402
from chainex.bonus.service import BonusError, BonusService  # noqa: E402
from chainex.catalog import Catalog  # noqa: E402
from chainex.changes import catalog_with_rule_data  # noqa: E402
from chainex.schema import Interpretation  # noqa: E402
from chainex.session import Session  # noqa: E402
from chainex.tests.reference_signals import ReferenceAnalyst, gold_candidates  # noqa: E402

DB = str(KIT / "data" / "db.sqlite")
BONUS = KIT / "bonus"


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load(DB)


@pytest.fixture(scope="module")
def mined(catalog):
    return A.mine(A.load_log(A.log_path(KIT)), catalog)


# --- track A -------------------------------------------------------------------------------------------------------


def test_the_log_has_the_rows_that_the_readme_describes():
    rows = A.load_log(A.log_path(KIT))
    assert len(rows) == 635
    assert {r.action for r in rows} == {"accepted", "changed", "rejected"}
    assert all(r.final is None for r in rows if r.action == "rejected")


def test_the_pallet_rule_is_found_with_all_its_evidence(mined):
    found = [p for p in mined if p.kind == "order_multiple"]
    assert len(found) == 1, "only Mekoralis rounds to a multiple"
    pallet = found[0]
    assert (pallet.support, pallet.against, pallet.confidence) == (90, 0, "high")
    assert pallet.rule["constraints"][0]["multiple"] == 500 and pallet.rule["constraints"][0]["where"]["supplier_ids"] == [3]
    assert pallet.rule["evidence"][0]["file_name"] == "suggestion_log.csv"
    assert len(pallet.sample_ids) > 0


def test_the_winter_break_is_found_and_the_august_closure_is_outside_the_plan(mined):
    closures = {p.rule["constraints"][0]["where"]["supplier_ids"][0] if p.rule else None: p for p in mined if p.kind == "closure"}
    winter = closures[5]  # Wiszelka: week 8 of the year in 2025 and 2026, never accepted
    assert winter.rule["constraints"][0]["where"]["weeks"] == [8] and winter.in_horizon
    assert (winter.support, winter.against) == (9, 0)
    august = next(p for p in mined if p.kind == "closure" and not p.in_horizon)  # Castorella, week 33
    assert august.rule is None and "outside the 13 planned weeks" in august.reason


def test_one_time_decisions_and_an_invented_cap_are_not_proposed(mined):
    proposed = {p.kind for p in mined if p.status == "proposed"}
    assert proposed == {"order_multiple", "closure"}
    cap = next(p for p in mined if p.kind == "cap")
    assert cap.status == "not_proposed" and cap.rule is None and "5,000" in cap.summary
    decoys = {p.title for p in mined if p.kind == "scattered"}
    assert any("truck was full" in t for t in decoys) and any("stock count was wrong" in t for t in decoys)
    assert all(p.rule is None for p in mined if p.status == "not_proposed")


def test_a_seasonal_cluster_is_explained_with_the_rows_that_speak_against_it(mined):
    hot = next(p for p in mined if "hot weeks ahead" in p.title)
    assert hot.status == "not_proposed" and hot.against > hot.support
    assert "May, June, July" in hot.reason


def test_every_proposed_pattern_is_a_valid_rule(mined, catalog):
    for pattern in mined:
        if pattern.rule is None:
            continue
        rule = B.Rule.model_validate(pattern.rule)
        assert validator.value_issues(rule) == []
        assert validator.selector_issues(rule, catalog_with_rule_data(catalog, [rule])) == []


def test_pattern_ids_are_stable(catalog):
    first = [p.id for p in A.mine(A.load_log(A.log_path(KIT)), catalog)]
    again = [p.id for p in A.mine(A.load_log(A.log_path(KIT)), catalog)]
    assert first == again == [f"A{i}" for i in range(1, len(first) + 1)]


# --- track B: the files and the gold answers -------------------------------------------------------------------------------


def test_the_six_news_items_and_six_replies_load(catalog):
    news = B.load_news(BONUS / "b_external_signal" / "news")
    replies = B.load_replies(BONUS / "b_external_signal" / "supplier_replies", catalog)
    assert len(news) == 6 and [r.supplier_id for r in replies] == [1, 2, 3, 4, 5, 6]


def test_the_reference_triage_flags_only_what_matters(catalog):
    news = B.load_news(BONUS / "b_external_signal" / "news")
    risks = {a.file_name[11:-3]: a.risk for a in ReferenceAnalyst().triage(news, catalog)}
    assert risks["thai_coconut_harvest"] == "high" and risks["cocoa_record"] == "none" and risks["packaging_regulation"] == "none"


def test_every_quote_is_a_sentence_of_the_reply(catalog):
    replies = {r.supplier_id: r for r in B.load_replies(BONUS / "b_external_signal" / "supplier_replies", catalog)}
    for supplier_id, candidates in gold_candidates().items():
        for candidate in candidates:
            assert candidate.quote in replies[supplier_id].text, candidate.title
    assert gold_candidates()[4] == []  # Siamelle: nothing useful


def test_every_gold_rule_is_valid_for_the_data(catalog):
    for candidates in gold_candidates().values():
        for candidate in candidates:
            rule = candidate.rule
            assert validator.value_issues(rule) == []
            assert validator.selector_issues(rule, catalog_with_rule_data(catalog, [rule])) == [], candidate.title


# --- the whole path through the solver and the checker --------------------------------------------------------------------


def all_candidates():
    return [(c.title, c.rule) for candidates in gold_candidates().values() for c in candidates]


@pytest.mark.parametrize("title,rule", all_candidates(), ids=[t for t, _ in all_candidates()])
def test_each_gold_rule_becomes_a_verified_proposal(catalog, title, rule):
    """Validation, planning and the kit's checker agree: every rule in the replies can be proposed and obeyed."""
    interpretation = Interpretation(decision="proposal", operation="add", rule=rule)
    previous = validator.Previous([], [], {"cost": 0, "parts": {}, "lost_sales": 0})
    outcome = validator.evaluate(DB, catalog, [], interpretation, "R1", previous, solve_time=5)
    assert outcome.type == "proposal", f"{title}: {outcome.type}: {outcome.text}"


# --- the service ----------------------------------------------------------------------------------------------------------


class NoInterpreter:
    def interpret(self, request):
        raise AssertionError("the bonus tracks do not use the interpreter")


@pytest.fixture()
def service(tmp_path):
    import shutil

    database = tmp_path / "db.sqlite"
    shutil.copyfile(DB, database)
    session = Session(database, NoInterpreter(), solve_time=5, state_dir=tmp_path)
    session.start()
    return BonusService(session, KIT, ReferenceAnalyst(), state_dir=tmp_path)


def test_the_steps_must_come_in_order(service):
    with pytest.raises(BonusError, match="news first"):
        service.run_inquiries()
    service.run_news()
    with pytest.raises(BonusError, match="inquiries first"):
        service.run_replies()


def test_the_whole_track_b_flow_and_the_approval_gate(service):
    news = service.run_news()["news"]
    assert [n["risk"] for n in news][:1] == ["high"] and sum(n["risk"] != "none" for n in news) == 3
    drafts = service.run_inquiries()["inquiries"]
    assert len(drafts) == 6 and all(d["sent"] is False for d in drafts)
    replies = service.run_replies()["replies"]
    by_supplier = {r["supplier_id"]: r for r in replies}
    assert by_supplier[4]["useful"] is False and by_supplier[4]["candidates"] == []
    assert sum(len(r["candidates"]) for r in replies) == 11
    assert any(c["certainty"] == "assumed" for c in by_supplier[3]["candidates"])  # "the first half of February"

    # A candidate becomes a proposal and waits: the live rules do not change until the planner approves.
    candidate = by_supplier[2]["candidates"][1]  # Brenkhof: Coconut Milk in multiples of 400
    reply = service.review(candidate["id"])
    assert reply["type"] == "proposal"
    assert service.session.previous.rules == []
    assert next(c for r in service.state()["replies"] for c in r["candidates"] if c["id"] == candidate["id"])["status_in_plan"] == "reviewing"
    service.session.approve()
    assert [r.name for r in service.session.previous.rules] == [candidate["name"]]
    assert next(c for r in service.state()["replies"] for c in r["candidates"] if c["id"] == candidate["id"])["status_in_plan"] == "active"


def test_a_pattern_of_track_a_goes_through_the_same_gate(service):
    state = service.state()
    pallet = next(p for p in state["patterns"] if p["kind"] == "order_multiple")
    assert pallet["status_in_plan"] == "open"
    assert service.review(pallet["id"])["type"] == "proposal"
    assert service.session.previous.rules == []
    with pytest.raises(BonusError):
        service.review("A99")


def test_the_results_survive_a_restart(service, tmp_path):
    service.run_news()
    service.run_inquiries()
    service.run_replies()
    again = BonusService(service.session, KIT, ReferenceAnalyst(), state_dir=tmp_path)
    assert again.replies == service.replies and again.news == service.news
    assert again.review("B3")["type"] == "proposal"  # the candidates are known again


def test_without_a_language_model_the_steps_say_so(service):
    service.analyst = None
    with pytest.raises(BonusError, match="OPENAI_API_KEY"):
        service.run_news()
    assert service.state()["patterns"], "track A needs no model"


def test_the_log_is_confirmed_by_the_real_orders(catalog):
    rows = A.load_log(A.log_path(KIT))
    assert len(A.confirmed_by_orders(rows, DB)) == sum(r.final is not None for r in rows) == 612
    pallet = A.mine(rows, catalog, DB)[0]
    assert any("checked against the order database" in n for n in pallet.notes)
