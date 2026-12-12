# Our own evaluation

What we tested, how, the results per level, cost and response time, and the failures we know about.

## What was tested

- **Unit and integration tests:** `src/chainex/tests/`, 65 tests, all passing. They cover scope resolution, days-of-stock conversion, data gaps, ambiguity, conflicts, capacity, the rule vocabulary (per week and per month limits, new lanes, stock value, total cost), the tie-break, both bonus tracks and the service flow. A stand-in language step (`oracle.py`) returns the interpretation a correct model should give, so these tests need no key.
- **Web app:** 19 vitest tests, `tsc --noEmit` clean, production build succeeds.
- **The kit's own test script** (`challenge/tests/run_tests.py`, 17 example cases, 33 turns) against the running service, with the real model and the kit's checker.
- **Container:** the image builds with Podman from `Dockerfile` and runs with `--cpus=4 --memory=6g`.

## Results with the real model (17 cases)

| Run | Model | Score |
|---|---|---|
| First live run | `gpt-5.5` | 99.1% |
| Second model | `gpt-6.2-sol` | 95.4% (before the ex-03 fix) |
| After the vocabulary extension and the tie-break change | `gpt-6.2-sol` | 72.2% (see below) |
| After the fix | `gpt-6.2-sol` | **99.9%** |

Final run by level: Level 1 3.00/3, Level 2 7.00/7, Level 3 4.00/4, Level 4 7.00/7, Level 5 2.00/2, long case 9.92/10.

### The regression we found and fixed

The tie-break prefers the active plan when two plans cost the same (a 0.01 euro penalty per unit of difference). With it on, five cases (ex-09, ex-11 turn 2, ex-12, ex-13 turn 2, ex-17) answered "no plan can satisfy all active rules", although the rules are feasible. With the tie-break off they pass. The solver (OR-Tools 9.15) reports INFEASIBLE in presolve for some models that contain its absolute-difference terms; one order line (Mekoralis, week 1) is enough to trigger it, and a very wide variable domain hides it. We did not find the solver-side reason. The fix is in `engine.solve_rules`: when a solve with the tie-break is INFEASIBLE, it is repeated without the tie-break, and only that result decides feasibility. `test_the_tie_break_never_makes_a_possible_rule_impossible` guards it.

## Cost and time

- The tie-break matters for the long case: ex-16 scored 9.25 without it and 9.42 to 9.92 with it.
- Response time per turn is 30 to 75 s. In the container with 4 CPUs each case took 68 to 73 s against 40 to 48 s on the development machine (12 cores). One solve per `/message`; `/approve` answers from the cache; the basic plan is precomputed at build time and the container is ready in under a second.
- The limits of the final test (5 minutes per call, 120 minutes in total) fit with room to spare.

## Bonus tracks

- **Track A (rules nobody wrote down):** `suggestion_log.csv` is mined with plain statistics, without a model. It proposes two rules with their evidence (Mekoralis in multiples of 500: 90 for, 0 against; Wiszelka closed in week 8: 9 for, 0 against), shows a third that lies outside the plan, and lists what it did not propose with the reason (for example one-time decisions, and a seasonal rise of +15 to +17% where 53 rows show no change). All 612 kept rows were checked against the order database and match exactly.
- **Track B (news to rules):** against the real model, `python -m chainex.tests.bonus_eval` found 11 of the 12 expected constraints with one extra. The difference is the Mekoralis closure around Tet, where the date is vague: the model blocked weeks 5 to 7 and the reference says 5 to 6; it correctly marked that reading "assumed". All six news items got an acceptable risk level and all quotes were real. Every proposal goes through the same validation, solve and check as a planner's rule and waits for approval.

## Known failures and risks

1. **Model wording.** Scores come from 17 cases plus the bonus material. Reworded requests in the final test may still produce a needless question (score 0) or a wrong plan (-0.5). Mitigation: strict output schema, validation before solving, every plan checked by the kit's checker before it is shown.
2. **Cost in long conversations.** The more rules are active, the harder the model; the last long-case turn can end a few percent above the reference. The tie-break and warm starts reduce it.
3. **The solver quirk above.** The fallback decides feasibility correctly, but a solve that falls back takes about twice as long. We have only seen it in cases that finish well within the limits.
4. **Vocabulary limits.** Not covered: shelf-life expiry of stock and soft preferences ("prefer supplier X"). Such rules are declined with a reason, not approximated. The stock value cap counts each unit at the lowest purchase price.
5. **Rules that look at infeasibility** use up to 8 s per probe and at most one probe per active rule; with many active rules this adds a few minutes in the worst case.
6. **Track B quality depends on the model.** The reading is not deterministic; vague dates may shift by a week, which is why uncertain readings are marked "assumed" and shown for review.
