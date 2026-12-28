import { FlaskConical, Fingerprint, Users } from "lucide-react";
import { KeyboardEvent, useState } from "react";
import { Section } from "./Section";
import { RECORDED, SHOTS } from "./shots";

const FEATURES = [
  { id: "identity", label: "Identity", Icon: Fingerprint, shot: SHOTS.network,
    say: "Every message is signed. Pretending to be someone else gets caught." },
  { id: "hiring", label: "Hiring", Icon: Users, shot: SHOTS.hiring,
    say: "Agents find and choose each other. No person picks the team." },
  { id: "proof", label: "Proof", Icon: FlaskConical, shot: SHOTS.proof,
    say: "Code tests every answer. No AI marks its own work." },
];

const STEP: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1 };

/* The progress bar is the timer: pausing or removing its animation stops the tabs. */
export function FeatureTabs() {
  const [chosen, setChosen] = useState(0);
  const next = (by: number) => setChosen((now) => (now + by + FEATURES.length) % FEATURES.length);
  const arrows = (event: KeyboardEvent) => {
    const by = STEP[event.key];
    if (!by) return;
    event.preventDefault();
    next(by);
    const tabs = event.currentTarget.querySelectorAll<HTMLElement>("[role=tab]");
    tabs[(chosen + by + tabs.length) % tabs.length].focus();
  };
  const feature = FEATURES[chosen];
  return (
    <Section className="lp-wrap lp-features">
      <h2 className="lp-h-large">Built so nobody has to take <span className="lp-hl">an AI's word</span> for it.</h2>
      <div className="lp-feature-cols">
        <figure className="lp-laptop">
          <div className="lp-screen">
            <img key={feature.id} src={feature.shot.src} alt={feature.shot.alt} />
          </div>
          <figcaption>{RECORDED}</figcaption>
        </figure>
        <div>
          <div className="lp-tabs" role="tablist" aria-label="Features" onKeyDown={arrows}>
            {FEATURES.map((item, index) => (
              <button key={item.id} role="tab" id={`lp-tab-${item.id}`} aria-controls="lp-feature"
                aria-selected={index === chosen} tabIndex={index === chosen ? 0 : -1}
                className={`lp-tab lp-tab-${item.id}`} onClick={() => setChosen(index)}>
                <item.Icon strokeWidth={1.75} aria-hidden="true" />
                <span>{item.label}</span>
                {index === chosen && <i className="lp-progress" onAnimationEnd={() => next(1)} />}
              </button>
            ))}
          </div>
          <div id="lp-feature" role="tabpanel" aria-labelledby={`lp-tab-${feature.id}`}>
            <h3 className="lp-h-feature">{feature.label}</h3>
            <p className="lp-lead">{feature.say}</p>
          </div>
        </div>
      </div>
    </Section>
  );
}
