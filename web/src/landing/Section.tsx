import type { ReactNode } from "react";

/* One band of the grid: a small numbered label in columns 1-3, content in 4-12. */
export function Section({ id, label, children }: { id?: string; label: string; children: ReactNode }) {
  return (
    <section id={id} tabIndex={id ? -1 : undefined} className="lp-wrap lp-grid lp-section">
      <p className="lp-label">{label}</p>
      <div className="lp-content">{children}</div>
    </section>
  );
}
