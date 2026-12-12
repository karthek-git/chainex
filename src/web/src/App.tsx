import { useEffect, useState } from "react";
import { StoreProvider, useStore } from "./state/store";
import { NavRail, PAGES, type PageId } from "./ui/NavRail";
import { TopAppBar } from "./ui/TopAppBar";
import { Snackbar } from "./ui/Snackbar";
import { WorkspacePage } from "./features/workspace/WorkspacePage";
import { RulesPage } from "./features/rules/RulesPage";
import { HistoryPage } from "./features/history/HistoryPage";
import { DataPage } from "./features/data/DataPage";
import { SignalsPage } from "./features/bonus/SignalsPage";
import { InsightsPage } from "./features/bonus/InsightsPage";

const fromHash = (): PageId => {
  const id = location.hash.slice(1);
  return (PAGES.find((p) => p.id === id)?.id ?? "workspace") as PageId; // old links to #chat and #plan land here
};

function Shell() {
  const { state, notice, dismissNotice, reset } = useStore();
  const [page, setPage] = useState<PageId>(fromHash);
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    const on = () => setPage(fromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = (id: PageId) => { location.hash = id; };

  return (
    <div className="shell">
      <TopAppBar onReset={() => setConfirming(true)} />
      <NavRail page={page} onNavigate={go} badges={{ data: state?.data_issues.length, rules: state?.rules.length }} />
      <main className="page" style={page === "workspace" ? { overflow: "hidden" } : undefined}>
        {page === "workspace" && <WorkspacePage />}
        {page === "rules" && <RulesPage />}
        {page === "history" && <HistoryPage />}
        {page === "data" && <DataPage />}
        {page === "signals" && <SignalsPage />}
        {page === "insights" && <InsightsPage />}
      </main>
      {confirming && (
        <div role="dialog" aria-modal="true" aria-label="Reset everything" className="snackbar" style={{ bottom: "auto", top: 80 }}>
          <span>Delete all rules and history and go back to the basic plan?</span>
          <md-text-button onClick={() => setConfirming(false)}>Cancel</md-text-button>
          <md-text-button onClick={() => { setConfirming(false); void reset(); }}>Reset</md-text-button>
        </div>
      )}
      <Snackbar message={notice} onClose={dismissNotice} />
    </div>
  );
}

export default function App() {
  return <StoreProvider><Shell /></StoreProvider>;
}
