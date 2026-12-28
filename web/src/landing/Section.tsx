import type { ReactNode } from "react";
import { useSeen } from "./hooks";

/* A page section that fades up the first time it is seen. */
export function Section({ id, className = "", label, children }: {
  id?: string; className?: string; label?: string; children: ReactNode;
}) {
  const { ref, seen } = useSeen();
  return (
    <section ref={ref} id={id} tabIndex={id ? -1 : undefined} aria-label={label}
      className={`lp-section ${className} ${seen ? "lp-seen" : ""}`}>
      {children}
    </section>
  );
}
