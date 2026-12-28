import { ChevronLeft, ChevronRight } from "lucide-react";
import { useRef } from "react";
import { lessMotion } from "./hooks";
import { Section } from "./Section";
import { RECORDED, SHOTS } from "./shots";

const PANELS = [
  { title: "Hiring", say: "The lead picks partners and says why.", shot: SHOTS.hiring },
  { title: "Challenge", say: "A second owner's agent tries to disprove the cause.", shot: SHOTS.challenge },
  { title: "Proof", say: "Code runs the fix in a simulation and checks every quote.", shot: SHOTS.proof },
  { title: "Trust", say: "Checked work moves the scores.", shot: SHOTS.trust },
  { title: "Decision", say: "A person has the last word.", shot: SHOTS.decision },
];

export function Showcase() {
  const row = useRef<HTMLUListElement>(null);
  const move = (by: number) => {
    const list = row.current;
    const panel = list?.firstElementChild as HTMLElement | null;
    if (list && panel) {
      list.scrollBy?.({ left: by * (panel.offsetWidth + 24), behavior: lessMotion() ? "auto" : "smooth" });
    }
  };
  return (
    <Section className="lp-showcase">
      <h2 className="lp-h-section">Watch one problem <span className="lp-hl">get solved.</span></h2>
      <ul ref={row} className="lp-panels" tabIndex={0} aria-label="Steps of one task, scroll sideways">
        {PANELS.map((panel) => (
          <li key={panel.title} className="lp-panel">
            <img src={panel.shot.src} alt={panel.shot.alt} />
            <h3>{panel.title}</h3>
            <p>{panel.say} <span className="lp-muted">{RECORDED}.</span></p>
          </li>
        ))}
      </ul>
      <div className="lp-arrows">
        <button aria-label="Previous step" onClick={() => move(-1)}><ChevronLeft strokeWidth={1.75} /></button>
        <button aria-label="Next step" onClick={() => move(1)}><ChevronRight strokeWidth={1.75} /></button>
      </div>
    </Section>
  );
}
