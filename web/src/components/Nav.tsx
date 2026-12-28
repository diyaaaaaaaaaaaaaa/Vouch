import { useEffect, useState } from "react";
import { enterAsOperator, forgetOperator, get, post } from "../api";
import type { Agent, Alert, Status as HubStatus } from "../types";
import { usePoll } from "../usePoll";
import { MODES } from "../words";
import { Status } from "./common";
import { Logo } from "./Logo";

const LINKS = [["network", "Network"], ["task", "Task"], ["attacks", "Attack Lab"], ["log", "Activity log"]];

function Alerts({ agents, page }: { agents: Agent[]; page: string }) {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [page]); // another page, another subject
  const { data } = usePoll(() => get<{ alerts: Alert[] }>("/alerts"), "alerts");
  const alerts = [...(data?.alerts ?? [])].sort((a, b) => b.at_ms - a.at_ms);
  const name = (id: string | null) => agents.find((a) => a.profile.agent_id === id)?.profile.name;
  return (
    <div className="alerts">
      <button className="btn" onClick={() => setOpen(!open)} aria-expanded={open}>
        Alerts {alerts.length}
      </button>
      {open && (
        <div className="card alerts-box stack small">
          {alerts.length === 0 && <p>No alerts. Problems that need you will appear here.</p>}
          {alerts.map((alert) => (
            <p key={alert.seq}>
              {name(alert.agent_id) && <strong>{name(alert.agent_id)}: </strong>}
              {alert.text}
              <span className="muted">
                {" "}{new Date(alert.at_ms).toLocaleTimeString()}
                {alert.count > 1 && ` (${alert.count} times)`}
              </span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

export function Nav({ page, status, agents, operator, refresh }: {
  page: string; status: HubStatus | null; agents: Agent[]; operator: boolean; refresh: () => void;
}) {
  const [problem, setProblem] = useState("");
  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
    refresh();
  };
  return (
    <header className="nav">
      <div className="wrap">
        <a className="wordmark" href="#/"><Logo /></a>
        <nav aria-label="Pages">
          {LINKS.map(([id, label]) => (
            <a key={id} href={`#/${id}`} aria-current={page === id ? "page" : undefined}>{label}</a>
          ))}
        </nav>
        <div className="tools">
          {status && (
            <Status tone="info">
              {status.view && "Saved run: "}{MODES[status.mode] ?? "mode not recorded"}
            </Status>
          )}
          {status && !status.demo && <Status tone="plain">Read-only</Status>}
          {status?.stop_all && <Status tone="bad">Everything is stopped</Status>}
          {operator && <Alerts agents={agents} page={page} />}
          {operator && status && (
            <button
              className="btn stop"
              onClick={() => act(() => post(status.stop_all ? "/control/resume-all" : "/control/stop-all"))}
            >
              {status.stop_all ? "▶ Resume all" : "■ Stop all"}
            </button>
          )}
          {status?.demo && !operator && page !== "task" && ( // the task page has its own button
            <button className="btn amber" onClick={() => act(enterAsOperator)}>
              Take control
            </button>
          )}
          {operator && (
            <button className="btn link" onClick={() => { forgetOperator(); refresh(); }}>Leave</button>
          )}
          {problem && <span role="alert" className="small">{problem}</span>}
        </div>
      </div>
    </header>
  );
}
