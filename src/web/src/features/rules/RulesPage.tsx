import { useStore } from "../../state/store";
import { Card } from "../../ui/Card";

export function RulesPage() {
  const { state, send, working } = useStore();
  if (!state) return null;
  const remove = (id: string) => {
    void send(`Remove rule ${id}.`, []);
    location.hash = "workspace"; // removal goes through the same checks and needs approval, like any other change
  };
  return (
    <div className="page-inner stack">
      <h1>Active rules</h1>
      {state.rules.length === 0 && <div className="empty">No custom rules. The basic plan is in force.</div>}
      {state.rules.map((rule) => (
        <Card key={rule.id} kind="outlined">
          <div className="row">
            <div className="grow"><h2>{rule.id} · {rule.name}</h2></div>
            <md-text-button disabled={working || undefined} onClick={() => remove(rule.id)}>Remove</md-text-button>
          </div>
          <p className="prose" style={{ margin: "8px 0" }}>{rule.summary}</p>
          {rule.assumptions && rule.assumptions.length > 0 && (
            <div><span className="muted">Assumptions</span><ul style={{ margin: "4px 0", paddingLeft: 18 }}>{rule.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul></div>
          )}
          {rule.evidence?.map((e, i) => (
            <blockquote key={i} className="muted" style={{ margin: "8px 0", paddingLeft: 12, borderLeft: "3px solid var(--md-sys-color-outline-variant)" }}>
              “{e.quote}”{e.file_name ? ` (${e.file_name})` : ""}
            </blockquote>
          ))}
        </Card>
      ))}
      <div className="muted">Removing a rule is sent through the chat, so it is checked and needs your approval like any other change.</div>
    </div>
  );
}
