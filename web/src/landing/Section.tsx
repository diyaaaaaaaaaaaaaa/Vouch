import type { ReactNode } from "react";
import { labelOf } from "./sections";

/* One screen: a ruled label, then the content. */
export function Section({ id, children }: { id: string; children: ReactNode }) {
  return (
    <section id={id} tabIndex={-1} className="lp-screen">
      <p className="lp-label">{labelOf(id)}</p>
      {children}
    </section>
  );
}
