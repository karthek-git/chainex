# Chainex: rules in plain language become a purchase plan

This repository is our solution to the Spherecast challenge. The starter kit is in `challenge/` and is unchanged; its README is `challenge/README.md`.

**Run it**

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # requirements.txt is at the repository root
export OPENAI_API_KEY=...            # only from the environment; OPENAI_MODEL selects the model
PYTHONPATH=src python -m chainex.server   # http://localhost:8000 (interface of INTERFACE.md)
python challenge/tests/run_tests.py --url http://localhost:8000
```

Docker, as in the final test (from the repository root): `docker build -t team . && docker run -p 8000:8000 --cpus=4 --memory=6g -e OPENAI_API_KEY=... team`. Podman builds the same `Dockerfile`. Open `http://127.0.0.1:8000/` for the planner's app: plan and chat side by side, the active rules, the history, the data issues, and the two bonus tracks.

**Where things are**

| What | Where |
|---|---|
| How it works: rule format, solver adapter, validator, session, HTTP | `src/chainex/` (`schema.py`, `engine.py`, `validator.py`, `session.py`, `server.py`) |
| Decision log (one page) | `docs/DECISIONS.md` |
| **Presentation** (PowerPoint, 7 slides) | `docs/Chainex-presentation.pptx` |
| Reworded example cases (32) and how to run them | `src/chainex/tests/variants/` |
| Our own evaluation: results per level, cost, time, known failures | `docs/EVALUATION.md` |
| The rule format with examples, and its JSON schema | `docs/schema.md`, `docs/schema.json` |
| **Bonus track A**: rules found in the planners' log | `src/chainex/bonus/patterns.py`; the page "Insights" |
| **Bonus track B**: from news to supplier replies to rules | `src/chainex/bonus/signals.py`, `service.py`; the page "Signals"; evaluation `python -m chainex.tests.bonus_eval` |
| Tests that need no API key | `python -m pytest`; the stand-in AI step for the kit's test script is `src/chainex/tests/oracle.py` |
| The example rules written in our rule format | `src/chainex/reference_rules.py`, run with `PYTHONPATH=src python -m chainex.reference_eval` |

**The idea in four lines.** The AI step translates a message and its documents into a typed `Rule`. Code that exists before the test validates it (missing data, unclear scope, conflicts, capacity), the CP-SAT solver plans with all active rules, and the kit's checker verifies the plan. Only then does the system propose; the planner approves; the rule goes live with an explanation of what it changed.

