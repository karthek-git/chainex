import type { ReactElement } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api/client";
import type { AppState, BonusState, PatternView } from "../../api/types";
import { StoreProvider } from "../../state/store";
import { InsightsPage } from "./InsightsPage";
import { SignalsPage } from "./SignalsPage";

const app: AppState = {
  ready: true, busy: null, rules: [], pending: null, cost: 1000, cost_parts: {}, basic_cost: 1000, order_lines: 0,
  conversation: [], cost_history: [], history_count: 0, data_issues: [], persistent: true,
};
const pattern = (extra: Partial<PatternView>): PatternView => ({
  id: "A1", kind: "order_multiple", status: "proposed", title: "Mekoralis Trading is always ordered in multiples of 500", summary: "90 of 90 orders",
  support: 90, against: 0, confidence: "high", sample_ids: [1, 5], in_horizon: true, reason: "", notes: ["Rounded up by planners."],
  rule: {}, rule_summary: "Each order line is a multiple of 500 units.", status_in_plan: "open", ...extra,
});
const bonus = (extra: Partial<BonusState>): BonusState => ({
  ready: true, busy: null, patterns: [], news: null, inquiries: null, replies: null,
  log: { rows: 635, accepted: 464, changed: 148, rejected: 23, first: "2024-12-02", last: "2026-12-28" }, ...extra,
});

function show(page: ReactElement, state: BonusState) {
  vi.spyOn(api, "state").mockResolvedValue(app);
  vi.spyOn(api, "bonusState").mockResolvedValue(state);
  return render(<StoreProvider>{page}</StoreProvider>);
}

afterEach(() => vi.restoreAllMocks());

describe("insights (track A)", () => {
  it("shows the evidence and offers a review, never an activation", async () => {
    show(<InsightsPage />, bonus({ patterns: [pattern({})] }));
    expect(await screen.findByText(/always ordered in multiples of 500/)).toBeInTheDocument();
    expect(screen.getByLabelText(/90 rows support it, 0 speak against it/)).toBeInTheDocument();
    expect(screen.getByText("Review as a rule")).toBeInTheDocument();
    expect(screen.queryByText("Approve")).not.toBeInTheDocument();
  });

  it("hands a pattern to the planner's approval flow when asked", async () => {
    const review = vi.spyOn(api, "bonusReview").mockResolvedValue({ type: "proposal", text: "p" });
    show(<InsightsPage />, bonus({ patterns: [pattern({})] }));
    await userEvent.click(await screen.findByText("Review as a rule"));
    await waitFor(() => expect(review).toHaveBeenCalledWith("A1"));
  });

  it("says why a pattern outside the plan cannot be reviewed, and lists what was rejected", async () => {
    show(<InsightsPage />, bonus({ patterns: [
      pattern({ id: "A3", in_horizon: false, rule: null, title: "No orders to Castorella in week 33", reason: "Week 33 is outside the 13 planned weeks." }),
      pattern({ id: "A4", status: "not_proposed", kind: "cap", title: "No cap on the size of an order", reason: "Large orders are accepted as they are.", rule: null, status_in_plan: null }),
    ] }));
    expect(await screen.findByText(/outside the 13 planned weeks/)).toBeInTheDocument();
    expect(screen.queryByText("Review as a rule")).not.toBeInTheDocument();
    expect(screen.getByText(/Looked at, and not turned into rules \(1\)/)).toBeInTheDocument();
  });

  it("an active rule shows as active", async () => {
    show(<InsightsPage />, bonus({ patterns: [pattern({ status_in_plan: "active" })] }));
    expect(await screen.findByText("Active rule")).toBeInTheDocument();
    expect(screen.queryByText("Review as a rule")).not.toBeInTheDocument();
  });
});

describe("signals (track B)", () => {
  const news = [
    { file_name: "a.md", title: "Drought cuts Thai coconut harvest", source: "Wire", date: "2027-01-05", risk: "high" as const, why: "Lotavana will ration.", topic: "coconut", products: ["Coconut Milk 400 ml"], suppliers: [{ id: 1, name: "Lotavana Foods" }], ask_supplier_ids: [1] },
    { file_name: "b.md", title: "Cocoa record", source: "Daily", date: "2027-01-04", risk: "none" as const, why: "No chocolate products.", topic: "", products: [], suppliers: [], ask_supplier_ids: [] },
  ];

  it("keeps the order of the steps: nothing to draft before the news is read", async () => {
    show(<SignalsPage />, bonus({}));
    expect(await screen.findByText("Which news matters for the plan?")).toBeInTheDocument();
    expect(screen.getByText("Draft the inquiries").closest("md-filled-button")).toHaveAttribute("disabled");
    expect(screen.getByText("Read the replies").closest("md-filled-button")).toHaveAttribute("disabled");
  });

  it("shows the risk with its reason, and hides what does not matter", async () => {
    show(<SignalsPage />, bonus({ news }));
    expect(await screen.findByText("Lotavana will ration.")).toBeInTheDocument();
    expect(screen.getByText("High risk")).toBeInTheDocument();
    expect(screen.getByText(/Not a risk for this company \(1\)/)).toBeInTheDocument();
  });

  it("marks a draft as not sent, and a reply with nothing useful as such", async () => {
    show(<SignalsPage />, bonus({
      news,
      inquiries: [{ id: "I1", supplier_id: 4, supplier_name: "Siamelle Naturals", to: "Siamelle Naturals (sales team)", news_file: "a.md", topic: "coconut", subject: "Inquiry", body: "Dear Siamelle", purpose: "learn limits", sent: false }],
      replies: [{ supplier_id: 4, supplier_name: "Siamelle Naturals", file_name: "r.txt", text: "We make no coconut products.", useful: false, summary: "Nothing for the plan.", no_effect: [], candidates: [] }],
    }));
    expect(await screen.findByText("Draft · not sent")).toBeInTheDocument();
    expect(screen.getByText("Nothing useful")).toBeInTheDocument();
  });

  it("shows an assumption before the planner reviews the rule", async () => {
    show(<SignalsPage />, bonus({
      news, inquiries: [],
      replies: [{
        supplier_id: 3, supplier_name: "Mekoralis Trading", file_name: "r.txt", text: "We are closed for Tet in the first half of February.", useful: true, summary: "One closure.", no_effect: [],
        candidates: [{ id: "B3", title: "Closed for Tet", quote: "we are closed for Tet in the first half of February.", certainty: "assumed", name: "Mekoralis: Tet", summary: "No order to Mekoralis in weeks 5 and 6.", assumptions: ["The first half is 1 to 14 February."], problems: [], status_in_plan: "open" }],
      }],
    }));
    expect(await screen.findByText("Based on an assumption")).toBeInTheDocument();
    expect(screen.getByText("The first half is 1 to 14 February.")).toBeInTheDocument();
    expect(screen.getByText("Review as a rule")).toBeInTheDocument();
  });
});
