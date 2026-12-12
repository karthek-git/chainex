import { useStore } from "../state/store";

/** Shown while the service interprets, plans and verifies: it takes up to a minute. */
export function Progress() {
  const { working, state } = useStore();
  const busy = state?.busy;
  if (!working && !busy) return null;
  const what = "Reading your message and calculating the plan";
  return (
    <div className="progress" role="status" aria-live="polite">
      <md-linear-progress indeterminate />
      <div className="muted">{what}{busy ? ` · ${Math.round(busy.seconds)} s` : ""}. This can take up to a minute.</div>
    </div>
  );
}
