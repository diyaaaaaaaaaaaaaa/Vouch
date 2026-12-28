import { get } from "../api";
import { Result, TESTED } from "../components/attacks";
import type { AttackReport, AttackState } from "../types";
import { usePoll } from "../usePoll";
import { Section } from "./Section";

const ATTACKS = [
  ["impersonation", "Impersonation", "An agent pretends to be another one."],
  ["fake-reviews", "Fake reviews", "Fake accounts praise each other."],
  ["bad-work", "Bad work", "A trusted agent gives a wrong answer."],
];

type Results = Record<string, AttackReport>;

/* The visitor's newest run of one attack, as [level, report]. */
function latest(id: string, results: Results) {
  const runs = Object.entries(results).filter(([key]) => key.startsWith(`${id}/`));
  if (!runs.length) return null;
  const [key, report] = runs.reduce((a, b) => (b[1].finished_ms > a[1].finished_ms ? b : a));
  return [key.split("/")[1], report] as const;
}

/* Our tested results, with the visitor's own run of a level taking its place.
   The count covers all three, so a later good result cannot hide a bad one. */
function Count({ id, results }: { id: string; results: Results }) {
  const mine = latest(id, results);
  const levels = Object.entries(TESTED[id]).map(([level, ours]) => results[`${id}/${level}`]?.result ?? ours);
  const through = levels.filter((result) => result === "GOT THROUGH").length;
  return (
    <div>
      <p className="lp-source">
        {mine ? <>Your latest run, {mine[0]}: <Result result={mine[1].result} /></> : "Our tested result"}
      </p>
      <span className="lp-res">{through} of {levels.length}</span>
      <p>levels got through</p>
    </div>
  );
}

export function Tiles() {
  const { data } = usePoll(() => get<AttackState>("/attacks"), "attacks");
  const results = data?.results ?? {};
  const vouched = latest("vouching", results);
  return (
    <Section id="attacks">
      <h2>Three attacks. <em>Honest results.</em></h2>
      <ul className="lp-columns lp-attacks">
        {ATTACKS.map(([id, title, say]) => (
          <li key={id}>
            <Count id={id} results={results} />
            <div>
              <h3>{title}</h3>
              <p>{say}</p>
            </div>
          </li>
        ))}
        <li>
          <div>
            <p className="lp-source">{vouched ? `Your latest run: ${vouched[0]} newcomer` : "Scripted, not AI"}</p>
            <span className="lp-res lp-bonus">Bonus</span>
          </div>
          <div>
            <h3>Vouching</h3>
            <p>If the newcomer fails, both lose points.</p>
          </div>
        </li>
      </ul>
      <p className="lp-recorded">These attackers are scripted, not AI.</p>
    </Section>
  );
}
