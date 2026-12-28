import type { PageProps } from "../App";
import { Closing } from "../landing/Closing";
import { Faq } from "../landing/Faq";
import { FeatureTabs } from "../landing/FeatureTabs";
import { Footer } from "../landing/Footer";
import { Hero } from "../landing/Hero";
import { useHidden } from "../landing/hooks";
import { Navbar } from "../landing/Navbar";
import { Orbit } from "../landing/Orbit";
import { Reviews } from "../landing/Reviews";
import { Showcase } from "../landing/Showcase";
import { Steps } from "../landing/Steps";
import { Tiles } from "../landing/Tiles";
import "../landing/landing.css";

export function Landing(props: PageProps) {
  const hidden = useHidden();
  const { agents, status } = props;
  return (
    <div className={hidden ? "lp lp-paused" : "lp"}>
      <Navbar {...props} />
      {/* The hub has answered once the status is here; until then totals show a dash. */}
      <Hero agents={agents} known={status !== null} />
      <FeatureTabs />
      <Orbit agents={agents} />
      <Showcase />
      <Tiles />
      <Steps />
      <Reviews agents={agents} status={status} />
      <Closing />
      <Faq />
      <Footer />
    </div>
  );
}
