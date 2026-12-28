import type { CSSProperties } from "react";
import type { Agent } from "../types";
import { Section } from "./Section";

const SECONDS = 36;

/* An original hub shape: a six-sided core with six spokes. */
function HubShape() {
  const spokes = [0, 60, 120, 180, 240, 300];
  return (
    <svg className="lp-hubshape" viewBox="-100 -100 200 200" role="img" aria-label="The hub">
      <circle r="88" className="lp-halo" />
      {spokes.map((angle) => (
        <g key={angle} transform={`rotate(${angle})`}>
          <line x1="0" y1="0" x2="0" y2="-72" />
          <circle cy="-72" r="7" />
        </g>
      ))}
      <path d="M0 -48 L42 -24 L42 24 L0 48 L-42 24 L-42 -24 Z" />
      <text y="6">HUB</text>
    </svg>
  );
}

/* Where an agent rests with reduced motion, and where it starts otherwise. */
function place(index: number, count: number): CSSProperties {
  const angle = (index / count) * 2 * Math.PI;
  return {
    "--x": Math.cos(angle).toFixed(3),
    "--y": Math.sin(angle).toFixed(3),
    animationDelay: `${(-index / count) * SECONDS}s`,
  } as CSSProperties;
}

export function Orbit({ agents }: { agents: Agent[] }) {
  return (
    <Section className="lp-wrap lp-orbit">
      <h2 className="lp-h-light">Everything goes through <span className="lp-hl">one hub.</span></h2>
      <div className="lp-ring">
        <div className="lp-ellipse" aria-hidden="true" />
        <HubShape />
        <ul aria-label="Agents on the network">
          {agents.map((agent, index) => (
            <li key={agent.profile.agent_id} style={place(index, agents.length)}>
              <span title={agent.profile.name}>{agent.profile.name}</span>
            </li>
          ))}
        </ul>
      </div>
      {agents.length === 0 && <p className="lp-muted">No agents to circle yet.</p>}
      <p className="lp-lead">So every action can be checked, logged and stopped.</p>
    </Section>
  );
}
