import { useEffect, useMemo, useState } from "react";
import { api } from "../../api/client";
import type { PlanSummary } from "../../api/types";
import { euros, percent, signedEuros } from "../../format";
import { useStore } from "../../state/store";
import { Checkbox } from "../../md/Checkbox";
import { Select } from "../../md/Select";
import { TextField } from "../../md/TextField";
import { CostChart } from "../../ui/CostChart";
import { diffIsCut, mergePlan, type RowStatus } from "./mergePlan";

const LABELS: Record<string, string> = { purchase: "Purchases", order: "Order fees", storage: "Storage", shortage: "Lost sales", remaining_stock_value: "Value of remaining stock", penalties: "Penalties" };
const MARK: Record<RowStatus, string> = { same: "", added: "New", removed: "Removed", changed: "Changed" };

/** The live plan. While a proposal is pending, its changes are laid over the table; they are not active until approved. */
export function PlanPanel() {
  const { state } = useStore();
  const [plan, setPlan] = useState<PlanSummary | null>(null);
  const [supplier, setSupplier] = useState("");
  const [product, setProduct] = useState("");
  const [onlyChanges, setOnlyChanges] = useState(true);

  useEffect(() => { api.planSummary().then(setPlan).catch(() => setPlan(null)); }, [state?.cost, state?.rules.length]);

  const pending = state?.pending ?? null;
  const diff = pending?.diff ?? null;
  const rows = useMemo(() => mergePlan(plan?.lines ?? [], diff), [plan, diff]);
  const suppliers = useMemo(() => [...new Set(rows.map((r) => r.line.supplier))].sort(), [rows]);
  const shown = useMemo(() => rows.filter((r) =>
    (!supplier || r.line.supplier === supplier)
    && (!product || r.line.product.toLowerCase().includes(product.toLowerCase()))
    && (!diff || !onlyChanges || r.status !== "same")), [rows, supplier, product, diff, onlyChanges]);

  if (!state || !plan) return <div className="empty">Loading the plan…</div>;
  const cost = diff ? diff.cost_after : plan.cost;
  return (
    <div className="plan-panel">
      <div className="stat-cards">
        <section className={`stat-card main ${diff ? "pending" : ""}`}>
          <span className="label">{diff ? "Cost if approved" : "Plan cost"}</span>
          <b className="num value">{euros(cost)}</b>
          <span className={`num delta ${diff ? (diff.delta > 0 ? "pos" : diff.delta < 0 ? "neg" : "") : ""}`}>
            {diff ? `${signedEuros(diff.delta)} against the active plan` : `${percent(plan.cost, plan.basic_cost)} against the basic plan`}
          </span>
        </section>
        <section className="stat-card">
          <span className="label">Cost by part</span>
          <dl className="parts">
            {Object.entries(plan.cost_parts).filter(([, v]) => v !== 0).map(([k, v]) => (
              <div key={k}><dt className="muted">{LABELS[k] ?? k}</dt><dd className="num">{euros(v)}</dd></div>
            ))}
          </dl>
        </section>
        <section className="stat-card">
          <span className="label">Lost sales</span>
          <b className="num value">{diff ? `${diff.lost_before} → ${diff.lost_after}` : plan.lost_sales}</b>
          <span className="muted">units over 13 weeks</span>
        </section>
        <section className="stat-card">
          <span className="label">Order lines</span>
          <b className="num value">{rows.filter((r) => r.status !== "removed").length}</b>
          <span className="muted">{diff ? `${diff.counts.added} new · ${diff.counts.removed} removed · ${diff.counts.changed} changed` : "in the active plan"}</span>
        </section>
      </div>

      <details className="rules-strip">
        <summary>{state.rules.length === 0 ? "No custom rules: the basic plan is in force" : `${state.rules.length} active rule${state.rules.length === 1 ? "" : "s"}`}</summary>
        {state.rules.length > 0 && (
          <ul>{state.rules.map((r) => <li key={r.id}><b>{r.id}</b> {r.summary}</li>)}</ul>
        )}
        <CostChart steps={state.cost_history} height={90} />
      </details>

      {diff && (
        <div className="preview-banner" role="status">
          <b>Preview: not active until you approve.</b>{" "}
          {diff.counts.added} added, {diff.counts.removed} removed, {diff.counts.changed} changed.
          {diffIsCut(diff) && " The list is cut; the totals above are complete."}
          <span style={{ marginLeft: "auto" }}><Checkbox checked={onlyChanges} onChange={setOnlyChanges} label="Only changes" /></span>
        </div>
      )}

      <div className="row" style={{ flexWrap: "wrap" }}>
        <Select label="Supplier" value={supplier} onChange={setSupplier} options={[["", "All suppliers"], ...suppliers.map((x): [string, string] => [x, x])]} />
        <TextField label="Product contains" value={product} onChange={setProduct} multiline={false} />
        <span className="muted">{shown.length} of {rows.length} lines</span>
      </div>

      <div className="plan-table">
        <table>
          <thead><tr><th>Week</th><th>Supplier</th><th>Product</th><th>Warehouse</th><th className="r">Quantity</th><th className="r">Price</th>{diff && <th>Change</th>}</tr></thead>
          <tbody>
            {shown.map((r, i) => (
              <tr key={i} className={`row-${r.status}`}>
                <td>{r.line.week}</td><td>{r.line.supplier}</td><td>{r.line.product}</td><td>{r.line.warehouse}</td>
                <td className="r num">{r.status === "changed" ? `${r.before} → ${r.line.quantity}` : r.line.quantity}</td>
                <td className="r num">{r.line.price != null ? r.line.price.toFixed(2) : "–"}</td>
                {diff && <td>{MARK[r.status]}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
