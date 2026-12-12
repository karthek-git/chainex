"""The session features used by the web app: reject, history, saved state."""

import shutil

import pytest

from chainex.reference_rules import closed
from chainex.schema import Interpretation
from chainex.session import Session
from chainex.catalog import KIT


class Scripted:
    """Answers every message with one rule that closes supplier 2 in week 3."""

    def interpret(self, request):
        return Interpretation(decision="proposal", operation="add", rule=closed("X", 2, [3]))


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    path = tmp_path_factory.mktemp("state")
    shutil.copyfile(KIT / "data" / "db.original.sqlite" if (KIT / "data" / "db.original.sqlite").exists() else KIT / "data" / "db.sqlite", path / "db.sqlite")
    return path


def make(folder):
    session = Session(folder / "db.sqlite", Scripted(), solve_time=4, state_dir=folder)
    session.start()
    return session


def test_reject_discards_the_proposal(folder):
    session = make(folder)
    session.reset()
    session.message("close supplier 2 in week 3")
    assert session.reject()["rejected"] is True
    assert session.pending is None and session.previous.rules == []


def test_approve_records_history_and_survives_a_restart_but_not_a_reset(folder):
    session = make(folder)
    session.reset()
    session.message("close supplier 2 in week 3")
    session.approve()
    history = session.history()
    assert len(history["history"]) == 1 and len(history["cost_history"]) == 2
    assert history["history"][0]["rule_ids"] == ["R1"]

    again = make(folder)  # a new process
    assert [r.id for r in again.previous.rules] == ["R1"]
    assert again.next_number == 2 and len(again.history()["history"]) == 1

    again.reset()
    assert make(folder).previous.rules == []


class Failing:
    def interpret(self, request):
        raise RuntimeError("The language step failed: Connection error.")


def test_a_failed_ai_call_keeps_the_planners_message(folder):
    session = Session(folder / "db.sqlite", Failing(), solve_time=4, state_dir=None)
    session.start()
    reply = session.message("At least 500 units of Olive Oil in each warehouse.")
    assert reply["type"] == "question" and "send it again" in reply["text"]
    assert [e["role"] for e in session.conversation] == ["planner", "assistant"]
    assert "Olive Oil" in session.conversation[0]["text"]
