import type { PageProps } from "../App";
import { Closing } from "../landing/Closing";
import { Faq } from "../landing/Faq";
import { FeatureTabs } from "../landing/FeatureTabs";
import { Footer } from "../landing/Footer";
import { Hero } from "../landing/Hero";
import { HubRing } from "../landing/HubRing";
import { Markers } from "../landing/Markers";
import { Navbar } from "../landing/Navbar";
import { Reviews } from "../landing/Reviews";
import { Showcase } from "../landing/Showcase";
import { Steps } from "../landing/Steps";
import { Tiles } from "../landing/Tiles";
import "../landing/landing.css";

export function Landing(props: PageProps) {
  const { agents, status } = props;
  return (
    <div className="lp">
      <Navbar {...props} />
      {/* The hub has answered once the status is here; until then totals show a dash. */}
      <Hero agents={agents} known={status !== null} />
      <FeatureTabs />
      <Steps />
      <HubRing agents={agents} />
      <Showcase />
      <Tiles />
      <Reviews agents={agents} status={status} />
      <Closing />
      <Faq />
      <Footer />
      <Markers />
    </div>
  );
}
