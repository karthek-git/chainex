---
marp: true
title: Chainex
paginate: true
---

# Chainex
### Rules in plain language become a verified purchase plan

CSEE x Spherecast: "Can Your AI Manage a Supply Chain with All Its Rules?"

---

## The problem

- A 13-week purchase plan for 4 retailers, 2 warehouses, 6 suppliers.
- Planners state rules in words, in emails, PDFs and CSVs: "keep 30 days of stock for drinks", "no orders from Wiszelka in weeks 4 to 6".
- Each rule can be unclear, conflict with another, need data we do not have, or be impossible.
- A wrong plan costs more than no plan.

---

## The idea: the model translates, code decides

1. **Language model**: message and documents become a typed `Rule` (nine constraint types, data changes, an explicit selector of products, suppliers, warehouses and weeks).
2. **Validator** (code): missing data, unclear scope, conflicts, capacity. It names the cause.
3. **CP-SAT solver**: plans with all active rules, warm-started from the live plan.
4. **The kit's checker** re-verifies the plan before we propose it.
5. **The planner approves.** Only then is the rule active.

Rules are data. New rules need no new code.

---

## Four answers, as the brief asks

| Answer | When |
|---|---|
| `proposal` | Clear and possible. Shows cost, changes by part, lines added or removed. |
| `question` | Ambiguous in a way that changes the plan, or conflicts with an active rule. |
| `data_gap` | A value is missing or wrong in the data (Mekoralis has no country). Never guessed. |
| `decline` | Impossible, or outside the rule types. Says why. |

An unnecessary question scores 0, so the code asks, not the model.

---

## Explanations are built from the plan

Cost change by part (purchases, fees, storage, lost sales, value of remaining stock), the order lines added, removed or changed, the units per supplier, and which rule was added, replaced or removed.

Generated from the old and new plan, so it cannot describe a change that did not happen.

---

## Results

- 17 example cases with the real model: **99.9%** (Level 1 3/3, 2 7/7, 3 4/4, 4 7/7, 5 2/2, long case 9.92/10).
- 32 reworded copies: **100%**, no needless question.
- 65 backend tests and 19 web tests pass.
- Runs in the 4-CPU, 6 GB container; ready in under a second (plan precomputed at build).

---

## A bug we found and fixed

Adding a tie-break (prefer the active plan when costs are equal) dropped the score from 99% to 72%: five cases answered "no plan possible" for feasible rules.

The solver reported INFEASIBLE in presolve for models with absolute-difference terms. Fix: when that happens, solve again without the tie-break, which alone decides feasibility. A regression test guards it. Score back to 99.9%.

---

## The planner's app

Plan and chat side by side; the chat expands over the plan. Active rules, history, data issues. Proposals show a preview of the plan change before anything goes live.

Built with React and Material 3. The kit's interface (`/health`, `/reset`, `/message`, `/approve`, `/plan`, `/rules`) is the only thing the final test uses.

---

## Bonus A: rules nobody wrote down

Plain statistics on `suggestion_log.csv` (635 rows), no AI, so the same log gives the same result.

- Mekoralis is always ordered in multiples of 500: **90 for, 0 against**.
- Wiszelka gets no orders in week 8: 9 for, 0 against, in 2 different years.
- Castorella week 33: found, but outside the plan, so no rule.
- One-time decisions and a seasonal rise are **listed with the reason they were not proposed**.

All 612 kept rows match the order database. Each proposal waits for approval.

---

## Bonus B: from news to rules

News → which items matter → inquiries to suppliers (drafted, never sent) → prepared replies read into candidate rules, each with a quote.

- Real model: 11 of 12 expected constraints found, 1 extra; vague dates are marked "assumed".
- Two new rule parts came from the replies: limits per week or month, and a supplier offering a new product.
- Every candidate goes through the same validation, solve and check as a typed rule.

---

## What we would do next

- More rule types: soft preferences ("prefer supplier X"), shelf-life expiry.
- Better cost in long conversations (more solver time when few turns remain).
- Test on rule types the examples never use.

Repository: `README.md` lists the code, decision log, evaluation, schema and this deck.
