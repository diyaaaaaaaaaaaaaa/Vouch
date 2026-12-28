import { get } from "../api";
import type { PageProps } from "../App";
import { Closing } from "../landing/Closing";
import { FeatureTabs } from "../landing/FeatureTabs";
import { Footer } from "../landing/Footer";
import { Hero } from "../landing/Hero";
import { HubBand } from "../landing/HubBand";
import { Markers } from "../landing/Markers";
import { Navbar } from "../landing/Navbar";
import { Reviews } from "../landing/Reviews";
import { Showcase } from "../landing/Showcase";
import { Steps } from "../landing/Steps";
import { Tiles } from "../landing/Tiles";
import "../landing/landing.css";
import type { Entry } from "../types";
import { usePoll } from "../usePoll";

export function Landing(props: PageProps) {
  const { agents, status } = props;
  const log = usePoll(() => get<{ entries: Entry[] }>("/log?after=-1"), "landing log", 5000);
  const entries = log.data?.entries;
  return (
    <div className="lp">
      <Navbar {...props} />
      {/* The hub has answered once the status is here; until then totals show a dash. */}
      <Hero agents={agents} known={status !== null} entries={entries} />
      <FeatureTabs />
      <Steps />
      <HubBand agents={agents} entries={entries} />
      <Showcase />
      <Tiles />
      <Reviews agents={agents} status={status} />
      <Closing />
      <Footer />
      <Markers />
    </div>
  );
}
