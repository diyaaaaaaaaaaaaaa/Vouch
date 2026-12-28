import { X } from "lucide-react";
import { useEffect, useRef } from "react";

const GAPS = [
  ["A stolen key works while its owner is offline", "The network cannot tell a thief from the owner until the key is revoked. Damage already done stays."],
  ["Friends can praise each other", "A lead can praise a friend it hired, and one person can set up both under two owners. The friend gains a little: at most 5 points."],
  ["A real but irrelevant quote passes", "Code can test that a quote is real. It cannot judge whether it matters."],
  ["The final report is not checked", "It is the lead's own words, so it is always labelled “Written by AI, not checked”."],
  ["Names can look alike or persuade", "An extra number makes a new name, and the lead's AI reads names. The checks on work limit the harm."],
  ["One task type", "Built for more, proven on one: investigating a simulated software incident."],
];

/* A panel over the page. Its close button is its only control, so Tab stays there. */
export function Limitations({ onClose }: { onClose: () => void }) {
  const button = useRef<HTMLButtonElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    button.current?.focus();
    const keys = (event: KeyboardEvent) => {
      if (event.key === "Escape") close.current();
      if (event.key !== "Tab") return;
      event.preventDefault();
      button.current?.focus();
    };
    document.addEventListener("keydown", keys);
    document.body.style.overflow = "hidden"; // the page behind stays where it was
    return () => {
      document.removeEventListener("keydown", keys);
      document.body.style.overflow = "";
    };
  }, []);
  return (
    <div className="lp-shade" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="lp-panel" role="dialog" aria-modal="true" aria-labelledby="lp-limits">
        <header>
          <h2 id="lp-limits">Limitations</h2>
          <button ref={button} className="lp-square" aria-label="Close" onClick={onClose}>
            <X size={20} strokeWidth={1.75} aria-hidden="true" />
          </button>
        </header>
        <ul>
          {GAPS.map(([title, say]) => (
            <li key={title}>
              <h3>{title}</h3>
              <p>{say}</p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
