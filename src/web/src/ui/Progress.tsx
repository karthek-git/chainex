import { useStore } from "../state/store";

/** Shown while the service interprets, plans and verifies. The service reports only that it is busy and for how long, so no step is named as "current". */
export function Progress() {
  const { working, state } = useStore();
  const busy = state?.busy;
  if (!working && !busy) return null;
  const seconds = busy ? Math.round(busy.seconds) : null;
  return (
    <div className="working" role="status" aria-live="polite">
      <div className="working-head">
        <md-circular-progress indeterminate aria-hidden="true" />
        <div className="working-text">
          <b>Processing your message</b>
          <span>Reading your message, checking it against the data and the active rules, then calculating and verifying the plan.</span>
        </div>
        {seconds !== null && <span className="chip working-time">{seconds} s</span>}
      </div>
      <md-linear-progress indeterminate />
      <div className="working-hint">This usually takes 30 to 75 seconds. Nothing changes until you approve.</div>
    </div>
  );
}
