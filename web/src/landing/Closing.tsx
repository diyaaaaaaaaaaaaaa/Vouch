import { ArrowRight } from "lucide-react";
import { useRef, useState } from "react";
import { Limitations } from "./Limitations";

export function Closing() {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    opener.current?.focus();
  };
  return (
    <section id="test" tabIndex={-1} className="lp-closing">
      <div className="lp-wrap lp-grid">
        <div className="lp-content">
          <h2>Don't trust it.</h2>
          <p className="lp-closing-sub">Test it.</p>
          <p className="lp-lead">Run every attack yourself and see what still gets through.</p>
          <div className="lp-closing-actions">
            <a className="lp-button lp-amber" href="#/attacks">
              Open the Attack Lab <ArrowRight size={20} strokeWidth={1.5} aria-hidden="true" />
            </a>
            <button ref={opener} className="lp-button lp-outline" aria-haspopup="dialog" onClick={() => setOpen(true)}>
              Limitations
            </button>
          </div>
        </div>
      </div>
      {open && <Limitations onClose={close} />}
    </section>
  );
}
