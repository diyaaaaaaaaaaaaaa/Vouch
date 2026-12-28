import { useState } from "react";
import type { PageProps } from "../App";
import { get, post } from "../api";
import { ATTACKS, AttackTabs, LEVELS, Result, TESTED } from "../components/attacks";
import { Status } from "../components/common";
import { Playback } from "../components/Playback";
import type { AttackState } from "../types";
import { usePoll } from "../usePoll";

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
            {status?.demo ? "Take control to run an attack." : "This is a read-only view."}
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
    </>
  );
}
