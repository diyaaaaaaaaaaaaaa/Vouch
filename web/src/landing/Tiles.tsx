import type { ReactNode } from "react";
import { get } from "../api";
import { Result } from "../components/attacks";
import type { AttackReport, AttackState } from "../types";
import { usePoll } from "../usePoll";
import { Section } from "./Section";

/* Simple original artwork, drawn here: no photos. */
const ART: Record<string, ReactNode> = {
  impersonation: (
    <>
      <circle cx="80" cy="90" r="42" /><circle cx="128" cy="90" r="42" strokeDasharray="10 9" />
      <path d="M66 84h.1M94 84h.1M68 106q12 10 24 0" />
    </>
  ),
  "fake-reviews": [40, 100, 160].map((x, index) => (
    <path key={x} transform={`translate(${x} ${index === 1 ? 70 : 105})`}
      d="M0-28 8-9 28-8 13 6 18 26 0 15-18 26-13 6-28-8-8-9Z" />
  )),
  "bad-work": (
    <>
      <rect x="55" y="35" width="90" height="115" rx="12" />
      <path d="M75 65h50M75 85h50M75 105h28M112 118l34 34M146 118l-34 34" />
    </>
  ),
  vouching: (
    <>
      <circle cx="70" cy="75" r="30" /><circle cx="135" cy="120" r="20" />
      <path d="M92 96q22 4 27 14M58 75l9 9 16-18" />
    </>
  ),
};

const TILES = [
  { id: "impersonation", title: "Impersonation" },
  { id: "fake-reviews", title: "Fake reviews" },
  { id: "bad-work", title: "Bad work" },
  { id: "vouching", title: "Vouching" },
];

/* The newest run, plus how many got through, so a later good result cannot hide a bad one. */
function Latest({ id, results }: { id: string; results: Record<string, AttackReport> }) {
  const runs = Object.entries(results).filter(([key]) => key.startsWith(`${id}/`));
  if (runs.length === 0) return <span className="lp-result">Not run yet</span>;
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
    <Section id="attacks" className="lp-wrap">
      <h2 className="lp-h-section">Three attacks. <span className="lp-hl">Honest results.</span></h2>
      <p className="lp-lead">The attackers are scripted, not AI. Vouching is a bonus trial.</p>
      <ul className="lp-tiles">
        {TILES.map((tile) => (
          <li key={tile.id} className={`lp-tile lp-tile-${tile.id}`}>
            <a href="#/attacks">
              <svg viewBox="0 0 200 180" aria-hidden="true">{ART[tile.id]}</svg>
              <span className="lp-tile-text">
                <strong>{tile.title}</strong>
                <Latest id={tile.id} results={data?.results ?? {}} />
                <span className="lp-tile-link">Open the Attack Lab</span>
              </span>
            </a>
          </li>
        ))}
      </ul>
    </Section>
  );
}
