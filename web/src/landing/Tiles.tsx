import { FileX, Star, UserCheck, UserX } from "lucide-react";
import { get } from "../api";
import { Result, TESTED } from "../components/attacks";
import type { AttackReport, AttackState } from "../types";
import { usePoll } from "../usePoll";
import { Section } from "./Section";

const TILES = [
  { id: "impersonation", title: "Impersonation", Icon: UserX },
  { id: "fake-reviews", title: "Fake reviews", Icon: Star },
  { id: "bad-work", title: "Bad work", Icon: FileX },
  { id: "vouching", title: "Vouching", Icon: UserCheck },
];

const newest = (runs: [string, AttackReport][]) =>
  runs.reduce((a, b) => (b[1].finished_ms > a[1].finished_ms ? b : a));

/* Our tested results, with the visitor's own run of a level taking its place.
   The count covers all three, so a later good result cannot hide a bad one. */
function Latest({ id, results }: { id: string; results: Record<string, AttackReport> }) {
  const runs = Object.entries(results).filter(([key]) => key.startsWith(`${id}/`));
  const mine = runs.length ? newest(runs) : null;
  if (!TESTED[id]) { // vouching is a demonstration: it has no verdict
    return (
      <span className="lp-result">
        {mine ? `Your latest run: ${mine[0].split("/")[1]} newcomer` : "If the newcomer fails, both lose points"}
      </span>
    );
  }
  const levels = Object.entries(TESTED[id]).map(([level, ours]) => results[`${id}/${level}`]?.result ?? ours);
  const through = levels.filter((result) => result === "GOT THROUGH").length;
  return (
    <span className="lp-result">
      {mine
        ? <>Your latest run, {mine[0].split("/")[1]}: <Result result={mine[1].result} /></>
        : <strong className="lp-tested">Our tested result</strong>}
      <span>{`${through} of ${levels.length} levels got through`}</span>
    </span>
  );
}

export function Tiles() {
  const { data } = usePoll(() => get<AttackState>("/attacks"), "attacks");
  return (
    <Section id="attacks" label="05 Attacks">
      <h2 className="lp-h-section">Three attacks. <span className="lp-hl">Honest results.</span></h2>
      <p className="lp-lead">These attackers are scripted, not AI. Vouching is a bonus.</p>
      <ul className="lp-columns lp-attacks">
        {TILES.map((tile) => (
          <li key={tile.id}>
            <a href="#/attacks">
              <tile.Icon size={40} strokeWidth={1.5} aria-hidden="true" />
              <strong>{tile.title}</strong>
              <Latest id={tile.id} results={data?.results ?? {}} />
              <span className="lp-tile-link">Open the Attack Lab</span>
            </a>
          </li>
        ))}
      </ul>
    </Section>
  );
}
