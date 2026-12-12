# Our own evaluation

What we tested, how, the results per level, cost and response time, and the failures we know about.

## What was tested, and what was not

The AI step (language to typed rule) needs an OpenAI key. During development we had none, so **the AI step has not been run against a live model yet**. Everything after it has been tested end to end:

- `src/chainex/tests/oracle.py` is a stand-in AI step that returns the interpretation a correct model should return for each example message. With it the service ran through the kit's own `tests/run_tests.py` over HTTP: validation, planning, verification, approval, explanations and the interface.
- `src/chainex/tests/` has 25 unit tests (no key, no solver): scope resolution against the example numbers, days-of-stock conversion, data-gap and ambiguity detection, conflicts, capacity, operations.
- `PYTHONPATH=src python -m chainex.reference_eval` solves the example rules in our rule format and judges each plan with the kit's checker against each case's own reference checks and reference cost.

## Results with the stand-in AI step (kit test script, 17 example cases, 33 turns)

Solver limit 20 s per solve, this machine (12 cores).

| Level | Points | Notes |
|---|---|---|
| 1 Simple | 2.98 / 3 | cost score 0.98 on ex-03 |
| 2 Combined | 7.00 / 7 | |
| 3 Documents | 3.96 / 4 | |
| 4 Difficult | 7.00 / 7 | questions and declines named the cause: Mekoralis missing country, the 45-day snack rule against a 30-day maximum, 90 days against warehouse capacity |
| 5 New concept | 1.95 / 2 | |
| Long (10 turns) | 9.25 / 10 | turn 9 scored 0.70 (cost); turns 1-3 score 1.00 |
| **Total** | **about 98%** | 91.1% in the first run, then ex-11 rerun after a fixed bug: 2/2 |

The 98% is an upper bound for what the rest of the system can do. The score of the real system is capped by the AI step, which is not measured yet.

## Cost and time

- Costs of the examples: -0.04% to +3.8% above the reference cost, except in the long case, where later turns reached +8% to +13% at a 20 s limit. The cost score is 1 within 1% and falls to 0 at 10%.
- Response time per turn: 25 to 30 s at the 20 s limit (one solve per `/message`; `/approve` answers from the cache). The long case took 300 s in total. The basic plan is cached at build time.
- The time budget of the final test is 120 minutes for about twice as many cases. At about 30 s per turn this fits; at the default 30 s limit and on 4 CPUs it needs to be measured.

## Known failures and risks

1. **AI step not tested live.** The prompt and the strict output schema are written and the schema is checked offline, but wording robustness, wrong ids and needless questions have not been measured. This is the largest risk. First job once a key is available: run the 17 examples plus reworded variants and count unnecessary questions.
2. **Cost in long conversations.** The more rules are active, the harder the model is; at a short limit the plan is a few percent too expensive (ex-16 turns 5, 7, 8, 10). Fixes to try: a longer limit when few turns remain, better warm starts, tighter variable bounds.
3. **4 CPUs.** All timings are from a 12-core machine. The planner asks for 8 workers; the real container has 4.
4. **Docker image not built.** Docker was not available on the development machine, so `Dockerfile` (now at the repository root) is untested (it only installs requirements, runs `chainex.precompute` and starts `chainex.server`).
5. **Vocabulary limits.** Not covered: `stock_value_max` and `cost_max` checks, creating new supplier lanes, rules about shelf-life expiry of stock, and soft preferences ("prefer supplier X"). Such rules are declined with a reason, not approximated.
6. **Unsupported situations that need a human decision:** a rule that is only feasible by breaking an existing one asks whether to replace it; it never replaces silently.
7. **Rules that look at infeasibility** use up to 8 s per probe and at most one probe per active rule; with many active rules this adds a few minutes in the worst case.
