import type { ReactNode } from "react";
import type { PlanStatus, Risk } from "../../api/types";
import { useStore } from "../../state/store";

const RISK_LABEL: Record<Risk, string> = { high: "High risk", medium: "Medium risk", low: "Low risk", none: "No risk" };

export function RiskChip({ risk }: { risk: Risk }) {
  return <span className={`chip risk-${risk}`}>{RISK_LABEL[risk]}</span>;
}

/** Hands a rule that the system found to the planner's normal approval flow. It never activates anything itself. */
export function ReviewButton({ id, status, blocked }: { id: string; status: PlanStatus | null | undefined; blocked?: string }) {
  const { review, working } = useStore();
  if (status === "active") return <span className="chip ok">Active rule</span>;
  if (status === "reviewing") return <a className="chip warn" href="#workspace">Waiting for your approval in the workspace</a>;
  return (
    <div className="row" style={{ justifyContent: "flex-end" }}>
      {blocked && <span className="muted grow">{blocked}</span>}
      <md-filled-tonal-button disabled={working || !!blocked || undefined} onClick={() => void review(id)}>Review as a rule</md-filled-tonal-button>
    </div>
  );
}

export function EvidenceBar({ support, against }: { support: number; against: number }) {
  const total = Math.max(1, support + against);
  return (
    <div className="evidence" aria-label={`${support} rows support it, ${against} speak against it`}>
      <div className="bar"><span className="for" style={{ width: `${(support / total) * 100}%` }} /><span className="against" style={{ width: `${(against / total) * 100}%` }} /></div>
      <div className="num"><b>{support}</b> for · <b>{against}</b> against</div>
    </div>
  );
}

export function Step({ n, title, hint, action, onRun, running, disabled, done, children }: {
  n: number; title: string; hint: string; action: string; onRun: () => void; running: boolean; disabled?: boolean; done: boolean; children?: ReactNode;
}) {
  return (
    <section className="step">
      <header className="step-head">
        <span className={`step-num ${done ? "done" : ""}`} aria-hidden="true">{done ? "✓" : n}</span>
        <div className="grow"><h2>{title}</h2><div className="muted">{hint}</div></div>
        {done ? <md-outlined-button disabled={running || disabled || undefined} onClick={onRun}>{action} again</md-outlined-button>
              : <md-filled-button disabled={running || disabled || undefined} onClick={onRun}>{action}</md-filled-button>}
      </header>
      {running && <div className="progress" role="status"><md-linear-progress indeterminate /><div className="muted">Working with the language model. This can take up to a minute.</div></div>}
      {children}
    </section>
  );
}
