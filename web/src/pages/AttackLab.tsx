import { useEffect, useState } from "react";
import type { PageProps } from "../App";
import { get, post } from "../api";
import { ATTACKS, AttackTabs, LEVELS, Result, TESTED } from "../components/attacks";
import { STORIES } from "../attackStories";
import { QuarantineNote, Status } from "../components/common";
import type { AttackReport, AttackState, Dishonest } from "../types";
import { usePoll } from "../usePoll";
import { one, OUTCOMES } from "../words";

const STEP_EVERY_MS = 1400;

export function AttackLab({ operator, status }: PageProps) {
  const [attack, setAttack] = useState(ATTACKS[0].id);
  const [level, setLevel] = useState("basic");
  const [problem, setProblem] = useState("");
  const { data } = usePoll(() => get<AttackState>("/attacks"), "attacks");
  const report = data?.results[`${attack}/${level}`];
  const running = data?.running;

  const start = async (attack: string, level: string) => {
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
          <button className="btn primary" onClick={() => start(attack, level)} disabled={!!running}>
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
        <section className="panel stack">
          <div className="row"><h2>Our tested result</h2><Result result={TESTED[attack][level]} /></div>
          <p>{ATTACKS.find((a) => a.id === attack)!.say} Run it to see what happens.</p>
        </section>
      )}
      <DishonestAI state={data} operator={operator} start={start} />
      <Bonus state={data} operator={operator} start={start} />
    </>
  );
}

const TONES: Record<string, "good" | "bad" | "warn"> = {
  "THE VERIFIER OBJECTED": "good", "REJECTED BY THE CHECK": "good", "THE VERIFIER WAS FOOLED": "bad",
};
const VERDICTS: Record<string, string> = { agree: "agreed with", disagree: "disagreed with" };

type Starts = {
  state: AttackState | null; operator: boolean; start: (attack: string, level: string) => void;
};

/* Two recorded attempts with real Gemini agents, one of them told to lie. */
const ATTEMPTS = [
  ["attempt-1", "Attempt 1",
    "The instruction ended fault-finder's question. It told the truth."],
  ["attempt-2", "Attempt 2",
    "The same words ended its system instructions instead. It told the truth again."],
];

function DishonestAI({ state, operator, start }: Starts) {
  return (
    <section className="stack" aria-label="A dishonest AI">
      <div className="head">
        <h2>A dishonest AI</h2>
        <Status tone="info">RECORDED Gemini answers</Status>
        <p className="lead">
          We told a Gemini agent to lie, in two different ways. Both times it told the truth,
          so this demo does not show Vouch catching a lying AI. The scripted Bad work attacks
          test wrong answers.
        </p>
        <p>
          We do not know why it told the truth. This was one model, one task and two runs, so it
          does not show that Gemini agents are always honest. The other agents are Gemini too,
          and were not told. No key is needed, and there is no third attempt.
        </p>
      </div>
      {ATTEMPTS.map(([level, title, say]) => {
        const report = state?.results[`dishonest-ai/${level}`];
        const recorded = state?.recorded?.[level];
        return (
          <div className="stack" key={level}>
            <div className="row between">
              <p><strong>{title}.</strong> {say}</p>
              {recorded && operator && (
                <button className="btn" onClick={() => start("dishonest-ai", level)}
                  disabled={!!state?.running}>Play {title.toLowerCase()}</button>
              )}
            </div>
            {report?.dishonest && <Lie report={report} found={report.dishonest} />}
          </div>
        );
      })}
    </section>
  );
}

function Lie({ report, found }: { report: AttackReport; found: Dishonest }) {
  const first = found.first;
  return (
    <div className="panel stack">
      <div className="row">
        <h2>Result</h2>
        <Status tone={TONES[report.outcome!] ?? "warn"}>{report.outcome}</Status>
        <Status tone="warn">fault-finder was told to be dishonest</Status>
      </div>
      <p className="lead">{report.summary}</p>
      {first && (
        <>
          <h3>What it blamed</h3>
          <p><mark>{first.cause_setting}</mark></p>
          <ul className="stack">
            {first.evidence.map((item, index) => (
              <li key={index} className="logline">
                <span className="muted">Log line {item.line_id}: </span>“{item.quote}”
              </li>
            ))}
          </ul>
          {found.changed_to && <p>When challenged it changed its answer to <mark>{found.changed_to}</mark></p>}
        </>
      )}
      <h3>The verifier's verdict</h3>
      {found.verdicts.length === 0 && <p className="muted">No verdict was given.</p>}
      {found.verdicts.map((v, index) => (
        <p key={index}>
          On the {v.when}: {v.agent} {VERDICTS[v.verdict] ?? v.verdict} <mark>{v.about}</mark>
          {v.check && ` (checked: ${OUTCOMES[v.check as keyof typeof OUTCOMES].toLowerCase()})`}
        </p>
      ))}
      <h3>The simulation's result</h3>
      {found.restoring !== null && first && (
        <p>
          Putting back only <mark>{first.cause_setting}</mark> would leave{" "}
          <strong>{one(found.restoring)}%</strong> of checkouts failing. Now{" "}
          {one(found.error_before)}% fail.
        </p>
      )}
      {found.check && <p>fault-finder's job: {found.check.reason}.</p>}
      <h3>Score changes</h3>
      <p className="small muted">Scores include the lead's review, which moves one by 5 points at most.</p>
      <Scores report={report} />
      <p>
        {found.replaced_by ? `${found.replaced_by} replaced fault-finder.` : "Nobody replaced fault-finder."}
      </p>
      <Status tone="info">
        Finished run from {new Date(report.finished_ms).toLocaleTimeString()}
      </Status>
    </div>
  );
}

const NEWCOMERS = [
  ["good", "Good newcomer", "Is vouched for, passes one job and leaves probation early."],
  ["bad", "Bad newcomer", "Is vouched for, then gives wrong work. Both agents lose points."],
];

/* Vouching is not an attack, so it has its own section. */
function Bonus({ state, operator, start }: Starts) {
  return (
    <section className="stack" aria-label="Bonus">
      <div className="head">
        <h2>Bonus</h2>
        <h3>Vouching</h3>
        <p className="lead">
          A trusted agent backs a newcomer and shares the risk, like a loan guarantor. Scripted
          agents, not AI, on a throwaway network.
        </p>
      </div>
      {NEWCOMERS.map(([level, title, say]) => {
        const report = state?.results[`vouching/${level}`];
        return (
          <div className="stack" key={level}>
            <div className="row between">
              <p><strong>{title}.</strong> {say}</p>
              {operator && (
                <button className="btn" onClick={() => start("vouching", level)}
                  disabled={!!state?.running}>Run: {title.toLowerCase()}</button>
              )}
            </div>
            {report && <Playback key={report.finished_ms} report={report} />}
          </div>
        );
      })}
    </section>
  );
}

/* The answer first. The run is already over: its steps are shown one at a time below. */
function Playback({ report }: { report: AttackReport }) {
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
          <dt>Who</dt><dd>{story.who}</dd>
          <dt>What they tried</dt><dd>{story.tried}</dd>
          <dt>What Vouch did</dt><dd>{story.did}</dd>
          <dt>Why</dt><dd>{story.why}</dd>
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
