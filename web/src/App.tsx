import { useEffect, useReducer, useState } from "react";
import { get, isOperator } from "./api";
import { HubDown } from "./components/common";
import { Nav } from "./components/Nav";
import { AttackLab } from "./pages/AttackLab";
import { Landing } from "./pages/Landing";
import { Log } from "./pages/Log";
import { Network } from "./pages/Network";
import { TaskPage } from "./pages/Task";
import type { Agent, Status } from "./types";
import { usePoll } from "./usePoll";

export type PageProps = {
  status: Status | null; agents: Agent[]; operator: boolean;
  refresh: () => void; // after entering or leaving as operator
};

const PAGES: Record<string, (props: PageProps) => React.ReactNode> = {
  network: Network, task: TaskPage, attacks: AttackLab, log: Log,
};

const currentPage = () => location.hash.replace("#/", "");

export function App() {
  const [page, setPage] = useState(currentPage);
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    const follow = () => { setPage(currentPage()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);

  const status = usePoll(() => get<Status>("/status"), "status");
  const agents = usePoll(() => get<{ agents: Agent[] }>("/agents"), "agents");
  const Page = PAGES[page];
  const props = { status: status.data, agents: agents.data?.agents ?? [], operator: isOperator(), refresh: redraw };

  return (
    <>
      {page in PAGES && <Nav page={page} {...props} />} {/* the landing page has its own */}
      {status.down && <div className="wrap" style={{ paddingTop: 16 }}><HubDown /></div>}
      <main>
        {Page ? <div className="wrap page"><Page {...props} /></div> : <Landing {...props} />}
      </main>
    </>
  );
}
