import { get } from "../api";
import type { PageProps } from "../App";
import { Check } from "../landing/Check";
import { Closing } from "../landing/Closing";
import { FeatureTabs } from "../landing/FeatureTabs";
import { Hero } from "../landing/Hero";
import { HubBand } from "../landing/HubBand";
import { Navbar } from "../landing/Navbar";
import { numbered, renumbered } from "../landing/names";
import { Showcase } from "../landing/Showcase";
import { Steps } from "../landing/Steps";
import { Tiles } from "../landing/Tiles";
import "../landing/landing.css";
import type { Entry } from "../types";
import { usePoll } from "../usePoll";

export function Landing(props: PageProps) {
  const { agents } = props;
  const log = usePoll(() => get<{ entries: Entry[] }>("/log?after=-1"), "landing log", 5000);
  const entries = log.data?.entries;
  return (
    <div className="lp">
      <Navbar {...props} />
      <Hero agents={agents.length} />
      <FeatureTabs />
      <Steps />
      <HubBand agents={numbered(agents)} entries={entries && renumbered(entries, agents)} />
      <Showcase />
      <Tiles />
      <Check />
      <Closing />
    </div>
  );
}
