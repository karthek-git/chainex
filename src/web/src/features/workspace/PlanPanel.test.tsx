import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api/client";
import type { AppState, Diff, PlanSummary } from "../../api/types";
import { StoreProvider } from "../../state/store";
import { PlanPanel } from "./PlanPanel";

const line = (supplier: string, product: string, week: number, quantity: number, extra = {}) => ({
  supplier_id: supplier.charCodeAt(0), supplier, product_id: product.charCodeAt(0), product,
  warehouse_id: 1, warehouse: "Hamburg", week, quantity, price: 2, ...extra,
});
const plan: PlanSummary = { cost: 1000, cost_parts: { purchase: 900 }, lost_sales: 0, basic_cost: 1000, lines: [line("Acme", "Cola", 1, 100), line("Acme", "Tea", 2, 40)] };
const diff: Diff = {
  cost_before: 1000, cost_after: 1100, delta: 100, parts: [], lost_before: 0, lost_after: 0,
  counts: { added: 0, removed: 0, changed: 1 }, added: [], removed: [], by_supplier: [],
  changed: [line("Acme", "Cola", 1, 150, { before: 100 })],
};
const base: AppState = {
  ready: true, busy: null, rules: [], pending: null, cost: 1000, cost_parts: {}, basic_cost: 1000, order_lines: 2,
  conversation: [], cost_history: [{ step: 0, label: "Basic plan", cost: 1000 }], history_count: 0, data_issues: [], persistent: true,
};

afterEach(() => vi.restoreAllMocks());

function show(state: AppState) {
  vi.spyOn(api, "state").mockResolvedValue(state);
  vi.spyOn(api, "planSummary").mockResolvedValue(plan);
  return render(<StoreProvider><PlanPanel /></StoreProvider>);
}

describe("PlanPanel", () => {
  it("shows the live plan with no banner when nothing is pending", async () => {
    show(base);
    expect(await screen.findByText("Cola")).toBeInTheDocument();
    expect(screen.getByText("Tea")).toBeInTheDocument();
    expect(screen.queryByText(/not active until you approve/)).not.toBeInTheDocument();
  });

  it("lays a pending proposal over the plan and says it is not active", async () => {
    show({ ...base, pending: { text: "t", message: "m", explanation: "e", cost: 1100, diff, rules_after: [] } });
    expect(await screen.findByText(/not active until you approve/)).toBeInTheDocument();
    expect(screen.getByText("100 → 150")).toBeInTheDocument();
    expect(screen.queryByText("Tea")).not.toBeInTheDocument(); // "only changes" is on by default
  });
});
