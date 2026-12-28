import { useEffect, useRef, useState } from "react";

/* True while the tab is hidden, so all movement can pause. */
export function useHidden(): boolean {
  const [hidden, setHidden] = useState(document.hidden);
  useEffect(() => {
    const follow = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", follow);
    return () => document.removeEventListener("visibilitychange", follow);
  }, []);
  return hidden;
}

/* Marks a section once it has been seen. Without an observer it is simply shown. */
export function useSeen() {
  const ref = useRef<HTMLElement>(null);
  const [seen, setSeen] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (seen || !ref.current) return;
    const watcher = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) setSeen(true);
    }, { rootMargin: "0px 0px -8% 0px" });
    watcher.observe(ref.current);
    return () => watcher.disconnect();
  }, [seen]);
  return { ref, seen };
}

export const lessMotion = () =>
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/* In-page links cannot change the address: "#/..." is how pages are chosen. */
export function goTo(id: string) {
  const target = document.getElementById(id);
  target?.scrollIntoView?.({ behavior: lessMotion() ? "auto" : "smooth" });
  target?.focus({ preventScroll: true });
}
