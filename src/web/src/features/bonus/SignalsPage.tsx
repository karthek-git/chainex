import { useState } from "react";
import { Card } from "../../ui/Card";
import { copyText, draftText, mailtoLink } from "./email";
import { ReviewButton, RiskChip, Step } from "./Parts";
import { useBonus } from "./useBonus";

/** Two ways to use a draft: open it in the planner's email client, or copy it. Chainex itself never sends anything. */
function DraftActions({ subject, body }: { subject: string; body: string }) {
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  const copy = async () => {
    setCopied((await copyText(draftText(subject, body))) ? "yes" : "no");
    setTimeout(() => setCopied(null), 2500);
  };
  return (
    <div className="row" style={{ marginTop: 12, justifyContent: "flex-end" }} role="group" aria-label="Use this draft">
      {copied === "yes" && <span className="muted" role="status">Copied</span>}
      {copied === "no" && <span className="muted" role="status">Could not copy. Select the text and copy it.</span>}
      <md-outlined-button onClick={copy}>
        {/* Material Symbols "content_copy" (filled, 24 px grid) */}
        <svg slot="icon" viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">
          <path d="M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12V1zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11v14z" />
        </svg>
        Copy
      </md-outlined-button>
      <md-filled-tonal-button onClick={() => { window.location.href = mailtoLink(subject, body); }}>Open in email</md-filled-tonal-button>
    </div>
  );
}

/** Bonus track B: from a news item to a supplier inquiry to a reply to rules. Nothing is sent and nothing goes live unapproved. */
export function SignalsPage() {
  const { data, running, runNews, runInquiries, runReplies } = useBonus();
  if (!data) return <div className="page-inner"><div className="empty">Loading …</div></div>;
  const news = data.news, relevant = news?.filter((n) => n.risk !== "none") ?? [], ignored = news?.filter((n) => n.risk === "none") ?? [];
  const actionable = relevant.some((n) => n.risk === "high" || n.risk === "medium");
  return (
    <div className="page-inner stack">
      <h1>Signals from outside</h1>
      <p className="muted" style={{ margin: 0 }}>
        News can change the plan before a supplier tells you. Chainex reads it, warns you where it matters, drafts the inquiries and reads the replies.
        <b> Nothing is sent to anyone.</b> The suppliers' answers here are the prepared replies of the challenge. Every rule it finds waits for your approval.
      </p>
      {!data.ready && <Card kind="data_gap" label="No language model">OPENAI_API_KEY is not set, so the news cannot be read.</Card>}

      <Step n={1} title="Which news matters for the plan?" hint="Six news items from the first week of January 2027" action="Read the news"
            onRun={runNews} running={running === "news"} disabled={!data.ready} done={!!news}>
        {news && relevant.map((n) => (
          <Card key={n.file_name} kind="outlined">
            <div className="row">
              <h3 className="grow">{n.title}</h3><RiskChip risk={n.risk} />
            </div>
            <div className="muted">{n.source}</div>
            <p style={{ margin: "8px 0" }}>{n.why}</p>
            <div className="row" style={{ flexWrap: "wrap" }}>
              {n.products.map((p) => <span key={p} className="chip">{p}</span>)}
              {n.suppliers.map((s) => <span key={s.id} className="chip">{s.name}</span>)}
            </div>
          </Card>
        ))}
        {news && ignored.length > 0 && (
          <details className="rules-strip"><summary>Not a risk for this company ({ignored.length})</summary>
            <ul>{ignored.map((n) => <li key={n.file_name}><b>{n.title}</b>: {n.why}</li>)}</ul>
          </details>
        )}
      </Step>

      <Step n={2} title="Draft inquiries to the suppliers who could help" hint="You read the drafts. They are not sent." action="Draft the inquiries"
            onRun={runInquiries} running={running === "inquiries"} disabled={!data.ready || !news || !actionable} done={!!data.inquiries?.length}>
        {data.inquiries?.map((d) => (
          <Card key={d.id} kind="outlined">
            <div className="row"><h3 className="grow">To: {d.to}</h3><span className="chip warn">Draft · not sent</span></div>
            <div><b>Subject:</b> {d.subject}</div>
            <pre className="prose email">{d.body}</pre>
            <div className="muted">What you learn from the answer: {d.purpose}</div>
            <DraftActions subject={d.subject} body={d.body} />
          </Card>
        ))}
      </Step>

      <Step n={3} title="Read the suppliers' replies and find the constraints" hint="Instead of waiting, Chainex reads the prepared reply of each supplier" action="Read the replies"
            onRun={runReplies} running={running === "replies"} disabled={!data.ready || !data.inquiries?.length} done={!!data.replies}>
        {data.replies?.map((r) => (
          <Card key={r.supplier_id} kind="outlined">
            <div className="row">
              <h3 className="grow">{r.supplier_name}</h3>
              {r.useful ? <span className="chip ok">{r.candidates.length} constraint{r.candidates.length === 1 ? "" : "s"} found</span> : <span className="chip">Nothing useful</span>}
            </div>
            <p style={{ margin: "8px 0" }}>{r.summary}</p>
            {r.no_effect.length > 0 && <div className="muted">No effect on the plan: {r.no_effect.join(" ")}</div>}
            <div className="stack" style={{ marginTop: 8 }}>
              {r.candidates.map((c) => (
                <div key={c.id} className="candidate">
                  <div className="row"><b className="grow">{c.title}</b><span className="muted">{c.id}</span>{c.certainty === "assumed" && <span className="chip warn">Based on an assumption</span>}</div>
                  <blockquote className="quote">“{c.quote}”</blockquote>
                  <div>{c.summary}</div>
                  {c.assumptions.length > 0 && <ul className="assume">{c.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>}
                  {c.problems.length > 0 && <div className="pos">This rule has a problem: {c.problems.join(" ")}</div>}
                  <ReviewButton id={c.id} status={c.status_in_plan} blocked={c.problems.length ? "Fix the problem first" : undefined} />
                </div>
              ))}
            </div>
            <details><summary>Show the reply</summary><pre className="prose email">{r.text}</pre></details>
          </Card>
        ))}
      </Step>
    </div>
  );
}
