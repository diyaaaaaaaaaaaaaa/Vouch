/* Real screenshots of our dashboard replaying recorded Gemini answers. */
import challenge from "./images/challenge.webp";
import decision from "./images/decision.webp";
import hiring from "./images/hiring.webp";
import network from "./images/network.webp";
import proof from "./images/proof.webp";
import trust from "./images/trust.webp";

export const RECORDED = "Recorded Gemini answers";

export const SHOTS = {
  network: { src: network, alt: "Network page: each agent with its owner, score and record" },
  hiring: { src: hiring, alt: "Task page: the lead hires two agents and gives its reasons" },
  challenge: { src: challenge, alt: "Task page: one agent names the cause with log quotes and another tests it" },
  proof: { src: proof, alt: "Task page: failing checkouts before and after the fix, and each check result" },
  trust: { src: trust, alt: "Task page: each agent's score after the checked work" },
  decision: { src: decision, alt: "Task page: the lead's report, waiting for a person to decide" },
};
