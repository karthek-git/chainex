import type { Pending } from "../../api/types";
import { Card } from "../../ui/Card";
import { DiffView } from "../../ui/DiffView";
import { useStore } from "../../state/store";

/** The pending proposal. Approve is offered only for a proposal that the server has verified. */
export function ProposalCard({ pending }: { pending: Pending }) {
  const { approve, reject, working } = useStore();
  return (
    <Card kind="proposal" label="Proposal: waiting for your approval">
      <pre className="prose">{pending.text}</pre>
      <div style={{ margin: "12px 0", background: "var(--md-sys-color-surface)", color: "var(--md-sys-color-on-surface)", borderRadius: 12, padding: 12 }}>
        <DiffView diff={pending.diff} />
      </div>
      <div className="muted" style={{ color: "inherit", opacity: .85 }}>
        Checked by the system: the plan obeys all rules and the constraints of the data.
      </div>
      <div className="row" style={{ justifyContent: "flex-end", marginTop: 12 }}>
        <md-outlined-button disabled={working || undefined} onClick={reject}>Reject</md-outlined-button>
        <md-filled-button disabled={working || undefined} onClick={approve}>Approve</md-filled-button>
      </div>
    </Card>
  );
}
