import { useEffect, useState } from "react";
import { post } from "../api";
import type { PageProps } from "../App";
import { Logo } from "../components/Logo";
import { MODES } from "../words";

/* White on the blue hero, dark once the page has scrolled past it.
   The mode is always shown, and an operator can always stop everything. */
export function Navbar({ status, operator, refresh }: Omit<PageProps, "agents">) {
  const [light, setLight] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    const follow = () => setLight(scrollY > innerHeight - 70);
    follow();
    addEventListener("scroll", follow, { passive: true });
    return () => removeEventListener("scroll", follow);
  }, []);
  const toggle = async () => {
    try {
      await post(status!.stop_all ? "/control/resume-all" : "/control/stop-all");
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
    refresh();
  };
  return (
    <header className={light ? "lp-nav lp-light" : "lp-nav"}>
      <a className="lp-wordmark" href="#/"><Logo /></a>
      <div className="lp-tools">
        {status && (
          <span className="lp-mode">
            {status.view && "Saved run: "}{MODES[status.mode] ?? "mode not recorded"}
            {!status.demo && " · Read-only"}
            {status.stop_all && " · Everything is stopped"}
          </span>
        )}
        {status && operator && (
          <button className="lp-stop" onClick={toggle}>
            {status.stop_all ? "▶ Resume all" : "■ Stop all"}
          </button>
        )}
        {problem && <span role="alert" className="lp-mode">{problem}</span>}
      </div>
    </header>
  );
}
