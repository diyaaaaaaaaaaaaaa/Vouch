import { useRef, useState } from "react";
import { TESTED } from "../components/attacks";
import { Limitations } from "./Limitations";
import { Outside } from "./Outside";

const RUNS = Object.values(TESTED).flatMap((levels) => Object.values(levels));
const THROUGH = RUNS.filter((result) => result === "GOT THROUGH").length;

export function Closing() {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    opener.current?.focus();
  };
  return (
    <section id="test" tabIndex={-1} className="lp-screen">
      <h2>Don't trust it.<br /><em>Test it.</em></h2>
      <div>
        <p className="lp-count">{THROUGH} of our {RUNS.length} attack runs get through. We show them.</p>
        <div className="lp-btns">
          <a className="lp-btn" href="#/attacks">Try to cheat it <span aria-hidden="true">→</span></a>
          <button ref={opener} className="lp-btn lp-white" aria-haspopup="dialog" onClick={() => setOpen(true)}>
            Limitations
          </button>
        </div>
        <footer className="lp-foot">
          <span>Built for the Dumroo Hackathon 2026. An independent entry, not an official Dumroo product.</span>
          <span><Outside /></span>
        </footer>
      </div>
      {open && <Limitations onClose={close} />}
    </section>
  );
}
