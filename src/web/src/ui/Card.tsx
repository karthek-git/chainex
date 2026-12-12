import type { ReactNode } from "react";

export type CardKind = "proposal" | "question" | "data_gap" | "decline" | "outlined" | "plain";

export function Card({ kind = "plain", label, children, className = "" }: { kind?: CardKind; label?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${kind} ${className}`}>
      {label && <div className="label">{label}</div>}
      {children}
    </section>
  );
}
