"""The two bonus tracks as one service next to the session.

It keeps what the analysis found (patterns, news, drafts, replies and rule candidates), serves it to the web app, and
hands a candidate to the session when the planner asks to review it. The session then validates, plans and checks it
like any rule of the planner, and it waits for approval. Nothing found here is ever active without that approval.

The results of the language steps are saved next to the session state, so that a restart does not repeat the calls.
"""

from __future__ import annotations

import json
import threading
import time
from collections import Counter
from pathlib import Path

from .. import explain
from ..catalog import Catalog
from ..changes import catalog_with_rule_data
from ..schema import Evidence, Rule
from ..session import Session
from ..validator import selector_issues, value_issues
from . import patterns as log_patterns
from . import signals
from .signals import Analyst

RISK_ORDER = {"high": 0, "medium": 1, "low": 2, "none": 3}


class BonusError(Exception):
    """Something the planner needs to hear, for example that the drafts come before the replies."""


class BonusService:
    def __init__(self, session: Session, kit_dir: Path, analyst: Analyst | None, state_dir: str | Path | None = None):
        self.session = session
        self.kit_dir = Path(kit_dir)
        self.analyst = analyst
        self.state_file = Path(state_dir) / "bonus.json" if state_dir else None
        self.lock = threading.RLock()  # one language step at a time (each takes up to a minute)
        self.pattern_lock = threading.Lock()  # separate, so that the state can be read while a step runs
        self.busy: str | None = None
        self.log_patterns: list[log_patterns.Pattern] | None = None
        self.log_info: dict | None = None  # how big the planners' log is
        self.news: list[dict] | None = None
        self.inquiries: list[dict] | None = None
        self.replies: list[dict] | None = None
        self.candidates: dict[str, dict] = {}  # id -> {"label", "rule": Rule, "origin"}
        self._restore()

    # --- files -------------------------------------------------------------------------------------------------

    @property
    def catalog(self) -> Catalog:
        return self.session.catalog

    def _news_dir(self) -> Path:
        return self.kit_dir / "bonus" / "b_external_signal" / "news"

    def _reply_dir(self) -> Path:
        return self.kit_dir / "bonus" / "b_external_signal" / "supplier_replies"

    # --- track A ---------------------------------------------------------------------------------------------

    def patterns(self) -> list[log_patterns.Pattern]:
        with self.pattern_lock:
            if self.log_patterns is None:
                path = log_patterns.log_path(self.kit_dir)
                rows = log_patterns.load_log(path) if path.is_file() else []
                self.log_patterns = log_patterns.mine(rows, self.catalog, self.session.original_path) if rows else []
                if rows:
                    counts = Counter(r.action for r in rows)
                    self.log_info = {
                        "rows": len(rows), "accepted": counts["accepted"], "changed": counts["changed"], "rejected": counts["rejected"],
                        "first": min(r.date for r in rows).isoformat(), "last": max(r.date for r in rows).isoformat(),
                    }
                for pattern in self.log_patterns:
                    if pattern.rule is not None and pattern.in_horizon:
                        self.candidates[pattern.id] = {"label": pattern.title, "rule": Rule.model_validate(pattern.rule), "origin": "the suggestion log"}
            return self.log_patterns

    # --- track B: the three steps -------------------------------------------------------------------------------

    def _need_analyst(self) -> Analyst:
        if self.analyst is None:
            raise BonusError("No language model is configured (OPENAI_API_KEY is not set).")
        return self.analyst

    def run_news(self) -> dict:
        """Step 1: which news items put the purchase plan at risk."""
        analyst = self._need_analyst()
        with self.lock:
            self.busy = "news"
            try:
                items = signals.load_news(self._news_dir())
                assessments = analyst.triage(items, self.catalog)
                by_file = {i.file_name: i for i in items}
                data = self.catalog.data
                self.news = sorted((
                    {
                        "file_name": a.file_name, "title": by_file[a.file_name].title, "source": by_file[a.file_name].source,
                        "date": by_file[a.file_name].date, "risk": a.risk, "why": a.why, "topic": a.topic,
                        "products": [data.products[p]["name"] for p in a.product_ids],
                        "suppliers": [{"id": s, "name": data.suppliers[s]["name"]} for s in a.supplier_ids],
                        "ask_supplier_ids": a.ask_supplier_ids,
                    }
                    for a in assessments
                ), key=lambda n: (RISK_ORDER[n["risk"]], n["date"]))
                self.inquiries, self.replies = None, None  # they belong to the earlier reading
                self._drop_candidates("B")
                self._save()
                return {"news": self.news}
            finally:
                self.busy = None

    def run_inquiries(self, supplier_ids: list[int] | None = None) -> dict:
        """Step 2: draft the inquiries. They are only shown; nothing is sent."""
        analyst = self._need_analyst()
        with self.lock:
            if self.news is None:
                raise BonusError("Read the news first.")
            self.busy = "inquiries"
            try:
                items = {i.file_name: i for i in signals.load_news(self._news_dir())}
                drafts, number = [], 1
                taken: set[int] = set()
                for n in self.news:
                    if n["risk"] not in ("high", "medium"):
                        continue
                    ask = [s for s in dict.fromkeys([*n["ask_supplier_ids"], *(supplier_ids or [])]) if s not in taken]
                    if not ask:
                        continue
                    assessment = signals.NewsAssessment(
                        file_name=n["file_name"], risk=n["risk"], why=n["why"], topic=n["topic"],
                        product_ids=[p for p, v in self.catalog.data.products.items() if v["name"] in n["products"]],
                        ask_supplier_ids=ask,
                    )
                    for draft in analyst.draft_inquiries(assessment, items[n["file_name"]], self.catalog):
                        taken.add(draft.supplier_id)
                        drafts.append({
                            "id": f"I{number}", "supplier_id": draft.supplier_id, "supplier_name": self.catalog.supplier_name(draft.supplier_id),
                            "to": f"{self.catalog.supplier_name(draft.supplier_id)} (sales team)", "news_file": n["file_name"],
                            "topic": n["topic"], "subject": draft.subject, "body": draft.body, "purpose": draft.purpose, "sent": False,
                        })
                        number += 1
                self.inquiries = drafts
                self.replies = None
                self._drop_candidates("B")
                self._save()
                return {"inquiries": self.inquiries}
            finally:
                self.busy = None

    def run_replies(self) -> dict:
        """Step 3: read the prepared reply of each supplier that has a draft, and find the constraints in it."""
        analyst = self._need_analyst()
        with self.lock:
            if not self.inquiries:
                raise BonusError("Draft the inquiries first. The replies are the answers to them.")
            self.busy = "replies"
            try:
                asked = {d["supplier_id"]: d["topic"] for d in self.inquiries}
                replies = [r for r in signals.load_replies(self._reply_dir(), self.catalog) if r.supplier_id in asked]
                readings = signals.read_all_replies(analyst, replies, self.catalog, asked)
                self.replies, number = [], 1
                self._drop_candidates("B")
                for reply, reading in zip(replies, readings):
                    entry = {
                        "supplier_id": reply.supplier_id, "supplier_name": reply.supplier_name, "file_name": reply.file_name,
                        "text": reply.text, "useful": bool(reading.useful and reading.candidates), "summary": reading.summary,
                        "no_effect": reading.no_effect, "candidates": [],
                    }
                    for candidate in reading.candidates:
                        rule = candidate.rule
                        if not rule.evidence:
                            rule = rule.model_copy(update={"evidence": [Evidence(file_name=reply.file_name, quote=candidate.quote)]})
                        cid = f"B{number}"
                        number += 1
                        self.candidates[cid] = {"label": candidate.title, "rule": rule, "origin": f"the reply of {reply.supplier_name}"}
                        entry["candidates"].append(self._candidate_view(cid, candidate.title, rule, candidate.quote, candidate.certainty))
                    self.replies.append(entry)
                self._save()
                return {"replies": self.replies}
            finally:
                self.busy = None

    # --- review: the planner's decision point ----------------------------------------------------------------------------

    def review(self, candidate_id: str) -> dict:
        """Hand a candidate to the session. It is validated, planned and checked, and then waits for approval."""
        self.patterns()
        candidate = self.candidates.get(candidate_id)
        if candidate is None:
            raise BonusError(f"There is no rule candidate {candidate_id}.")
        message = f"Review the rule {candidate_id} from {candidate['origin']}: {candidate['label']}"
        return self.session.review_rule(candidate["rule"], message)

    # --- what the web app shows ---------------------------------------------------------------------------------------

    def state(self) -> dict:
        patterns = self.patterns()
        active = {r.name for r in self.session.previous.rules}
        pending = self.session.pending
        reviewing = pending[0].rules[-1].name if pending and pending[0].rules and pending[1].rule else None

        def status(rule_name: str) -> str:
            return "active" if rule_name in active else ("reviewing" if rule_name == reviewing else "open")

        def pattern_view(p: log_patterns.Pattern) -> dict:
            view = p.to_json()
            view["status_in_plan"] = status(p.rule["name"]) if p.rule else None
            if p.rule:
                view["rule_summary"] = explain.describe_rule(Rule.model_validate(p.rule), self.catalog)
            return view

        replies = None
        if self.replies is not None:
            replies = [
                {**r, "candidates": [{**c, "status_in_plan": status(c["name"])} for c in r["candidates"]]} for r in self.replies
            ]
        return {
            "ready": self.analyst is not None,
            "busy": self.busy,
            "patterns": [pattern_view(p) for p in patterns], "log": self.log_info,
            "news": self.news, "inquiries": self.inquiries, "replies": replies,
        }

    def _candidate_view(self, cid: str, title: str, rule: Rule, quote: str, certainty: str) -> dict:
        problems = [i.message for i in value_issues(rule) + selector_issues(rule, catalog_with_rule_data(self.catalog, [rule]))]
        return {
            "id": cid, "title": title, "quote": quote, "certainty": certainty, "name": rule.name,
            "summary": explain.describe_rule(rule, self.catalog), "assumptions": rule.assumptions, "problems": problems,
            "rule": rule.model_dump(mode="json", exclude_none=True),
        }

    # --- saving ----------------------------------------------------------------------------------------------------

    def _drop_candidates(self, prefix: str) -> None:
        for key in [k for k in self.candidates if k.startswith(prefix)]:
            del self.candidates[key]

    def _save(self) -> None:
        if self.state_file is None:
            return
        try:
            payload = {"news": self.news, "inquiries": self.inquiries, "replies": self.replies, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.state_file.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload))
            temporary.replace(self.state_file)
        except OSError:
            pass

    def _restore(self) -> None:
        if self.state_file is None or not self.state_file.is_file():
            return
        try:
            saved = json.loads(self.state_file.read_text())
            self.news, self.inquiries, self.replies = saved.get("news"), saved.get("inquiries"), saved.get("replies")
            for reply in self.replies or []:
                for c in reply["candidates"]:
                    self.candidates[c["id"]] = {"label": c["title"], "rule": Rule.model_validate(c["rule"]), "origin": f"the reply of {reply['supplier_name']}"}
        except (OSError, ValueError, KeyError):
            self.news = self.inquiries = self.replies = None
            self._drop_candidates("B")
