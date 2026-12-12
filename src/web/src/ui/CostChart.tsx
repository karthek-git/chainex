import type { CostStep } from "../api/types";
import { euros } from "../format";

/** Cost after each approved step, as a small line chart in SVG. */
export function CostChart({ steps, height = 120 }: { steps: CostStep[]; height?: number }) {
  if (steps.length < 2) return <div className="muted">The chart appears after the first approved rule.</div>;
  const width = 300, pad = 8;
  const costs = steps.map((s) => s.cost);
  const low = Math.min(...costs), high = Math.max(...costs), span = high - low || 1;
  const x = (i: number) => pad + (i * (width - 2 * pad)) / (steps.length - 1);
  const y = (c: number) => height - pad - ((c - low) / span) * (height - 2 * pad);
  const points = steps.map((s, i) => `${x(i)},${y(s.cost)}`).join(" ");
  const summary = steps.map((s) => `${s.label}: ${euros(s.cost)}`).join("; ");
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img" aria-label={`Cost by step. ${summary}`}>
      <polyline points={points} fill="none" stroke="var(--md-sys-color-primary)" strokeWidth="2" />
      {steps.map((s, i) => (
        <circle key={s.step} cx={x(i)} cy={y(s.cost)} r="3.5" fill="var(--md-sys-color-primary)"><title>{`${s.label}: ${euros(s.cost)}`}</title></circle>
      ))}
    </svg>
  );
}
