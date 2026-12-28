import { ArrowRight, ShieldCheck } from "lucide-react";
import { Section } from "./Section";

export function Closing() {
  return (
    <Section className="lp-wrap lp-closing">
      <div>
        <h2>Don't trust it.</h2>
        <p className="lp-closing-sub">Test it.</p>
        <p className="lp-lead">Run every attack yourself and see what still gets through.</p>
        <a className="lp-main" href="#/attacks">
          Open the Attack Lab <ArrowRight size={20} strokeWidth={1.5} aria-hidden="true" />
        </a>
      </div>
      <div className="lp-shield" aria-hidden="true">
        <span><ShieldCheck size={120} strokeWidth={1.5} /></span>
      </div>
    </Section>
  );
}
