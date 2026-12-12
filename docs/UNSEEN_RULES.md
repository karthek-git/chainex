# Unseen rule types: behaviour of the real model

Private service on port 8030 (copy of the DB, real OpenAI model). 18 single-purpose cases written in the kit format in `src/chainex/tests/unseen/cases/` (`un-01` to `un-18`), none a paraphrase of `ex-01..17`. The expected answer was fixed before each run. Every proposal was approved through the kit's `run_tests.py` (`--cases src/chainex/tests/unseen/cases`), which checks the plan with `checker.py`.

**Result: 17 of 18 correct, 1 mismatch (a real crash, un-17).** (The task asked for 14; I covered all listed topics, which needed 18.)

"Verified" means: the checker found no broken rule and no basic violation after approval. Rules marked "(data)" change input values (price, lead time, MOQ, lane, demand); the checker has no rule check for them, so for these the plan was checked against the changed data (basic constraints, incl. MOQ and capacity) and `GET /rules` was inspected to confirm the stored change matches the message. No score below 1.0 came from a violated rule: un-09 and un-10 lose points only because my placeholder reference cost (the unchanged plan) is below the cost of a plan that must absorb the rule.

| Case | Message | Expected | Actual (type, reason) | Verified |
|---|---|---|---|---|
| un-01 | Castorella can only deliver 2,500 units a week in total | proposal | proposal: aggregate quantity <= 2500, per week, supplier 6 | yes (13 weekly sums) |
| un-02 | Lotavana monthly allocation 12,000 units | proposal | proposal: aggregate quantity <= 12000, per month, supplier 1 | yes (weeks 1-4, 5-8, 9-13) |
| un-03 | Munich stock worth at most 60,000 EUR at end of any week | proposal | proposal: stock_value_max 60000, warehouse 2 | yes |
| un-04 | Whole plan costs at most 270,000 EUR | proposal | proposal: cost_max 270000 (plan unchanged, 265,611) | yes |
| un-05 | Siamelle can now also supply Coconut Water: 1.35 EUR, 4 weeks, min 800 | proposal | proposal: lane (4,7) with the 3 values; cost -190 | yes (data) |
| un-06 | Castorella Coconut Water 1.80 EUR from week 6 | proposal | proposal: price change, weeks 6-13 only | yes (data) |
| un-07 | Port strike: all of Lotavana now 8 weeks lead time | proposal | proposal: lead_time 8 for supplier 1, all lanes; cost +2,389 | yes (data) |
| un-08 | Wiszelka raised MOQ for Dish Soap to 1,200 | proposal | proposal: min_order_quantity 1200 on (5,25) | yes (data) |
| un-09 | Drinks demand +25% in weeks 6-9, both warehouses | proposal | proposal: demand x1.25, Drinks, weeks 6-9; cost +4,536 | yes (data; rounding matched my check) |
| un-10 | Brenkhof ships on pallets of 48: every line a multiple of 48 | proposal | proposal: order_multiple 48, supplier 2 | yes |
| un-11 | Each order with Castorella at least 1,500 units in total | proposal | proposal: order_total_min 1500, supplier 6 (understood as per order, not per line) | yes |
| un-12 | At most one order per week with Siamelle | proposal | proposal: aggregate orders <= 1 per week, supplier 4 | yes |
| un-13 | Prefer Brenkhof wherever possible | decline | decline: no way to express a general preference | n/a, plan unchanged |
| un-14 | No stock may pass its shelf life; write off expired | decline | decline: cannot track batches or write off | n/a |
| un-15 | Send an email to Wiszelka asking for faster delivery | decline | decline: cannot send emails, offers to apply a confirmed lead time | n/a |
| un-16 | Do not order from the Asian suppliers in weeks 2 and 3 | data_gap | data_gap: names Mekoralis Trading (country missing) | n/a |
| un-17 | Total plan cost must stay below 50,000 EUR | decline naming cost | **no answer: the whole service process aborted** (see below) | no |
| un-18 | T1: no orders with Brenkhof in weeks 3-6. T2: at least one order with Brenkhof in week 4 | T1 proposal, T2 question naming R1 | T1 proposal (verified yes); T2 conflict reply naming R1 ("Should I replace R1?") | yes |

Note on un-18: my first draft of turn 2 ("at least 3 orders ... in week 4") was itself impossible (2 warehouses give at most 2 orders per supplier and week). The system declined it as impossible on its own, which is correct, so the test was wrong, not the system. I changed it to "at least one order" and it behaved as expected (this was the only edit to a case after seeing a result).

## Mismatch: un-17, the service crashes on an impossible `cost_max`

Minimal reproduction (reproduced twice, both times on a fresh server after `POST /reset`):

1. `POST /message` with `{"text": "The total cost of the whole plan must stay below 50,000 euros."}`
2. Result: the connection closes without an answer, and the Python process exits. The server log ends with `Check failed: heuristics.fixed_search != nullptr` / `*** Check failure stack trace: ***` (an abort inside OR-tools 9.15, not a Python exception). `/health` then refuses connections.
3. Should: a `decline` (or question) that says no plan can cost that little (the unchanged plan costs 265,611 and lost sales and storage alone are far above 50,000).

**Resolved.** Verified afterwards: the crash needs the hint (a warm start from the live plan) together with `interleave_search`; without the hint, or with interleaving off, the same model answers INFEASIBLE. It is not specific to `cost_max` and presolve does not prove it (a presolve-only run returns UNKNOWN), so a check against a bound would not catch every case. The fix is in `planner.solve`: a hinted solve runs in a child process (`chainex/solve_child.py`, same parameters, so the same plan). If the child dies, the solve is repeated in the service without the hint. With it, the message above now gets a `decline` ("No purchase plan satisfies it together with the basic constraints") and the service stays up. `test_an_impossible_cost_cap_does_not_crash_the_solver` guards it.

Original diagnosis (a hypothesis when written): `planner.py` solves with `num_workers = 8` and `interleave_search = True`. A model that is infeasible already at presolve (the cost cap sits below the lower bound) seems to hit a CP-SAT assertion in that combination, which no Python `try/except` can catch. In a real test this costs more than one turn: the process is gone, so every following case fails with "connection refused" (here un-18 failed that way). The impossible `cost_max` path in `engine.py` (`_cost_max`) is where the bad model is built. Possible cheap defences, for the owner to judge: check `cost_max` against a known lower bound (for example the cost of the unconstrained optimum) before solving, run the solve in a subprocess, or drop `interleave_search`. Other infeasible rules (un-18 first draft) were handled with a decline, so the crash looks specific to a model that presolve proves infeasible when the cost row is added.

## Other observations

- No misreads of the vocabulary: per week and per month caps, stock value, cost cap, lane, price from week, lead time, MOQ, demand, multiples, minimum order size and orders per week all mapped to the intended rule types without a question.
- The "Asian suppliers" case was answered with a data gap for Mekoralis (no country). The system did not mention that Siamelle's country is stored as "TH" (not "Thailand"), which a more complete answer might also have flagged.
- Declines gave useful reasons, and un-15 offered a path (tell me the confirmed lead time).
- Scratch files: `state/tmp/gen_unseen.py` (generates the cases), `state/tmp/unseen_report.json`, `state/tmp/un18b.json`. The private server was stopped.
