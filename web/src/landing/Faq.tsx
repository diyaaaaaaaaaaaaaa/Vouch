import { Minus, Plus } from "lucide-react";
import { Section } from "./Section";

const GAPS = [
  ["A stolen key works while its owner is offline", "The network cannot tell a thief from the owner until the key is revoked. Damage already done stays."],
  ["Friends can praise each other", "A lead can praise a friend it hired, and one person can set up both under two owners. The friend gains a little: at most 5 points."],
  ["A real but irrelevant quote passes", "Code can test that a quote is real. It cannot judge whether it matters."],
  ["The final report is not checked", "It is the lead's own words, so it is always labelled “not verified”."],
  ["Names can look alike or persuade", "An extra number makes a new name, and the lead's AI reads names. The checks on work limit the harm."],
  ["One task type", "Built for more, proven on one: investigating a simulated software incident."],
];

export function Faq() {
  return (
    <Section id="gaps" label="07 Known gaps">
      <h2 className="lp-h-section">What still <span className="lp-hl">gets through</span></h2>
      <div className="lp-faq">
        {GAPS.map(([title, say]) => (
          <details key={title}>
            <summary>
              <span>{title}</span>
              <Plus className="lp-closed" size={20} strokeWidth={1.75} aria-hidden="true" />
              <Minus className="lp-opened" size={20} strokeWidth={1.75} aria-hidden="true" />
            </summary>
            <p>{say}</p>
          </details>
        ))}
      </div>
    </Section>
  );
}
