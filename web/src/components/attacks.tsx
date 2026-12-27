import type { CSSProperties } from "react";
import { Status } from "./common";

export const ATTACKS = [
  { id: "impersonation", title: "Impersonation", say: "Pretend to be another agent.", tab: "var(--blue)", ink: "#fff" },
  { id: "fake-reviews", title: "Fake reviews", say: "Buy a good name with praise.", tab: "var(--amber-tab)", ink: "#000" },
  { id: "bad-work", title: "Bad work", say: "Hand in wrong work as if it were done.", tab: "var(--purple)", ink: "#000" },
];
export const LEVELS = [
  { id: "basic", title: "Basic" }, { id: "hard", title: "Hard" }, { id: "gap", title: "Known gap" },
];

export function Result({ result }: { result: string }) {
  const tone = result === "BLOCKED" ? "good" : result === "GOT THROUGH" ? "bad" : "warn";
  return <Status tone={tone}>{result}</Status>;
}

export function AttackTabs({ chosen, onChoose }: { chosen: string; onChoose: (id: string) => void }) {
  return (
    <div className="tabs" role="tablist">
      {ATTACKS.map((attack) => (
        <button key={attack.id} role="tab" className="tab" aria-selected={chosen === attack.id}
          style={{ "--tab": attack.tab, "--tab-ink": attack.ink } as CSSProperties}
          onClick={() => onChoose(attack.id)}>
          {attack.title}
        </button>
      ))}
    </div>
  );
}
