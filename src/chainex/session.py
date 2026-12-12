"""The conversation state of the system and the lifecycle of a rule.

    message -> (interpret -> validate -> plan) -> proposal -> approve -> active rule

Nothing becomes active before ``approve``, and ``plan`` returns the live plan
until then. All rules are data (``Rule``); they are also saved in the database
table ``ChainexRule`` so that they can be inspected there.

For the web app the session also keeps a rule history and the cost after each
approved step, and can save its state in a folder and restore it
after a restart. ``reset`` clears all of it.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from . import explain
from .catalog import Catalog
from .engine import solve_rules
from .files import extract
from .interpreter import Interpreter, Request
from .schema import Interpretation, Rule
from .validator import DEFAULT_SOLVE_TIME, Outcome, Previous, evaluate


BASIC_PLAN_TIME = 60.0
CACHE_FILE = Path(__file__).resolve().parent / "cache" / "basic_plan.json"


def _fingerprint(database_path: str) -> str:
    """A hash of the data tables that the plan depends on (not of tables that we add)."""
    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    digest = hashlib.sha256()
    for table in ("Product", "Supplier", "Supplier_Product", "Warehouse", "Retailer", "Stock", "Purchase_Order", "Forecast", "Settings"):
        for row in sorted(repr(row) for row in connection.execute(f"SELECT * FROM {table}")):
            digest.update(row.encode())
    connection.close()
    return digest.hexdigest()


def basic_plan_orders(database_path: str, catalog: Catalog) -> list[dict]:
    """The plan without rules. It is always the same for the same data, so it is calculated once and cached (also at image build time)."""
    fingerprint = _fingerprint(database_path)
    try:
        cached = json.loads(CACHE_FILE.read_text())
        if cached.get("fingerprint") == fingerprint:
            return cached["orders"]
    except (OSError, ValueError, KeyError):
        pass
    result = solve_rules(database_path, [], deterministic_time=BASIC_PLAN_TIME, catalog=catalog)
    if not result.ok:
        raise RuntimeError("The basic plan could not be calculated.")
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps({"fingerprint": fingerprint, "orders": result.orders}))
    except OSError:
        pass
    return result.orders


class Session:
    def __init__(
        self,
        database_path: str | Path,
        interpreter: Interpreter,
        solve_time: float = DEFAULT_SOLVE_TIME,
        state_dir: str | Path | None = None,
    ):
        self.database_path = str(database_path)
        self.original_path = str(Path(database_path).with_suffix(".original.sqlite"))
        self.interpreter = interpreter
        self.solve_time = solve_time
        # Where the state is saved between runs. None: nothing is saved.
        self.state_file = Path(state_dir) / "session.json" if state_dir else None
        self.lock = threading.RLock()
        self.catalog: Catalog | None = None
        self.basic: Previous | None = None
        self.previous: Previous | None = None
        self.pending: tuple[Outcome, Interpretation, str] | None = None  # outcome, interpretation, the planner's message
        self.next_number = 1
        self.conversation: list[dict] = []  # the chat, also given to the AI step as context
        self.rule_history: list[dict] = []  # one entry per approved change
        self.cost_history: list[dict] = []  # the cost after each approved step
        self.audit: list[dict] = []
        self.explanation: str | None = None  # of the live plan; None for the basic plan
        self.busy: dict | None = None  # what the service is working on, for the user interface
        self.ready = False

    # --- start and reset -------------------------------------------------------------------------------------

    def start(self) -> None:
        """Keep the original data, calculate the basic plan once, restore saved state, and become ready."""
        with self.lock:
            if not Path(self.original_path).exists():
                shutil.copyfile(self.database_path, self.original_path)
            self.catalog = Catalog.load(self.database_path)
            orders = basic_plan_orders(self.database_path, self.catalog)
            self.basic = Previous([], orders, explain.plan_metrics(self.database_path, orders, {}), {})
            self.reset(clear_saved=False)
            self._restore()
            self.ready = True

    def reset(self, clear_saved: bool = True) -> None:
        with self.lock:
            shutil.copyfile(self.original_path, self.database_path)
            self.catalog = Catalog.load(self.database_path)
            self.previous = self.basic
            self.explanation = None
            self.pending = None
            self.next_number = 1
            self.conversation = []
            self.rule_history = []
            self.cost_history = [{"step": 0, "label": "Basic plan", "cost": self.basic.metrics["cost"]}]
            self.audit = []
            if clear_saved and self.state_file is not None:
                self.state_file.unlink(missing_ok=True)

    # --- the calls of the interface -----------------------------------------------------------------------------

    def _analyse(self, text: str, files: list | None):
        """Interpret one message and validate, plan and verify the result. No state of the session changes here.

        Returns (outcome, interpretation, planner_text, error_reply). ``error_reply`` is set when the AI step failed.
        """
        extracted = extract(files)
        planner_text = text + (f"  [files: {', '.join(f.name for f in extracted)}]" if extracted else "")
        request = Request(text, extracted, list(self.previous.rules), list(self.conversation), self.catalog)
        try:
            interpretation = self.interpreter.interpret(request)
        except Exception as error:
            reply = {"type": "question", "text": f"I could not read your message just now ({error}). Please send it again."}
            return None, None, planner_text, reply
        outcome = evaluate(
            self.database_path, self.catalog, self.previous.rules, interpretation, f"R{self.next_number}",
            self.previous, self.solve_time,
        )
        return outcome, interpretation, planner_text, None

    def message(self, text: str, files: list | None = None) -> dict:
        with self.lock:
            self.busy = {"kind": "message", "since": time.time()}
            try:
                self.pending = None  # a new message replaces an unapproved proposal; the plan does not change
                started = time.time()
                outcome, interpretation, planner_text, error_reply = self._analyse(text, files)
                if error_reply is not None:
                    # Keep the planner's message: their follow-up ("apply the rule as I wrote it") needs it.
                    self.conversation += [
                        {"role": "planner", "text": planner_text},
                        {"role": "assistant", "text": f"(question) {error_reply['text']}", "type": "question"},
                    ]
                    self._log("error", planner_text, error_reply, started)
                    return error_reply
                return self._conclude(text, planner_text, outcome, interpretation, started)
            finally:
                self.busy = None

    def _conclude(self, text: str, planner_text: str, outcome: Outcome, interpretation: Interpretation, started: float) -> dict:
        """Record the outcome of one message: a proposal waits for approval, anything else is just an answer."""
        if outcome.type == "proposal":
            self.pending = (outcome, interpretation, text)
            reply = {"type": "proposal", "text": outcome.summary}
        else:
            reply = {"type": outcome.type, "text": outcome.text or "I cannot apply this rule."}
        self.conversation += [
            {"role": "planner", "text": planner_text},
            {"role": "assistant", "text": f"({reply['type']}) {reply['text']}", "type": reply["type"]},
        ]
        self._log("message", planner_text, reply, started)
        return reply

    def review_rule(self, rule: Rule, message: str) -> dict:
        """Review a rule that the system found itself (bonus tracks) in the normal way, without the AI step.

        It is validated, planned and checked like a planner's rule, and then it waits for approval: nothing becomes
        active here. ``message`` is what the chat shows as the planner's request.
        """
        with self.lock:
            self.busy = {"kind": "message", "since": time.time()}
            try:
                self.pending = None
                started = time.time()
                interpretation = Interpretation(decision="proposal", reply=rule.description or rule.name, operation="add", rule=rule)
                outcome = evaluate(
                    self.database_path, self.catalog, self.previous.rules, interpretation, f"R{self.next_number}",
                    self.previous, self.solve_time,
                )
                return self._conclude(message, message, outcome, interpretation, started)
            finally:
                self.busy = None

    def reject(self) -> dict:
        with self.lock:
            rejected = self.pending is not None
            self.pending = None
            if rejected:
                self.conversation.append({"role": "assistant", "text": "(rejected) The proposal was discarded; nothing changed."})
                self._log("reject", "", {"type": "rejected"}, time.time())
            return {"status": "ok", "rejected": rejected}

    def approve(self) -> dict:
        with self.lock:
            if self.pending is None:
                return self.plan()
            outcome, interpretation, message = self.pending
            self.pending = None
            before = self.previous
            before_ids = {r.id for r in before.rules}
            after_ids = [r.id for r in outcome.rules]
            if interpretation.operation == "add":
                self.next_number += 1
            self.previous = Previous(outcome.rules, outcome.plan.orders, outcome.metrics, outcome.plan.data_changes)
            self.explanation = outcome.explanation
            affected = [i for i in after_ids if i not in before_ids] + [t for t in interpretation.target_rule_ids]
            verb = {"add": "added", "replace": "replaced", "remove": "removed"}[interpretation.operation]
            self.rule_history.append({
                "id": f"H{len(self.rule_history) + 1}", "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "operation": interpretation.operation, "rule_ids": list(dict.fromkeys(affected)),
                "message": message, "summary": outcome.summary, "explanation": outcome.explanation,
                "cost_before": before.metrics["cost"], "cost_after": outcome.metrics["cost"], "rules_after": after_ids,
            })
            self.cost_history.append({
                "step": len(self.cost_history), "label": f"{', '.join(dict.fromkeys(affected))} {verb}", "cost": outcome.metrics["cost"],
            })
            self._persist(outcome.rules)
            self._save()
            self.conversation.append({"role": "assistant", "text": "(approved) The rule is active.", "type": "approved"})
            self._log("approve", "", {"type": "approved", "text": outcome.explanation}, time.time())
            return {"orders": outcome.plan.orders, "explanation": outcome.explanation}

    def plan(self) -> dict:
        with self.lock:
            text = self.explanation
            if not text:
                text = (
                    f"Basic plan with no custom rules. Cost: {explain.euros(self.previous.metrics['cost'])}."
                    if not self.previous.rules
                    else f"{len(self.previous.rules)} active rules. Cost: {explain.euros(self.previous.metrics['cost'])}."
                )
            return {"orders": self.previous.orders, "explanation": text}

    def rules(self) -> dict:
        with self.lock:
            return {"rules": [self._rule_view(r) for r in self.previous.rules]}

    # --- extras for the user interface ----------------------------------------------------------------------------

    def state(self) -> dict:
        """Everything the web app shows. It does not take the lock, so it answers while a plan is being calculated."""
        previous, pending, busy = self.previous, self.pending, self.busy
        pending_view = None
        if pending is not None:
            outcome, _, message = pending
            pending_view = {
                "text": outcome.summary, "message": message, "explanation": outcome.explanation, "cost": outcome.metrics["cost"],
                "diff": explain.diff_to_json(self.catalog, outcome.diff),
                "rules_after": [{"id": r.id, "summary": explain.describe_rule(r, self.catalog)} for r in outcome.rules],
            }
        return {
            "ready": self.ready,
            "busy": None if busy is None else {"kind": busy["kind"], "seconds": round(time.time() - busy["since"], 1)},
            "rules": [self._rule_view(r) for r in previous.rules],
            "pending": pending_view,
            "cost": previous.metrics["cost"],
            "cost_parts": previous.metrics["parts"],
            "basic_cost": self.basic.metrics["cost"],
            "order_lines": len(previous.orders),
            "conversation": list(self.conversation),
            "cost_history": list(self.cost_history),
            "history_count": len(self.rule_history),
            "data_issues": [{"kind": i.kind, "message": i.message} for i in self.catalog.audit()],
            "events": self.audit[-50:],
            "persistent": self.state_file is not None,
        }

    def plan_summary(self) -> dict:
        """The live plan with names, prices and the cost by part.

        It does not take the lock, so it answers while a plan is being calculated. ``previous`` is replaced as a whole on
        approval, so the reference read here is always one consistent plan.
        """
        previous = self.previous
        return {
            "cost": previous.metrics["cost"], "cost_parts": previous.metrics["parts"], "lost_sales": previous.metrics["lost_sales"],
            "basic_cost": self.basic.metrics["cost"],
            "lines": explain.plan_lines(self.database_path, self.catalog, previous.orders, previous.data_changes),
        }

    def history(self) -> dict:
        with self.lock:
            return {"history": list(self.rule_history), "cost_history": list(self.cost_history)}

    # --- helpers --------------------------------------------------------------------------------------------------

    def _rule_view(self, rule) -> dict:
        view = rule.model_dump(mode="json", exclude_none=True)
        view["summary"] = explain.describe_rule(rule, self.catalog)
        return view

    def _log(self, kind: str, text: str, reply: dict, started: float) -> None:
        self.audit.append({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, "text": text[:500], "reply_type": reply.get("type"), "seconds": round(time.time() - started, 1)})

    def _save(self) -> None:
        """Save what is needed to continue after a restart. A failure here is not fatal."""
        if self.state_file is None:
            return
        try:
            payload = {
                "fingerprint": _fingerprint(self.database_path),
                "rules": [r.model_dump(mode="json", exclude_none=True) for r in self.previous.rules],
                "orders": self.previous.orders, "metrics": self.previous.metrics, "data_changes": self.previous.data_changes,
                "explanation": self.explanation, "next_number": self.next_number,
                "rule_history": self.rule_history, "cost_history": self.cost_history,
            }
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.state_file.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload))
            temporary.replace(self.state_file)
        except OSError:
            pass

    def _restore(self) -> None:
        """Continue from the saved state, if it belongs to the same data. Otherwise start clean."""
        if self.state_file is None or not self.state_file.is_file():
            return
        try:
            saved = json.loads(self.state_file.read_text())
            if saved["fingerprint"] != _fingerprint(self.database_path):
                return
            rules = [Rule.model_validate(r) for r in saved["rules"]]
            self.previous = Previous(rules, saved["orders"], saved["metrics"], saved["data_changes"])
            self.explanation = saved.get("explanation")
            self.next_number = saved["next_number"]
            self.rule_history = saved["rule_history"]
            self.cost_history = saved["cost_history"]
            self._persist(rules)
        except (OSError, ValueError, KeyError):
            self.reset(clear_saved=False)  # damaged or from another version: ignore it

    def _persist(self, rules) -> None:
        """Save the active rules in the database. The system works from memory, so a failure here is not fatal."""
        try:
            connection = sqlite3.connect(self.database_path)
            connection.execute("CREATE TABLE IF NOT EXISTS ChainexRule (Id TEXT PRIMARY KEY, Json TEXT NOT NULL)")
            connection.execute("DELETE FROM ChainexRule")
            connection.executemany("INSERT INTO ChainexRule VALUES (?, ?)", [(r.id, r.model_dump_json(exclude_none=True)) for r in rules])
            connection.commit()
            connection.close()
        except sqlite3.Error:
            pass
