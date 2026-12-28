import type { Agent } from "../types";
import { Section } from "./Section";

/* A still diagram: the hub, one straight line to each real agent. */
export function HubDiagram({ agents }: { agents: Agent[] }) {
  return (
    <Section label="03 The hub">
      <h2 className="lp-h-light">Everything goes through <span className="lp-hl">one hub.</span></h2>
      <div className="lp-diagram">
        <div className="lp-hub">HUB</div>
        {agents.length === 0 ? (
          <p className="lp-muted lp-nobody">No agents connected yet.</p>
        ) : (
          <ul aria-label="Agents on the network">
            {agents.map((agent) => (
              <li key={agent.profile.agent_id}>
                <span className="lp-name" title={agent.profile.name}>{agent.profile.name}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="lp-lead">So every action can be checked, logged and stopped.</p>
    </Section>
  );
}
