import type { Choice } from "../types";

/* The candidates the hub ranked, with the chosen one solid and named. */
export function Bars({ choice }: { choice: Choice }) {
  return (
    <ul className="bars" aria-label={`Candidates, ranked out of 100`}>
      {choice.candidates.map((candidate) => {
        const chosen = candidate.agent_id === choice.chosen_id;
        return (
          <li key={candidate.agent_id} className={chosen ? "bar chosen" : "bar"}>
            <span>{candidate.name}{chosen && " ✔"}</span>
            <span className="track">
              <i style={{ width: `${Math.max(0, Math.min(100, candidate.score))}%` }} />
            </span>
            <span>{candidate.score.toFixed(1)}</span>
          </li>
        );
      })}
    </ul>
  );
}
