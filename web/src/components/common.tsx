import { ReactNode, useState } from "react";
import type { Agent } from "../types";

type Tone = "good" | "bad" | "warn" | "info" | "plain";
const MARKS: Record<Tone, string> = { good: "✔", bad: "✖", warn: "!", info: "●", plain: "○" };

/* Status is a mark and a word, so it never depends on colour. */
export function Status({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className={`status ${tone}`}>
      <span aria-hidden="true">{MARKS[tone]}</span>
      {children}
    </span>
  );
}

const AGENT_TONES: Record<string, Tone> = {
  active: "good", probation: "info", paused: "warn", quarantined: "bad", revoked: "bad",
};

/* While everything is stopped, no agent should look ready to work. */
export function AgentStatus({ status, stopped }: { status: string; stopped?: boolean }) {
  if (stopped && status === "active") return <Status tone="plain">stopped</Status>;
  return <Status tone={AGENT_TONES[status] ?? "plain"}>{status}</Status>;
}

/* Why a control is missing for someone who has not taken control. */
export function NeedControl({ demo, to }: { demo?: boolean; to: string }) {
  return (
    <p className="muted small">
      {demo ? `Press Take control to ${to}. Refreshing the page signs you out.`
        : "This is a read-only view."}
    </p>
  );
}

export function QuarantineNote() {
  return (
    <p className="small">
      Quarantined means it cannot work until a person releases it. Its score stays low.
    </p>
  );
}

/* Who shares this agent's risk. */
export function BackedBy({ agent }: { agent: Agent }) {
  const names = [...new Set((agent.vouchers ?? []).map((v) => v.name))];
  return names.length ? <p className="small">Backed by {names.join(", ")}</p> : null;
}

/* The short name; the full ID only when asked for. */
export function Name({ agents, id }: { agents: Agent[]; id: string | null }) {
  const [full, setFull] = useState(false);
  const found = agents.find((a) => a.profile.agent_id === id);
  return (
    <>
      <strong>{found?.profile.name ?? "an agent"}</strong>
      {id && (
        <button className="btn link small id" onClick={() => setFull(!full)} aria-expanded={full}>
          {full ? ` ${id}` : " ID"}
        </button>
      )}
    </>
  );
}

export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="panel stack">
      <h3>{title}</h3>
      <div className="muted">{children}</div>
    </div>
  );
}

export function HubDown() {
  return (
    <div className="banner bad" role="alert">
      <strong>The hub is not answering.</strong> Start it again in your terminal, for example with{" "}
      <code>.\.venv\Scripts\python -m vouch.run dashboard --mode replay</code>. This page will
      reconnect by itself.
    </div>
  );
}

export function Dialog({ label, onClose, children }: {
  label: string; onClose: () => void; children: ReactNode;
}) {
  return (
    <div className="shade" onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="card dialog stack" role="dialog" aria-modal="true" aria-label={label}>
        {children}
      </div>
    </div>
  );
}

export function Confirm({ question, yes, onYes, onNo }: {
  question: string; yes: string; onYes: () => void; onNo: () => void;
}) {
  return (
    <Dialog label={question} onClose={onNo}>
      <h3>{question}</h3>
      <div className="row">
        <button className="btn stop" onClick={onYes}>{yes}</button>
        <button className="btn" onClick={onNo} autoFocus>Keep it</button>
      </div>
    </Dialog>
  );
}
