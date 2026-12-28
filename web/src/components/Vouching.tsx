import { useState } from "react";
import { get, post } from "../api";
import type { AttackState } from "../types";
import { usePoll } from "../usePoll";
import { NeedControl } from "./common";
import { Playback } from "./Playback";

const NEWCOMERS = [
  ["good", "Good newcomer", "Is vouched for, passes one job and leaves probation early for that skill."],
  ["bad", "Bad newcomer", "Is vouched for, then gives wrong work. Both agents lose points."],
];

/* A scripted demonstration, run by the same runner as the attacks. */
export function Vouching({ operator, demo }: { operator: boolean; demo: boolean }) {
  const [problem, setProblem] = useState("");
  const { data } = usePoll(() => get<AttackState>("/attacks"), "attacks");
  const running = data?.running;
  const start = async (level: string) => {
    try {
      await post("/attacks", { attack: "vouching", level });
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
  };
  return (
    <section className="stack" aria-label="Vouch for a newcomer">
      <div className="head">
        <h2>Vouch for a newcomer</h2>
        <p className="lead">
          A trusted agent backs a newcomer and shares the risk, like a loan guarantor. Scripted
          agents, not AI, on a throwaway network.
        </p>
      </div>
      {!operator && <NeedControl demo={demo} to="run a demonstration" />}
      {problem && <div className="banner bad" role="alert">{problem}</div>}
      {data?.error && <div className="banner bad">{data.error}</div>}
      {running?.attack === "vouching" && (
        <div className="banner calm">Running on a throwaway network. It takes a few seconds.</div>
      )}
      {NEWCOMERS.map(([level, title, say]) => {
        const report = data?.results[`vouching/${level}`];
        return (
          <div className="stack" key={level}>
            <div className="row between">
              <p><strong>{title}.</strong> {say}</p>
              {operator && (
                <button className="btn" onClick={() => start(level)} disabled={!!running}>
                  Run: {title.toLowerCase()}
                </button>
              )}
            </div>
            {report && <Playback key={report.finished_ms} report={report} />}
          </div>
        );
      })}
    </section>
  );
}
