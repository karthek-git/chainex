import { Card } from "../../ui/Card";
import { EvidenceBar, ReviewButton } from "./Parts";
import { useBonus } from "./useBonus";

const month = (iso: string) => new Date(iso).toLocaleDateString("en", { month: "long", year: "numeric" });
const CONFIDENCE = { high: "High confidence", medium: "Medium confidence", low: "Low confidence", "": "" } as const;

/** Bonus track A: rules that the planners never wrote down but followed, found in the log of their changes. */
export function InsightsPage() {
  const { data } = useBonus();
  if (!data) return <div className="page-inner"><div className="empty">Loading …</div></div>;
  const proposed = data.patterns.filter((p) => p.status === "proposed");
  const rest = data.patterns.filter((p) => p.status !== "proposed");
  return (
    <div className="page-inner stack">
      <h1>Rules nobody wrote down</h1>
      <p className="muted" style={{ margin: 0 }}>
        Planners often do not state a rule. They change or reject the software's suggestions, week after week. Chainex reads the log of the suggestions
        {data.log && <> ({data.log.rows} rows from {month(data.log.first)} to {month(data.log.last)}: {data.log.accepted} accepted, {data.log.changed} changed, {data.log.rejected} rejected)</>}
        {" "}and looks for what the planners always do. It shows how many rows support each pattern and how many speak against it.
        One-time decisions are not turned into rules. <b>A rule is only proposed. It never becomes active without your approval.</b>
      </p>

      <h2>Proposed rules ({proposed.length})</h2>
      {proposed.map((p) => (
        <Card key={p.id} kind="outlined">
          <div className="row"><h3 className="grow">{p.title}</h3><span className={`chip conf-${p.confidence}`}>{CONFIDENCE[p.confidence]}</span><span className="muted">{p.id}</span></div>
          <p style={{ margin: "8px 0" }}>{p.summary}</p>
          <EvidenceBar support={p.support} against={p.against} />
          <ul className="assume">{p.notes.map((n) => <li key={n}>{n}</li>)}</ul>
          {p.rule_summary && <div className="candidate"><div className="muted">The rule</div>{p.rule_summary}</div>}
          <div className="muted" style={{ margin: "8px 0" }}>Example rows (SuggestionId): {p.sample_ids.join(", ")}</div>
          {p.in_horizon
            ? <ReviewButton id={p.id} status={p.status_in_plan} />
            : <div className="muted"><b>Cannot change this plan.</b> {p.reason}</div>}
        </Card>
      ))}

      <h2>Looked at, and not turned into rules ({rest.length})</h2>
      <p className="muted" style={{ margin: 0 }}>A good system does not turn every change into a rule. These are the reasons.</p>
      {rest.map((p) => (
        <details key={p.id} className="rules-strip">
          <summary>{p.title} <span className="muted">· {p.summary}</span></summary>
          <p style={{ margin: "8px 0" }}>{p.reason}</p>
          {p.sample_ids.length > 0 && <div className="muted">Example rows: {p.sample_ids.join(", ")}</div>}
        </details>
      ))}
    </div>
  );
}
