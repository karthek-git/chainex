import type { Diff, PlanLine } from "../../api/types";

export type RowStatus = "same" | "added" | "removed" | "changed";
export interface PlanRow { line: PlanLine; status: RowStatus; before?: number; }

const key = (l: PlanLine) => `${l.supplier_id}|${l.product_id}|${l.warehouse_id}|${l.week}`;
const order: Record<RowStatus, number> = { changed: 0, added: 1, removed: 2, same: 3 };

/**
 * The live plan with a pending proposal laid over it. Nothing here is calculated by the app:
 * the live lines and the diff both come from the server. Without a diff every row is "same".
 */
export function mergePlan(live: PlanLine[], diff: Diff | null): PlanRow[] {
  if (!diff) return live.map((line) => ({ line, status: "same" }));
  const rows = new Map<string, PlanRow>(live.map((line) => [key(line), { line, status: "same" }]));
  for (const l of diff.removed) {
    const row = rows.get(key(l));
    if (row) row.status = "removed";
    else rows.set(key(l), { line: { ...l, quantity: l.before ?? 0 }, status: "removed" });
  }
  for (const l of diff.changed) {
    const row = rows.get(key(l));
    if (row) { row.status = "changed"; row.before = l.before; row.line = { ...row.line, quantity: l.quantity }; }
    else rows.set(key(l), { line: l, status: "changed", before: l.before });
  }
  for (const l of diff.added) rows.set(key(l), { line: l, status: "added" });
  return [...rows.values()].sort((a, b) => order[a.status] - order[b.status]
    || a.line.week - b.line.week || a.line.supplier.localeCompare(b.line.supplier) || a.line.product.localeCompare(b.line.product));
}

/** The server lists at most 200 lines per kind; tell the planner when the list is cut. */
export const diffIsCut = (diff: Diff): boolean =>
  diff.counts.added > diff.added.length || diff.counts.removed > diff.removed.length || diff.counts.changed > diff.changed.length;
