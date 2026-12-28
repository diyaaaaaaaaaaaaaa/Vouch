import { Pause, Play } from "lucide-react";
import { KeyboardEvent, useRef, useState } from "react";
import type { Agent } from "../types";
import { one, SKILLS } from "../words";
import { lessMotion, useOnScreen } from "./hooks";
import { Section } from "./Section";
import { useSpin } from "./useSpin";

const jobs = (agent: Agent) => agent.profile.skills.map((skill) => SKILLS[skill] ?? skill).join(", ");

/* One agent. The back face is plain, so text is never seen mirrored. */
function Card({ agent, index }: { agent: Agent; index: number }) {
  return (
    <div className={index % 2 ? "lp-card lp-card-amber" : "lp-card"}>
      <div className="lp-face">
        <strong className="lp-name">{agent.profile.name}</strong>
        <span className="lp-job">{jobs(agent)}</span>
        <b>{one(agent.overall_score)}</b>
      </div>
      <div className="lp-face lp-back" />
    </div>
  );
}

/* What a screen reader hears instead of the ring. */
function PlainList({ agents }: { agents: Agent[] }) {
  return (
    <ul className="lp-sr" aria-label="Agents on the network">
      {agents.map((agent) => (
        <li key={agent.profile.agent_id}>{agent.profile.name}: {jobs(agent)}, score {one(agent.overall_score)}</li>
      ))}
    </ul>
  );
}

function Ring({ agents }: { agents: Agent[] }) {
  const ring = useRef<HTMLDivElement>(null);
  const [paused, setPaused] = useState(false);
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  const onScreen = useOnScreen(ring);
  const turning = !paused && !hover && !focus && onScreen;
  const { turnBy, drag } = useSpin(ring, turning, onScreen, agents.length);
  const arrows = (event: KeyboardEvent) => {
    const way = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!way) return;
    event.preventDefault();
    turnBy((way * 360) / agents.length);
  };
  return (
    <>
      <div className="lp-stage" tabIndex={0} role="group" data-turning={turning}
        aria-label="Ring of agents. Left and right arrow keys turn it."
        onPointerEnter={(e) => e.pointerType === "mouse" && setHover(true)}
        onPointerLeave={() => setHover(false)}
        onFocus={() => setFocus(true)} onBlur={() => setFocus(false)} onKeyDown={arrows} {...drag}>
        <div ref={ring} className="lp-ring" aria-hidden="true">
          <div className="lp-hub">HUB</div>
          {agents.map((agent, index) => <Card key={agent.profile.agent_id} agent={agent} index={index} />)}
        </div>
      </div>
      <button className="lp-square" aria-label={paused ? "Play the ring" : "Pause the ring"}
        onClick={() => setPaused(!paused)}>
        {paused ? <Play size={18} strokeWidth={1.75} /> : <Pause size={18} strokeWidth={1.75} />}
      </button>
    </>
  );
}

/* With reduced motion the same cards lie flat, so every one can be read. */
function Still({ agents }: { agents: Agent[] }) {
  return (
    <div className="lp-still" aria-hidden="true">
      <div className="lp-hub">HUB</div>
      {agents.map((agent, index) => <Card key={agent.profile.agent_id} agent={agent} index={index} />)}
    </div>
  );
}

export function HubRing({ agents }: { agents: Agent[] }) {
  const View = lessMotion() ? Still : Ring;
  return (
    <Section id="hub" label="03 The hub">
      <h2 className="lp-h-light">Everything goes through <span className="lp-hl">one hub.</span></h2>
      {agents.length === 0 ? (
        <>
          <div className="lp-still"><div className="lp-hub">HUB</div></div>
          <p className="lp-muted">No agents connected yet.</p>
        </>
      ) : (
        <div className="lp-hubview">
          <View agents={agents} />
          <PlainList agents={agents} />
        </div>
      )}
      <p className="lp-lead">So every action can be checked, logged and stopped.</p>
    </Section>
  );
}
