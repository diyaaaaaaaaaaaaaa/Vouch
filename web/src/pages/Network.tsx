import { useState } from "react";
import type { PageProps } from "../App";
import { get, post } from "../api";
import { AgentStatus, BackedBy, Confirm, Dialog, Empty, NeedControl, QuarantineNote, Status } from "../components/common";
import { Vouching } from "../components/Vouching";
import type { Agent, Change } from "../types";
import { usePoll } from "../usePoll";
import { one, OUTCOMES, SKILLS } from "../words";

export function Network({ status, agents, operator }: PageProps) {
  const [open, setOpen] = useState("");
  const selected = agents.find((a) => a.profile.agent_id === open);
  return (
    <>
      <div className="head">
        <h1>Every agent has an owner and <span className="hl">a record.</span></h1>
        <p className="lead">Scores come from checked work, plus small changes from reviews. New agents start at 25.</p>
      </div>
      {!status && <p className="muted">Waiting for the hub…</p>}
      {status && agents.length === 0 && (
        <Empty title="No agents yet">
          Run <code>python -m vouch.run dashboard --mode replay</code> and they appear here.
        </Empty>
      )}
      <div className="cards">
        {agents.map((agent) => (
          <AgentCard key={agent.profile.agent_id} agent={agent} stopped={status?.stop_all}
            running={running(status, agent)}
            onOpen={() => setOpen(agent.profile.agent_id)} />
        ))}
      </div>
      {selected && (
        <Details agent={selected} running={running(status, selected)} agents={agents}
          operator={operator} status={status} onClose={() => setOpen("")} />
      )}
      {status && <Vouching operator={operator} demo={status.demo} />}
    </>
  );
}

/* A connected agent that is paused or stopped is not running. */
function running(status: PageProps["status"], agent: Agent) {
  if (!status?.online.includes(agent.profile.agent_id)) return "Not running.";
  if (agent.paused_by) return "Paused.";
  return status.stop_all ? "Stopped." : "Running now.";
}

function AgentCard({ agent, running, stopped, onOpen }: {
  agent: Agent; running: string; stopped?: boolean; onOpen: () => void;
}) {
  const skills = Object.entries(agent.skills);
  const latest = agent.reviews_received[agent.reviews_received.length - 1];
  return (
    <article className="card stack">
      <div className="row between">
        <h3>{agent.profile.name}</h3>
        <AgentStatus status={agent.status} stopped={stopped} />
      </div>
      <p className="small muted">
        Owner: {agent.owner_name}. {running}
      </p>
      <BackedBy agent={agent} />
      {skills.map(([skill, record]) => (
        <div key={skill}>
          <div className="figure">{one(record.score)}</div>
          <p className="small">
            {SKILLS[skill] ?? skill}. Confidence {Math.round(record.confidence * 100)}%:{" "}
            {record.passed} passed, {record.failed} failed.
            {record.on_probation && " Still on probation."}
          </p>
        </div>
      ))}
      <p className="small muted">May: {agent.profile.permissions.join(", ").replace(/_/g, " ")}</p>
      {latest && <p className="small">Latest review: {latest.value > 0 ? "+" : ""}{latest.value}, “{latest.reason}”</p>}
      <button className="btn" onClick={onOpen}>History and controls</button>
    </article>
  );
}

function Details({ agent, running, agents, operator, status, onClose }: {
  agent: Agent; running: string; agents: Agent[]; operator: boolean;
  status: PageProps["status"]; onClose: () => void;
}) {
  const id = agent.profile.agent_id;
  const { data } = usePoll(() => get<{ changes: Change[] }>(`/agents/${id}/history`), `history ${id}`);
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState("");
  const control = async (action: string) => {
    setAsking(false);
    try {
      await post(`/agents/${id}/${action}`);
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
  };
  const name = (agentId: string) => agents.find((a) => a.profile.agent_id === agentId)?.profile.name;
  return (
    <Dialog label={agent.profile.name} onClose={onClose}>
      <div className="row between">
        <h2>{agent.profile.name}</h2>
        <button className="btn" onClick={onClose} autoFocus>Close</button>
      </div>
      <div className="row"><AgentStatus status={agent.status} stopped={status?.stop_all} />
        {agent.paused_by && <span className="small">Paused by: {agent.paused_by}</span>}
      </div>
      {agent.status === "quarantined" && <QuarantineNote />}
      <p className="small muted">{running} Full ID: {id}</p>
      {operator ? (
        <div className="row">
          {agent.status !== "revoked" && (
            agent.paused_by
              ? <button className="btn" onClick={() => control("resume")}>▶ Resume</button>
              : <button className="btn" onClick={() => control("pause")}>❚❚ Pause</button>
          )}
          {agent.status === "quarantined" && (
            <button className="btn" onClick={() => control("release")}>Release from quarantine</button>
          )}
          {agent.status !== "revoked" && (
            <button className="btn stop" onClick={() => setAsking(true)}>✖ Revoke key</button>
          )}
        </div>
      ) : <NeedControl demo={status?.demo} to="pause or revoke" />}
      {problem && <p className="banner bad" role="alert">{problem}</p>}
      {asking && (
        <Confirm question={`Revoke ${agent.profile.name}'s key? It can never act again.`}
          yes="Revoke it" onYes={() => control("revoke")} onNo={() => setAsking(false)} />
      )}
      <h3>Why its score changed</h3>
      {data?.changes.length === 0 && <p className="muted">Nothing yet. It needs a checked job.</p>}
      <ul className="stack">
        {[...(data?.changes ?? [])].reverse().map((change) => (
          <li key={change.index} className="inner small">
            {change.kind === "job" && (
              <>
                <Status tone={change.outcome === "passed" ? "good" : "bad"}>{OUTCOMES[change.outcome!]}</Status>{" "}
                {change.case_id?.replace("_", " ")}: score {one(change.before!)} →{" "}
                {one(change.after!)}. {change.reason}.{!change.counted && " (repeat work: no credit)"}
              </>
            )}
            {change.kind === "vouch_penalty" && (
              <>
                <Status tone="bad">Vouching</Status> score {one(change.before!)} →{" "}
                {one(change.after!)}. {change.reason}.
              </>
            )}
            {change.kind === "identity_violation" && <><Status tone="bad">Impersonation</Status> {change.reason}</>}
            {change.kind === "review" && (
              <>
                <Status tone="info">Review</Status>{" "}
                {change.value! > 0 ? "+" : ""}{change.value} from {name(change.reviewer_id!) ?? "another agent"},
                on a scale of -100 to +100. Reviews can move a score by 5 points at most.
              </>
            )}
          </li>
        ))}
      </ul>
      <h3>Reviews</h3>
      {agent.reviews_received.length === 0 && <p className="muted">None yet.</p>}
      {agent.reviews_received.map((review) => (
        <p key={review.job_id} className="small">
          {name(review.reviewer_id)}: {review.value > 0 ? "+" : ""}{review.value}, “{review.reason}”
        </p>
      ))}
    </Dialog>
  );
}
