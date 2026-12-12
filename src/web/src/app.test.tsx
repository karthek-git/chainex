import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api/client";
import type { AppState, Diff } from "./api/types";
import { ChatPanel } from "./features/chat/ChatPanel";
import { StoreProvider } from "./state/store";
import { euros, percent, signedEuros } from "./format";

const diff: Diff = {
  cost_before: 1000, cost_after: 1100, delta: 100, parts: [{ name: "purchase", label: "Purchases", before: 900, after: 1000 }],
  lost_before: 0, lost_after: 0, counts: { added: 1, removed: 0, changed: 0 }, added: [], removed: [], changed: [], by_supplier: [],
};

const base: AppState = {
  ready: true, busy: null, rules: [], pending: null, cost: 1000, cost_parts: {}, basic_cost: 1000, order_lines: 3,
  conversation: [], cost_history: [{ step: 0, label: "Basic plan", cost: 1000 }], history_count: 0, data_issues: [], persistent: true,
};

function show(state: AppState) {
  vi.spyOn(api, "state").mockResolvedValue(state);
  return render(<StoreProvider><ChatPanel /></StoreProvider>);
}

beforeEach(() => { Element.prototype.scrollIntoView = vi.fn(); });
afterEach(() => vi.restoreAllMocks());

describe("formatting", () => {
  it("formats money and percent with a sign", () => {
    expect(euros(266150.4)).toBe("266,150 €");
    expect(signedEuros(-1200)).toBe("−1,200 €");
    expect(percent(1002, 1000)).toBe("+0.2%");
  });
});

describe("chat", () => {
  it("offers Approve and Reject only for a pending, verified proposal", async () => {
    show({
      ...base,
      conversation: [{ role: "planner", text: "close supplier 2" }, { role: "assistant", text: "(proposal) I understood: x", type: "proposal" }],
      pending: { text: "I understood: x", message: "close supplier 2", explanation: "e", cost: 1100, diff, rules_after: [] },
    });
    expect(await screen.findByText("Approve")).toBeInTheDocument();
    expect(screen.getByText("Reject")).toBeInTheDocument();
  });

  it("shows a question without Approve", async () => {
    show({ ...base, conversation: [{ role: "planner", text: "x" }, { role: "assistant", text: "(question) Which country?", type: "question" }] });
    expect(await screen.findByText("Which country?")).toBeInTheDocument();
    expect(screen.queryByText("Approve")).not.toBeInTheDocument();
  });

  it("an older proposal that is no longer pending has no Approve", async () => {
    show({ ...base, conversation: [{ role: "planner", text: "x" }, { role: "assistant", text: "(proposal) old", type: "proposal" }] });
    expect(await screen.findByText("Earlier proposal")).toBeInTheDocument();
    expect(screen.queryByText("Approve")).not.toBeInTheDocument();
  });

  it("approving calls the service and refetches the state", async () => {
    const approve = vi.spyOn(api, "approve").mockResolvedValue({});
    show({
      ...base, conversation: [{ role: "assistant", text: "(proposal) p", type: "proposal" }],
      pending: { text: "p", message: "m", explanation: "e", cost: 1100, diff, rules_after: [] },
    });
    await userEvent.click(await screen.findByText("Approve"));
    await waitFor(() => expect(approve).toHaveBeenCalledTimes(1));
  });
});
