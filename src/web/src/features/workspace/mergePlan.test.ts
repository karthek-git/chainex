import { describe, expect, it } from "vitest";
import type { Diff, PlanLine } from "../../api/types";
import { diffIsCut, mergePlan } from "./mergePlan";

const line = (s: number, p: number, w: number, week: number, q: number, extra: Partial<PlanLine> = {}): PlanLine => ({
  supplier_id: s, supplier: `S${s}`, product_id: p, product: `P${p}`, warehouse_id: w, warehouse: `W${w}`, week, quantity: q, ...extra,
});
const diff = (parts: Partial<Diff>): Diff => ({
  cost_before: 0, cost_after: 0, delta: 0, parts: [], lost_before: 0, lost_after: 0,
  counts: { added: 0, removed: 0, changed: 0 }, added: [], removed: [], changed: [], by_supplier: [], ...parts,
});

describe("mergePlan", () => {
  const live = [line(1, 1, 1, 1, 100), line(1, 2, 1, 1, 50), line(2, 3, 1, 2, 70)];

  it("is the live plan, unchanged, without a proposal", () => {
    const rows = mergePlan(live, null);
    expect(rows).toHaveLength(3);
    expect(rows.every((r) => r.status === "same")).toBe(true);
  });

  it("marks removed, changed and added lines and sorts changes first", () => {
    const d = diff({
      removed: [line(1, 2, 1, 1, 0, { before: 50 })],
      changed: [line(2, 3, 1, 2, 90, { before: 70 })],
      added: [line(3, 4, 2, 3, 10)],
      counts: { added: 1, removed: 1, changed: 1 },
    });
    const rows = mergePlan(live, d);
    expect(rows.map((r) => r.status)).toEqual(["changed", "added", "removed", "same"]);
    const changed = rows[0];
    expect(changed.before).toBe(70);
    expect(changed.line.quantity).toBe(90);
    expect(rows[2].line.quantity).toBe(50); // a removed line still shows what it was
  });

  it("does not change the live lines it was given", () => {
    mergePlan(live, diff({ changed: [line(1, 1, 1, 1, 5, { before: 100 })], counts: { added: 0, removed: 0, changed: 1 } }));
    expect(live[0].quantity).toBe(100);
  });

  it("knows when the server cut the lists", () => {
    expect(diffIsCut(diff({ counts: { added: 300, removed: 0, changed: 0 }, added: [line(1, 1, 1, 1, 1)] }))).toBe(true);
    expect(diffIsCut(diff({}))).toBe(false);
  });
});
