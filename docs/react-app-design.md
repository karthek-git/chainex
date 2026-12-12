# Chainex web app: design

Status: built. Changes since approval, all requested during the build:

- The plan and the chat were merged into one **Workspace** page: the plan on the left, the chat on the right. While a proposal is pending, its changes are laid over the plan table and are marked as not active until approved.
- The **What-if** feature (page, button and backend) was removed completely. A pending proposal already is a preview, because nothing is active until the planner approves, and Reject costs nothing. Sections below that mention what-if describe the original plan.
- The navigation rail is collapsed to icons and expands over the page on hover.
- The colour seed is Google blue.

## 1. Intent

The planner at a consumer-goods company teaches the system purchasing rules in plain language. They need to see what the system understood, what it would change in the plan and what it cost, then approve or reject it. They also need to see the active rules, where the data is wrong, and how the plan has moved over time.

The web app is that planner's workspace. It is a tool to keep using, not only a demo. It sits on top of the existing service (`src/chainex`), which already interprets, validates, plans and verifies. The app shows those results; it never computes plan numbers itself.

## 2. Goals, non-goals, anti-goals

**Goals**
1. A chat where a planner sends a rule (with optional attachments: `.txt`, `.eml`, `.csv`, `.pdf`) and gets one of four reply kinds: proposal, question, data gap, decline.
2. Approve or reject a proposal explicitly, and see its effect first: cost change, order lines added, removed and changed, and the explanation.
3. ~~What-if preview~~ (removed, see the status note).
4. Active rules in plain English, each with a "remove" action that goes through the normal chat path (and so through the same checks and approval).
5. **Rule history:** every add, replace and remove with time, the message it came from, the cost before and after, and the explanation.
6. The plan as a table (names, not ids), the cost by part, and a chart of cost after each approved step.
7. A data-issues panel listing the problems the system found in the data (missing country, inconsistent country spelling, missing lead time, impossible shelf life).
8. Rules survive a restart of the local app (they are saved under `state/persist/`).
9. Built with Google's Material Design 3 components.

**Non-goals**
- Login, users or roles. This is a local single-planner tool; the server must not be exposed to the internet as it is.
- Editing rules through forms. Rules are only created through chat, so every rule passes the same interpretation and validation.
- Mobile layout polish, translations, Material 3 *Expressive* (not available for the web from Google).
- Changing the interface the automated test uses (`/health`, `/reset`, `/message`, `/approve`, `/plan`, `/rules`).

**Anti-goals** (the app fails even if it "works" if it does this)
- Hides the checks. A proposal must show cost change and what the system verified.
- Approves anything automatically, or makes a rule active before the planner clicks approve.
- Shows numbers it calculated itself instead of numbers from the server.
- Looks finished while a solve is running. Long calls (up to a minute) must show clear progress.

## 3. Constraints

- The service exposes the six interface calls plus `GET /api/state`. It already serves a built app from `src/web/dist`, so one container serves API and UI.
- A rule change takes 30 to 60 seconds to solve. The UI has no streaming in version 1, so it shows a progress state and blocks conflicting actions.
- The solver runs one job at a time (a lock in the session). Messages queue behind each other.
- Docker image: the built app goes into the image; Node is a build-time tool only (multi-stage build).
- `/reset` must keep wiping rules, because the automated test calls it before every case.

## 4. Approaches considered

**A. Vite + React 19 + TypeScript, Google's `@material/web` components, our own components for the gaps (chosen).**
`@material/web` is Google's official M3 implementation for the web. It is in maintenance mode: no new components or features, but not deprecated. As far as we know it has buttons, text fields, chips, lists, dialogs, tabs, select, switch and progress indicators, and lacks card, top app bar, navigation rail, snackbar and data table. We build those small pieces ourselves with the same M3 tokens, and we keep `@material/web` behind a handful of wrapper files so it can be replaced.

**B. MUI.** React-native and actively maintained, with a broader component set (tables, snackbar, app bar). Its default look is its own variant of Material, and its Material 3 support is something we did not verify. Rejected because the request is for Google's M3 components, and the look would need heavy theming to match.

**C. Community React wrappers around `@material/web` (for example `material-web-components-react`, `m3x`).** Less glue code. Rejected because maturity and maintenance are unknown, and they add a second dependency that can break on its own.

**D. Server-rendered pages with htmx, no React.** Smallest build. Rejected because you asked for React, and rich client state (progress, previews, history views) is simpler in React.

## 5. Design

### 5.1 Layout

Desktop-first. A navigation rail on the left, a top app bar, the page in the middle, and (on the Chat page) a side panel with the live cost and the active rules.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ☰ Chainex            Cost 266,150 € · +0.2% vs basic plan     ⚠ 3  ⋮ Reset │
├────┬─────────────────────────────────────────────────┬───────────────────┤
│ 💬 │ CHAT                                              │ ACTIVE RULES (2)  │
│ ☑ │  you  Keep 30 days of safety stock for drinks     │ R1 Drinks ≥30 d.. │
│ 🕘 │  ┌ Proposal ─────────────────────────────────┐    │ R2 No orders to.. │
│ 🔍 │  │ I understood: all Drinks keep at least 30 │    │   [Remove]        │
│ 📋 │  │ days of stock at week end, both warehouses │    │───────────────────│
│ ⚠  │  │ Cost +4,400 €   3 lines added  1 changed   │    │ COST BY STEP      │
│    │  │ Checked: plan obeys all rules              │    │  ▂▃▅  (chart)     │
│    │  │            [Reject]  [Approve]             │    │                   │
│    │  └────────────────────────────────────────────┘    │                   │
│    │  [📎] [ Type a rule…            ] [➤]  │                   │
└────┴─────────────────────────────────────────────────┴───────────────────┘
```

Rail destinations (now): **Home** (the page that held the plan and the chat; id `workspace`), **Rules**, **History**, **Data issues**. A badge on Data issues shows the count.

### 5.2 Reply cards

| Reply | Colour role | Shows | Actions |
|---|---|---|---|
| proposal | primary container | the rule in words, assumptions, cost change, line changes, "checked by the system" | Approve, Reject |
| question | secondary container | the question, naming the product, supplier or rule | answer in the composer |
| data gap | error container | the missing or wrong value and where it is | answer in the composer, or open Data issues |
| decline | surface variant | why it cannot be supported | none |

A card never offers Approve unless the server returned a proposal with a verified plan.

### 5.3 Pages

- **Chat:** conversation, composer with attach, progress bar while a call runs, side panel.
- **Rules:** one card per active rule: id, plain-English summary, assumptions, the evidence quote if it came from a document, and Remove (which sends "Remove rule Rn" through chat).
- **History:** a timeline of approved changes: time, operation, the planner's message, summary, cost before and after, the explanation text.
- **Plan:** a table of order lines (supplier, product, warehouse, order week, quantity, price) with filters, and the cost by part. Read-only.
- **Data issues:** the findings of the data audit; each shows what is wrong, which rules it would block, and how the planner can fix it in chat ("Mekoralis Trading is in Vietnam").

### 5.4 Material 3 usage

- Colour: a seed colour run through `@material/material-color-utilities` to get the M3 tonal palette, applied as `--md-sys-color-*` CSS variables; light and dark follow the operating system.
- From `@material/web`: filled, tonal, outlined and text buttons, icon buttons, FAB (Send), outlined text field, filter and assist chips, switch, tabs, select, list, dialog, circular and linear progress, divider, ripple.
- Our own, styled with the tokens: card (filled, elevated, outlined), top app bar, navigation rail, snackbar, data table, timeline, simple SVG chart.
- Typography and shape follow the M3 type scale and shape tokens.

### 5.5 Backend additions

All new calls live under `/api/`. The six interface calls do not change.

| Call | Purpose | Notes |
|---|---|---|
| `POST /api/reject` | discard the pending proposal | `{"status":"ok"}`; the live plan is untouched |
| `GET /api/plan/summary` | the plan with names for the Plan page | cost, cost parts, lost sales, order lines with supplier, product, warehouse names and prices |
| `GET /api/history` | rule history | entries: time, operation, rule id, message, summary, cost before and after, explanation |
| `GET /api/state` (extended) | adds `cost_history`: one entry per approved step | for the chart |

### 5.6 Persistence

- Directory: `state/persist/` at the repository root, git-ignored. It holds the working database (the service stops writing into `challenge/data/`), `rules.json` (the active rules) and `history.json`.
- On start the service reloads the saved rules and re-plans once with them; `/reset` clears rules and history and deletes the saved files.
- `STATE_DIR` overrides the folder. In the Docker image there is no volume, so the final test starts clean.
- Risk to watch: a stale saved rule set must never leak into the automated test. The test calls `/reset` first, which wipes it.

### 5.7 Frontend structure

```
src/web/
  package.json  vite.config.ts  index.html
  src/
    main.tsx  App.tsx
    api/        client.ts  types.ts          (typed fetch for every call)
    theme/      tokens.ts  theme.css         (M3 colour, type, shape)
    md/         Button.tsx TextField.tsx ... (wrappers around @material/web)
    ui/         Card.tsx TopAppBar.tsx NavRail.tsx Snackbar.tsx DataTable.tsx Chart.tsx
    features/   chat/  rules/  history/  workspace/  data-issues/
    state/      store.ts                     (small store; refetch /api/state after each call)
```

No state library beyond a small store. Every mutation refetches `/api/state`, so the UI cannot drift from the server.

### 5.8 Build and deploy

- Development: `npm run dev` on its own port, proxying `/api` and the six calls to `localhost:8000`.
- Production: `npm run build` writes `src/web/dist`, which the service already serves.
- Docker: a build stage on `node:24` builds the app, and the Python stage copies `dist`. The final image carries no Node.

### 5.9 Testing

- Backend: pytest for each new call, using the stand-in AI step; includes that `/reset` wipes saved state.
- Frontend: Vitest and Testing Library for the card logic (Approve only on a verified proposal), the API client and the store; one smoke test of the full flow against the stand-in service.
- Accessibility: keyboard use of every action, an `aria-live` region for replies, colour contrast from the M3 tokens.

## 6. Build order

1. Backend: reject, plan summary, history, cost history, persistence in `state/persist/`.
2. (removed)
3. Frontend shell: theme, app bar, rail, API client, store.
4. Chat with the four reply cards and Approve and Reject.
5. Rules page and the side panel.
6. History and the cost chart.
7. (removed)
8. Plan table and Data issues.
9. Docker build stage and README.

## 7. Calls we made (change any of them)

- Seed colour: a teal-green, suggesting supply chain and calm; light and dark follow the OS.
- The rail has six destinations; Chat is the home page.
- Rule removal goes through chat so it passes the same checks and needs approval.
- No streaming in version 1; a long solve shows a progress bar and a message that it can take up to a minute.
- CORS stays permissive for local use only.

## 8. Left to the builder

Exact component styling, the chart implementation (hand-drawn SVG is enough), table paging, copy for empty states and error messages, and how the wrappers hide `@material/web` details.
