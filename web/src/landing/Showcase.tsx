import { useEffect, useRef, useState } from "react";
import { lessMotion, useMedia } from "./hooks";
import { Section } from "./Section";
import { RECORDED, SHOTS } from "./shots";

const PANELS = [
  { title: "Hiring", say: "The lead picks partners and says why.", shot: SHOTS.hiring },
  { title: "Challenge", say: "A second owner's agent tries to disprove the cause.", shot: SHOTS.challenge },
  { title: "Proof", say: "Code runs the fix in a simulation and checks every quote.", shot: SHOTS.proof },
  { title: "Trust", say: "Checked work moves the scores.", shot: SHOTS.trust },
  { title: "Decision", say: "A person has the last word.", shot: SHOTS.decision },
];
const NAV_HEIGHT = 64;

type Panel = (typeof PANELS)[number];

function Words({ panel }: { panel: Panel }) {
  return <p>{panel.say} <span className="lp-muted">{RECORDED}.</span></p>;
}

/* How far the track has been scrolled past the navbar, and how far it can be. */
function travel(track: HTMLElement) {
  const box = track.getBoundingClientRect();
  const pane = (track.firstElementChild as HTMLElement).offsetHeight;
  return { done: NAV_HEIGHT - box.top, range: box.height - pane };
}

/* The pane stays put while the page scrolls past it. The scroll itself is never touched. */
function Scrolled() {
  const track = useRef<HTMLDivElement>(null);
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
    <div ref={track} className="lp-track">
      <div className="lp-pane">
        <Heading />
        <ol className="lp-stepnames" aria-label="Steps of one task">
          {PANELS.map((panel, index) => (
            <li key={panel.title}>
              <button aria-current={index === current ? "step" : undefined} onClick={() => goToStep(index)}>
                {panel.title}
              </button>
            </li>
          ))}
        </ol>
        <div className="lp-slides">
          {PANELS.map((panel, index) => (
            <figure key={panel.title} data-shown={index === current}>
              <img src={panel.shot.src} alt={panel.shot.alt} />
              <figcaption><Words panel={panel} /></figcaption>
            </figure>
          ))}
        </div>
      </div>
    </div>
  );
}

const Heading = () => (
  <h2 className="lp-h-section">Watch one problem <span className="lp-hl">get solved.</span></h2>
);

/* On phones, short screens and with reduced motion: the five steps one under another. */
function Listed() {
  return (
    <>
      <Heading />
      <ol className="lp-listed" aria-label="Steps of one task">
        {PANELS.map((panel) => (
          <li key={panel.title}>
            <h3>{panel.title}</h3>
            <img src={panel.shot.src} alt={panel.shot.alt} />
            <Words panel={panel} />
          </li>
        ))}
      </ol>
    </>
  );
}

export function Showcase() {
  const roomy = useMedia("(min-width: 721px) and (min-height: 600px)");
  return (
    <Section id="task" label="04 One task">
      {roomy && !lessMotion() ? <Scrolled /> : <Listed />}
    </Section>
  );
}
