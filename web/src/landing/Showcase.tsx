import { useEffect, useRef, useState } from "react";
import { lessMotion, useMedia } from "./hooks";
import { PickText } from "./Picks";
import { Section } from "./Section";
import { labelOf } from "./sections";
import { RECORDED, SHOTS } from "./shots";

const PANELS = [
  { id: "hiring", title: "Hiring", say: "The lead picks partners and says why.", shot: SHOTS.hiring },
  { id: "challenge", title: "Challenge", say: "A second owner's agent tries to disprove the cause.", shot: SHOTS.challenge },
  { id: "proof", title: "Proof", say: "Code runs the fix in a simulation and checks every quote.", shot: SHOTS.proof },
  { id: "trust", title: "Trust", say: "Checked work moves the scores.", shot: SHOTS.trust },
  { id: "decision", title: "Decision", say: "A person has the last word.", shot: SHOTS.decision },
];

const Heading = () => <h2>Watch one problem <em>get solved.</em></h2>;

/* How far the track has been scrolled past the top, and how far it can be. */
function travel(track: HTMLElement) {
  const box = track.getBoundingClientRect();
  const pane = (track.firstElementChild as HTMLElement).offsetHeight;
  return { done: -box.top, range: box.height - pane };
}

/* The pane stays put while the page scrolls past it. The scroll itself is never touched. */
function Scrolled() {
  const track = useRef<HTMLElement>(null);
  const [current, setCurrent] = useState(0);
  useEffect(() => {
    const follow = () => {
      const { done, range } = travel(track.current!);
      if (range <= 0) return;
      const step = Math.floor((done / range) * PANELS.length);
      setCurrent(Math.max(0, Math.min(PANELS.length - 1, step)));
    };
    follow();
    addEventListener("scroll", follow, { passive: true });
    addEventListener("resize", follow);
    return () => {
      removeEventListener("scroll", follow);
      removeEventListener("resize", follow);
    };
  }, []);
  const goToStep = (index: number) => {
    const { done, range } = travel(track.current!);
    window.scrollTo({ top: scrollY - done + (range * (index + 0.5)) / PANELS.length });
    setCurrent(index);
  };
  return (
    <section ref={track} id="task" tabIndex={-1} className="lp-track">
      <div className="lp-screen lp-pane">
        <p className="lp-label">{labelOf("task")}</p>
        <Heading />
        <div className="lp-two">
          <div>
            <ol className="lp-picks" aria-label="Steps of one task">
              {PANELS.map((panel, index) => (
                <li key={panel.id}>
                  <button aria-current={index === current ? "step" : undefined} onClick={() => goToStep(index)}
                    aria-labelledby={`lp-step-${panel.id}-name`} aria-describedby={`lp-step-${panel.id}-say`}>
                    <PickText id={`lp-step-${panel.id}`} pick={panel} />
                  </button>
                </li>
              ))}
            </ol>
            <p className="lp-recorded">{RECORDED}</p>
          </div>
          <div className="lp-pic">
            {PANELS.map((panel, index) => (
              <img key={panel.id} src={panel.shot.src} alt={panel.shot.alt} data-shown={index === current} />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

/* On phones, short screens and with reduced motion: the five steps one under another. */
function Listed() {
  return (
    <Section id="task">
      <Heading />
      <ol className="lp-listed" aria-label="Steps of one task">
        {PANELS.map((panel) => (
          <li key={panel.id}>
            <h3>{panel.title}</h3>
            <p>{panel.say}</p>
            <img src={panel.shot.src} alt={panel.shot.alt} />
          </li>
        ))}
      </ol>
      <p className="lp-recorded">{RECORDED}</p>
    </Section>
  );
}

export function Showcase() {
  const roomy = useMedia("(min-width: 901px) and (min-height: 600px)");
  return roomy && !lessMotion() ? <Scrolled /> : <Listed />;
}
