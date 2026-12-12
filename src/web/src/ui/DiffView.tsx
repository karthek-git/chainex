import type { Diff, PlanLine } from "../api/types";
import { euros, signedEuros } from "../format";

const Lines = ({ title, lines }: { title: string; lines: PlanLine[] }) =>
  lines.length === 0 ? null : (
    <details>
      <summary>{title} ({lines.length})</summary>
      <table>
        <thead><tr><th>Week</th><th>Supplier</th><th>Product</th><th>Warehouse</th><th className="r">Before</th><th className="r">After</th></tr></thead>
        <tbody>
          {lines.slice(0, 60).map((l, i) => (
            <tr key={i}><td>{l.week}</td><td>{l.supplier}</td><td>{l.product}</td><td>{l.warehouse}</td>
              <td className="r num">{l.before ?? "–"}</td><td className="r num">{l.quantity || "–"}</td></tr>
          ))}
        </tbody>
      </table>
    </details>
  );

/** What a rule would change: cost by part, and the order lines added, removed and changed. */
export function DiffView({ diff }: { diff: Diff }) {
  const sign = diff.delta > 0 ? "pos" : diff.delta < 0 ? "neg" : "";
  return (
    <div className="stack">
      <div className="row" style={{ gap: 24, flexWrap: "wrap" }}>
        <div className="stat"><span className="muted">Cost</span><b className="num">{euros(diff.cost_after)}</b></div>
        <div className="stat"><span className="muted">Change</span><b className={`num ${sign}`}>{signedEuros(diff.delta)}</b></div>
        <div className="stat"><span className="muted">Order lines</span>
          <b className="num">+{diff.counts.added} −{diff.counts.removed} ~{diff.counts.changed}</b></div>
        <div className="stat"><span className="muted">Lost sales (units)</span>
          <b className="num">{diff.lost_before} → {diff.lost_after}</b></div>
      </div>
      <table>
        <thead><tr><th>Cost part</th><th className="r">Before</th><th className="r">After</th><th className="r">Change</th></tr></thead>
        <tbody>
          {diff.parts.map((p) => (
            <tr key={p.name}><td>{p.label}</td><td className="r num">{euros(p.before)}</td><td className="r num">{euros(p.after)}</td>
              <td className="r num">{signedEuros(p.after - p.before)}</td></tr>
          ))}
        </tbody>
      </table>
      <Lines title="Order lines added" lines={diff.added} />
      <Lines title="Order lines removed" lines={diff.removed} />
      <Lines title="Order lines changed" lines={diff.changed} />
    </div>
  );
}
