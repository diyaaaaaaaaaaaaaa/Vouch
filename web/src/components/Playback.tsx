import { useEffect, useState } from "react";
import { STORIES } from "../attackStories";
import type { AttackReport } from "../types";
import { one } from "../words";
import { Result } from "./attacks";
import { QuarantineNote, Status } from "./common";

const STEP_EVERY_MS = 1400;

/* The answer first. The run is already over: its steps are shown one at a time below. */
export function Playback({ report }: { report: AttackReport }) {
  const [shown, setShown] = useState(1);
  const [open, setOpen] = useState(false); // the technical steps, closed at first
  const story = STORIES[`${report.attack}/${report.level}`];
  const total = report.steps.length;
  const done = shown >= total;
  useEffect(() => {
    if (done || !open) return;
    const timer = setTimeout(() => setShown((n) => n + 1), STEP_EVERY_MS);
    return () => clearTimeout(timer);
  }, [shown, done, open]);

  return (
    <section className="panel stack">
      <div className="row"><h2>Your latest run</h2>{report.result && <Result result={report.result} />}</div>
      {story && story.result === report.result ? (
        <dl className="story">
          <div><dt>Who</dt><dd>{story.who}</dd></div>
          <div><dt>What they tried</dt><dd>{story.tried}</dd></div>
          <div><dt>What Vouch did</dt><dd>{story.did}</dd></div>
          <div><dt>Why</dt><dd>{story.why}</dd></div>
        </dl>
      ) : <p className="lead">{report.summary ?? report.reason}</p>}
      <Scores report={report} />
      <Status tone="info">Finished run from {new Date(report.finished_ms).toLocaleTimeString()}</Status>
      <details className="stack" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>See the technical steps</summary>
      <div className="row">
        <span className="small muted">The finished run, replayed step by step.</span>
        {!done && <button className="btn" onClick={() => setShown(total)}>Show all</button>}
        {done && <button className="btn" onClick={() => setShown(1)}>Replay the steps</button>}
      </div>
      <h3>What was tried</h3>
      <p>{report.tried}</p>
      <ol className="stack">
        {report.steps.slice(0, shown).map((step, index) => (
          <li key={index} className="inner">
            <p><strong>{index + 1}. {step.what}</strong></p>
            <p>{step.response}</p>
            {step.log.length > 0 && (
              <details>
                <summary className="small">Show log entries</summary>
                {step.log.map((line) => (
                  <p key={line.entry} className="small muted">Log #{line.entry}: {line.text}</p>
                ))}
              </details>
            )}
          </li>
        ))}
      </ol>
      {done && report.attempts.map((attempt) => (
        <p key={attempt.what} className="row">
          <Result result={attempt.result} />
          <span><strong>{attempt.what}.</strong> {attempt.why}</span>
        </p>
      ))}
      </details>
    </section>
  );
}

const LONG_TABLE = 6;
const VICTIMS = ["cause-finder", "cause-rival"]; // in impersonation

function role(attack: string, group: string, name: string) {
  if (group === "attacker") return "Attacker";
  return attack === "impersonation" && VICTIMS.includes(name) ? "Victim" : "Honest agent";
}

function Scores({ report }: { report: AttackReport }) {
  const [all, setAll] = useState(false);
  const rows = [
    ...Object.entries(report.attackers).map((r) => ["attacker", ...r] as const),
    ...Object.entries(report.honest).map((r) => ["honest", ...r] as const),
  ];
  const long = rows.length > LONG_TABLE;
  const changed = rows.filter(([, , r]) =>
    r.before.overall !== r.after.overall || r.before.status !== r.after.status);
  return (
    <>
      <table className="scores">
        <thead>
          <tr>
            <th>Agent</th>{report.result && <th>Role</th>}<th>Score before → after</th><th>Status after</th>
          </tr>
        </thead>
        <tbody>
          {(long && !all ? changed : rows).map(([group, name, record]) => (
            <tr key={name}>
              <td>
                {name}
                {!!record.after.backed_by?.length && (
                  <span className="small"> Backed by {record.after.backed_by.join(", ")}</span>
                )}
              </td>
              {report.result && <td>{role(report.attack, group, name)}</td>}
              <td>{one(record.before.overall)} → {one(record.after.overall)}</td>
              <td>{record.after.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {long && (
        <button className="btn" style={{ justifySelf: "start" }} onClick={() => setAll(!all)}>
          {all ? "Show only changed agents" : "Show all agents"}
        </button>
      )}
      {rows.some(([, , r]) => r.after.status === "quarantined") && <QuarantineNote />}
    </>
  );
}
