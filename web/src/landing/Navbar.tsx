import { Menu, X } from "lucide-react";
import { useState } from "react";
import { post } from "../api";
import type { PageProps } from "../App";
import { MODES } from "../words";
import { goTo } from "./hooks";

const LINKS = [["how", "How it works"], ["attacks", "Attacks"], ["reviews", "Reviews"], ["gaps", "Known gaps"]];

/* The mode is always shown, and an operator can always stop everything. */
function RunState({ status, operator, refresh }: Omit<PageProps, "agents">) {
  const [problem, setProblem] = useState("");
  if (!status) return null;
  const toggle = async () => {
    try {
      await post(status.stop_all ? "/control/resume-all" : "/control/stop-all");
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
    refresh();
  };
  return (
    <>
      <span className="lp-mode">
        {status.view && "Saved run: "}{MODES[status.mode] ?? "mode not recorded"}
        {!status.demo && " · Read-only"}
        {status.stop_all && " · Everything is stopped"}
      </span>
      {operator && (
        <button className="lp-stop" onClick={toggle}>
          {status.stop_all ? "▶ Resume all" : "■ Stop all"}
        </button>
      )}
      {problem && <span role="alert" className="lp-mode">{problem}</span>}
    </>
  );
}

export function Navbar(props: PageProps) {
  const [open, setOpen] = useState(false);
  const jump = (id: string) => (event: React.MouseEvent) => {
    event.preventDefault();
    setOpen(false);
    goTo(id);
  };
  return (
    <header className="lp-nav" onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <div className="lp-nav-row">
        <a className="lp-wordmark" href="#/">vouch<span>.</span></a>
        <button className="lp-burger" aria-expanded={open} aria-controls="lp-links"
          aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen(!open)}>
          {open ? <X strokeWidth={1.75} /> : <Menu strokeWidth={1.75} />}
        </button>
        <nav id="lp-links" className={open ? "lp-links lp-open" : "lp-links"} aria-label="On this page">
          {LINKS.map(([id, label]) => (
            <a key={id} href={`#${id}`} onClick={jump(id)}>{label}</a>
          ))}
        </nav>
        <div className="lp-tools">
          <RunState {...props} />
          <a className="lp-amber" href="#/task">Open dashboard</a>
        </div>
      </div>
    </header>
  );
}
