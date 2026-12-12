import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type { CostStep, HistoryEntry } from "../../api/types";
import { signedEuros, euros, time } from "../../format";
import { useStore } from "../../state/store";
import { Card } from "../../ui/Card";
import { CostChart } from "../../ui/CostChart";

export function HistoryPage() {
  const { state } = useStore();
  const [data, setData] = useState<{ history: HistoryEntry[]; cost_history: CostStep[] } | null>(null);
  useEffect(() => { api.history().then(setData).catch(() => setData(null)); }, [state?.history_count, state?.rules.length]);
  const entries = data ? [...data.history].reverse() : [];
  return (
    <div className="page-inner stack">
      <h1>Rule history</h1>
      {data && <Card kind="outlined" label="Cost after each approved step"><CostChart steps={data.cost_history} height={160} /></Card>}
      {entries.length === 0 && <div className="empty">Nothing approved yet.</div>}
      <div className="timeline">
        {entries.map((h) => (
          <Card key={h.id} kind="outlined">
            <div className="row">
              <h2 className="grow">{h.operation === "add" ? "Added" : h.operation === "replace" ? "Replaced" : "Removed"} {h.rule_ids.join(", ")}</h2>
              <span className="muted">{time(h.at)}</span>
            </div>
            <p className="muted" style={{ margin: "4px 0" }}>You said: “{h.message}”</p>
            <div className="num">{euros(h.cost_before)} → <b>{euros(h.cost_after)}</b> ({signedEuros(h.cost_after - h.cost_before)})</div>
            <details><summary>What the system understood and changed</summary>
              <pre className="prose">{h.summary}</pre><pre className="prose" style={{ marginTop: 8 }}>{h.explanation}</pre></details>
          </Card>
        ))}
      </div>
    </div>
  );
}
