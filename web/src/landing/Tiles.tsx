import { FileX, Star, UserCheck, UserX } from "lucide-react";
import { get } from "../api";
import { Result } from "../components/attacks";
import type { AttackReport, AttackState } from "../types";
import { usePoll } from "../usePoll";
import { Section } from "./Section";

const TILES = [
  { id: "impersonation", title: "Impersonation", Icon: UserX },
  { id: "fake-reviews", title: "Fake reviews", Icon: Star },
  { id: "bad-work", title: "Bad work", Icon: FileX },
  { id: "vouching", title: "Vouching", Icon: UserCheck },
];

/* The newest run, plus how many got through, so a later good result cannot hide a bad one. */
function Latest({ id, results }: { id: string; results: Record<string, AttackReport> }) {
  const runs = Object.entries(results).filter(([key]) => key.startsWith(`${id}/`));
  if (runs.length === 0) return <span className="lp-result">Not run here yet. Try it.</span>;
  const [key, report] = runs.reduce((a, b) => (b[1].finished_ms > a[1].finished_ms ? b : a));
  const through = runs.filter(([, run]) => run.result === "GOT THROUGH").length;
  return (
    <span className="lp-result">
      Latest, {key.split("/")[1]}: <Result result={report.result} />
      {through > 0 && <span>{`${through} of ${runs.length} ${runs.length === 1 ? "level" : "levels"} run got through`}</span>}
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
