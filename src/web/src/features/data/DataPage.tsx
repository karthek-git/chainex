import { useStore } from "../../state/store";
import { Card, type CardKind } from "../../ui/Card";

const KIND: Record<string, { label: string; card: CardKind }> = {
  data_gap: { label: "Missing data", card: "data_gap" },
  assumption: { label: "Inconsistent, assumed", card: "question" },
  ambiguous: { label: "Ambiguous", card: "question" },
  invalid: { label: "Invalid", card: "data_gap" },
};

export function DataPage() {
  const { state } = useStore();
  if (!state) return null;
  return (
    <div className="page-inner stack">
      <h1>Data issues</h1>
      <p className="muted" style={{ margin: 0 }}>
        What the system found wrong or unclear in the data. A rule that depends on one of these is not guessed: you are asked.
        You can fix an item in the chat, for example “Mekoralis Trading is in Vietnam.”
      </p>
      {state.data_issues.length === 0 && <div className="empty">No issues found.</div>}
      {state.data_issues.map((issue, i) => {
        const k = KIND[issue.kind] ?? { label: issue.kind, card: "outlined" as CardKind };
        return <Card key={i} kind={k.card} label={k.label}><span className="prose">{issue.message}</span></Card>;
      })}
    </div>
  );
}
