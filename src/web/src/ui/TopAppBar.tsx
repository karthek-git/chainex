import { euros, percent } from "../format";
import { useStore } from "../state/store";

export function TopAppBar({ onReset }: { onReset: () => void }) {
  const { state, error } = useStore();
  return (
    <header className="appbar">
      <span className="title">Chainex</span>
      <div className="grow" />
      {state && (
        <div className="cost num" aria-label="Current plan cost">
          <b>{euros(state.cost)}</b>
          <span className="muted">{percent(state.cost, state.basic_cost)} vs basic plan · {state.rules.length} active rule{state.rules.length === 1 ? "" : "s"}</span>
        </div>
      )}
      {error && <span role="alert" style={{ color: "var(--md-sys-color-error)" }}>Service unreachable</span>}
      <md-text-button onClick={onReset}>Reset</md-text-button>
    </header>
  );
}
