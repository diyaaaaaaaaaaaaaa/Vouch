import { useEffect, useState } from "react";
import type { PageProps } from "../App";
import { get, post } from "../api";
import { ATTACKS, AttackTabs, LEVELS, Result } from "../components/attacks";
import { Empty, Status } from "../components/common";
import type { AttackReport, AttackState } from "../types";
import { usePoll } from "../usePoll";
import { one } from "../words";

const STEP_EVERY_MS = 1400;

export function AttackLab({ operator, status }: PageProps) {
  const [attack, setAttack] = useState(ATTACKS[0].id);
  const [level, setLevel] = useState("basic");
  const [problem, setProblem] = useState("");
  const { data } = usePoll(() => get<AttackState>("/attacks"), "attacks");
  const report = data?.results[`${attack}/${level}`];
  const running = data?.running;

  const run = async () => {
    try {
      await post("/attacks", { attack, level });
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
  };

  return (
    <>
      <div className="head">
        <h1>Try to <span className="hl">cheat it.</span></h1>
        <p className="lead">
          Each attack runs for real against a fresh, throwaway network. Your own data is not touched.
          We report what gets through.
        </p>
        <Status tone="warn">Attackers are scripted, not AI</Status>
      </div>
      <AttackTabs chosen={attack} onChoose={setAttack} />
      <div className="row" style={{ justifyContent: "center" }}>
        <div className="seg" aria-label="Level">
          {LEVELS.map((l) => (
            <button key={l.id} aria-pressed={level === l.id} onClick={() => setLevel(l.id)}>{l.title}</button>
          ))}
        </div>
        {operator ? (
          <button className="btn primary" onClick={run} disabled={!!running}>
            {running ? "Running…" : "Run this attack"}
          </button>
        ) : (
          <span className="muted small">
            {status?.demo ? "Enter as test operator to run an attack." : "This is a read-only view."}
          </span>
        )}
      </div>
      {problem && <div className="banner bad" role="alert">{problem}</div>}
      {data?.error && <div className="banner bad">{data.error}</div>}
      {running && (
        <div className="banner calm">
          Running {running.attack} ({running.level}) on a throwaway network. It takes a few seconds.
        </div>
      )}
      {report ? <Playback key={`${attack}/${level}/${report.finished_ms}`} report={report} /> : (
        <Empty title="Not run yet">{ATTACKS.find((a) => a.id === attack)!.say} Run it to see what happens.</Empty>
      )}
    </>
  );
}

/* The answer first. The run is already over: its steps are shown one at a time below. */
function Playback({ report }: { report: AttackReport }) {
  const [shown, setShown] = useState(1);
  const total = report.steps.length;
  const done = shown >= total;
  useEffect(() => {
    if (done) return;
    const timer = setTimeout(() => setShown((n) => n + 1), STEP_EVERY_MS);
    return () => clearTimeout(timer);
  }, [shown, done]);

  return (
    <section className="panel stack">
      <div className="row"><h2>Result</h2><Result result={report.result} /></div>
      <p className="lead">{report.summary ?? report.reason}</p>
      <Scores report={report} />
      <div className="row between">
        <Status tone="info">
          Finished run from {new Date(report.finished_ms).toLocaleTimeString()}, replayed step by step
        </Status>
        <div className="row">
          {!done && <button className="btn" onClick={() => setShown(total)}>Show all</button>}
          {done && <button className="btn" onClick={() => setShown(1)}>Replay the steps</button>}
        </div>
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
    </section>
  );
}

function Scores({ report }: { report: AttackReport }) {
  const rows = [
    ...Object.entries(report.attackers).map((r) => ["attacker", ...r] as const),
    ...Object.entries(report.honest).map((r) => ["honest", ...r] as const),
  ];
  return (
    <table>
      <thead><tr><th>Agent</th><th>Score before → after</th><th>Status after</th></tr></thead>
      <tbody>
        {rows.map(([group, name, record]) => (
          <tr key={name}>
            <td>{name} <span className="muted small">({group})</span></td>
            <td>{one(record.before.overall)} → {one(record.after.overall)}</td>
            <td>{record.after.status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
