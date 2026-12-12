import type { ReactNode } from "react";

const icon = (children: ReactNode) => (
  <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
);

export const PAGES = [
  { id: "workspace", label: "Workspace", icon: icon(<><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M14 4v16M6 9h5M6 13h5" /></>) },
  { id: "rules", label: "Active rules", icon: icon(<path d="M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2" />) },
  { id: "history", label: "History", icon: icon(<><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>) },
  { id: "data", label: "Data issues", icon: icon(<path d="M12 3l10 18H2L12 3zM12 10v5M12 18h.01" />) },
  { id: "signals", label: "Signals", icon: icon(<><path d="M4 5h12v14H6a2 2 0 0 1-2-2V5zM16 9h4v8a2 2 0 0 1-2 2h-2" /><path d="M7 9h6M7 13h6" /></>) },
  { id: "insights", label: "Insights", icon: icon(<><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z" /></>) },
] as const;

export type PageId = (typeof PAGES)[number]["id"];

/** Collapsed to icons; expands over the page (it does not push it) on hover or keyboard focus. */
export function NavRail({ page, onNavigate, badges }: { page: PageId; onNavigate: (page: PageId) => void; badges: Partial<Record<PageId, number>> }) {
  return (
    <div className="rail">
      <nav className="rail-panel" aria-label="Main">
        {PAGES.map((p) => (
          <a key={p.id} href={`#${p.id}`} aria-current={page === p.id ? "page" : undefined} title={p.label}
             onClick={(e) => { e.preventDefault(); onNavigate(p.id); }}>
            <span className="ico">{p.icon}{!!badges[p.id] && <span className="badge" aria-hidden="true">{badges[p.id]}</span>}</span>
            <span className="lbl">{p.label}{!!badges[p.id] && <span className="sr-only"> ({badges[p.id]})</span>}</span>
          </a>
        ))}
      </nav>
    </div>
  );
}
