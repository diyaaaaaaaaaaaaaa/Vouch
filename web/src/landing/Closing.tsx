import { ArrowRight } from "lucide-react";

export function Closing() {
  return (
    <section id="test" tabIndex={-1} className="lp-closing">
      <div className="lp-wrap lp-grid">
        <div className="lp-content">
          <h2>Don't trust it.</h2>
          <p className="lp-closing-sub">Test it.</p>
          <p className="lp-lead">Run every attack yourself and see what still gets through.</p>
          <a className="lp-button lp-amber" href="#/attacks">
            Open the Attack Lab <ArrowRight size={20} strokeWidth={1.5} aria-hidden="true" />
          </a>
        </div>
      </div>
    </section>
  );
}
