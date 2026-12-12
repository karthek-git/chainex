# Decision log

One page: the main decisions, the alternatives we rejected, and why.

## 1. Rules are typed data, written by the AI and applied by code that exists before the test

**Decision.** The AI step turns a message into a `Rule` (`src/chainex/schema.py`): a list of *constraints* and *data changes*. Each has a `Where` selector (products, suppliers, warehouses, weeks) and one of nine constraint rule types (stock minimum and maximum, order line limit, totals per period, multiples, minimum order, lost sales, stock value, cost). A deterministic engine (`src/chainex/engine.py`) turns each kind into CP-SAT constraints on the kit's planner model.

**Why.** The brief rewards "general parts that combine in new ways" and forbids code per rule. A new rule that fits the parts needs no new code; a rule that does not fit is declined honestly, not approximated.

**Rejected.**
- *The model writes constraint code.* Flexible, but breaks "rules are data", cannot be reviewed, and a bad program silently buys the wrong goods.
- *One template per example rule.* Scores well on the examples and breaks on the unseen rules.
- *A custom rule language with a parser.* More room than the typed parts, but it adds a parser and a new failure mode for little gain here.

## 2. The model translates; code decides

**Decision.** The model never decides feasibility, conflicts or missing data. `src/chainex/validator.py` does, in four stages: values and operation, selectors (missing country, unclear "any/all supplier", unknown category), static conflicts and capacity, then the solver. The reply type (`proposal`, `question`, `data_gap`, `decline`) comes from those checks. The prompt tells the model to *propose* clear rules and leave conflicts to the program.

**Why.** An unnecessary question scores 0 and a wrong plan presented as correct scores -0.5. Deterministic checks give the same answer every time and can name the exact cause (product, supplier, rule, value), which the test and the planner both need.

**Rejected.** Letting the model decide when to ask. It asks too often on clear rules and too rarely on conflicts, and its wording cannot be tested.

## 3. Nothing is proposed that was not planned and verified

**Decision.** At `/message` the system already solves the plan and re-checks it with the kit's checker against the rule in the checker's own format. Only then does it propose. `/approve` activates and returns the cached plan; `/plan` keeps returning the live plan until then.

**Why.** A proposal then includes the real cost and plan change, an infeasible rule is caught before approval, and the system never claims something its own check disproves.

**Rejected.** Planning only at approval: cheaper per call, but the planner approves blind and an impossible rule is found too late.

## 4. Data problems are found by code and reported, never filled in

**Decision.** `Catalog.audit()` lists gaps in the data (missing supplier country, missing lead time, shelf life of 0, a country written as `TH`). Selectors that depend on a gap return an issue naming it. A value the planner states in the conversation ("Mekoralis Trading is in Vietnam") becomes a `supplier_country` data change. Spelling variants of a country are read as the same country and shown as an assumption in the proposal.

**Rejected.** Silently skipping or guessing a value, which the brief forbids.

## 5. Solver time is a budget

**Decision.** The plan without rules is calculated at image build time and cached by a hash of the data. Each rule change is solved with a fixed deterministic-time limit (`CHAINEX_SOLVE_TIME`) and warm-started from the live plan. Same rules and data give the same plan.

**Trade-off.** A short limit keeps all cases inside the 120-minute budget but leaves some cost on the table in long conversations (see EVALUATION.md).

## 6. Explanations are built from the plan, not written by the model

**Decision.** `src/chainex/explain.py` compares the old and new plan and states the cost change by part, the order lines added, removed or changed, the units per supplier, and which rule was added, replaced or removed.

**Why.** An explanation that is generated from the data cannot describe a change that did not happen.

## 7. The rule format is wide enough for what suppliers actually write

**Decision.** Two things were added after reading the supplier replies of the bonus track: a limit can apply *per week* or *per month* (`aggregate.per`), and a supplier can *offer a product it did not offer before* (a `lane` data change: price, lead time, minimum order). Also added: `stock_value_max` and `cost_max`, which the kit's checker supports. Every new part is compiled twice, once for the solver and once in the checker's format, and every plan is verified by the checker before it is proposed.

**Why.** Replies like "at most 1,500 units per week" or "we can offer it for 1.58 euros" are the normal way a supplier states a constraint. Without these parts the system would decline them. A month is the calendar month of the Monday of the week, stated as an assumption on the rule.

## 8. Bonus tracks: the system proposes, the planner decides

**Track A (rules nobody wrote down).** `src/chainex/bonus/patterns.py` is plain statistics, no AI: the same log always gives the same findings, and every number can be checked by hand. It looks for two patterns (every order to a supplier is a multiple of N; a supplier is rejected in the same weeks every year) and reports how many rows support and how many speak against, with example rows. It also reports what it looked at and *rejected*: a cap on order size that is not in the data, and one-time decisions with the reason. *Rejected:* asking a model to find patterns; it would make confident, unrepeatable claims.

**Track B (news to supplier replies to rules).** The language model reads the news, drafts inquiries and reads the prepared replies (`src/chainex/bonus/signals.py`). Each step is shown to the planner; nothing is sent. Every constraint in a reply becomes one rule candidate, with the quote it comes from, and a vague reply ("the first half of February") is marked as an assumption. A reply with nothing useful says so.

**The gate for both.** A candidate is not special: *Review* hands it to the same validation, planning and checker as a rule that the planner typed, and it waits for approval (`Session.review_rule`). Nothing found by the system is ever active without that approval.

**Why this split.** Statistics where the answer is a count (A), language where the input is language (B), and the same deterministic checks in front of both.
