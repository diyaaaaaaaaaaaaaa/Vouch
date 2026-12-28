import { useEffect, useState } from "react";

export const lessMotion = () =>
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/* True while the element is on screen. Without an observer it counts as on screen. */
export function useOnScreen(ref: React.RefObject<Element | null>): boolean {
  const [seen, setSeen] = useState(true);
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined" || !ref.current) return;
    const watcher = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting));
    watcher.observe(ref.current);
    return () => watcher.disconnect();
  }, [ref]);
  return seen;
}

/* In-page links cannot change the address: "#/..." is how pages are chosen. */
export function goTo(id: string) {
  const target = document.getElementById(id);
  target?.scrollIntoView?.();
  target?.focus({ preventScroll: true });
}

/* Follows a media query. Where the browser cannot answer, it counts as matching. */
export function useMedia(query: string): boolean {
  const ask = () => window.matchMedia?.(query).matches ?? true;
  const [matches, setMatches] = useState(ask);
  useEffect(() => {
    const list = window.matchMedia?.(query);
    const follow = () => setMatches(ask());
    list?.addEventListener("change", follow);
    return () => list?.removeEventListener("change", follow);
  }, [query]);
  return matches;
}
