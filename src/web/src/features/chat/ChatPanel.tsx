import { useEffect, useRef, type ReactElement } from "react";
import { Composer } from "../Composer";
import { Card, type CardKind } from "../../ui/Card";
import { Progress } from "../../ui/Progress";
import { useStore } from "../../state/store";
import { ProposalCard } from "./ProposalCard";

const SUGGESTIONS = ["Keep 30 days of safety stock for all drinks.", "Do not order from Brenkhof in weeks 2 and 3.", "Never order more than 500 units of one product per week."];
const LABEL: Record<string, string> = { question: "Question", data_gap: "Data gap", decline: "Cannot be applied", proposal: "Proposal" };

/** Assistant entries are stored as "(type) text"; the type decides the card. */
function parse(entry: { text: string; type?: string }): { type: string; text: string } {
  const m = /^\((\w+)\)\s*([\s\S]*)$/.exec(entry.text);
  return m ? { type: m[1], text: m[2] } : { type: entry.type ?? "plain", text: entry.text };
}

export function ChatPanel() {
  const { state, send, working, sending } = useStore();
  const end = useRef<HTMLDivElement>(null);
  const entries = state?.conversation ?? [];
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [entries.length, state?.pending, working]);

  const locked = working || !!state?.busy;
  // The newest proposal is the pending one; older proposal texts are shown as plain history.
  const lastProposal = entries.map((e, i) => ({ e, i })).filter(({ e }) => parse(e).type === "proposal").at(-1)?.i;

  return (
    <div className="chat">
        <div className="thread" aria-live="polite">
          {entries.length === 0 && !sending && (
            <div className="hero">
              <h2>What should the plan obey?</h2>
              <p className="muted">Write a rule the way you would tell a colleague, or attach an email, note, CSV or PDF. You see the cost and the changes before anything goes live.</p>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => <md-suggestion-chip key={s} label={s} disabled={locked || undefined} onClick={() => void send(s, [])} />)}
              </div>
            </div>
          )}
          {entries.map((entry, i) => {
            if (entry.role === "planner") return <div key={i} className="bubble">{entry.text}</div>;
            const { type, text } = parse(entry);
            const bot = (node: ReactElement) => <div key={i} className="assistant"><span className="avatar" aria-hidden="true">C</span>{node}</div>;
            if (type === "proposal" && i === lastProposal && state?.pending) return bot(<ProposalCard pending={state.pending} />);
            if (type === "approved" || type === "rejected") return <div key={i} className="note muted">{text}</div>;
            const kind: CardKind = type === "proposal" ? "outlined" : (type as CardKind);
            return bot(
              <Card kind={["question", "data_gap", "decline"].includes(type) || type === "proposal" ? kind : "plain"}
                    label={type === "proposal" ? "Earlier proposal" : LABEL[type]}>
                <pre className="prose">{text}</pre>
              </Card>,
            );
          })}
          {sending && <div className="bubble">{sending}</div>}
          <Progress />
          <div ref={end} />
        </div>
        <Composer label="Type a rule or answer a question" actionLabel="Send" disabled={locked}
                  onSend={send} />
    </div>
  );
}
