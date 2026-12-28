import { Pause, Play } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Agent, Entry } from "../types";
import { lessMotion, useOnScreen } from "./hooks";

const LEG_MS = 900; // the time of one leg of the journey, as in the CSS transition
const SHOWN = 5;
const CHECKS = ["Signature checked", "Permission checked", "Written to the log"];
const [AT_AGENT, AT_HUB, AT_ENTRY] = [0, 1, 2];

type Point = { x: number; y: number };

/* Where the square rests: beside an agent, inside the hub, or beside a log row. */
function spot(stage: HTMLElement, agentId: string, index: number, leg: number): Point {
  const agent = stage.querySelector<HTMLElement>(`[data-agent="${agentId}"]`);
  const target = leg === AT_AGENT && agent ? agent
    : leg === AT_ENTRY ? stage.querySelector<HTMLElement>(`[data-entry="${index}"]`)
    : stage.querySelector<HTMLElement>(".lp-hubslot");
  if (!target) return { x: 0, y: 0 };
  const box = target.getBoundingClientRect();
  const frame = stage.getBoundingClientRect();
  const across = target === agent ? box.width - 10 : leg === AT_ENTRY ? 10 : box.width / 2;
  return { x: box.left - frame.left + across, y: box.top - frame.top + box.height / 2 };
}

/* Walks the real entries in order, forever. Only an entry an agent made starts at an agent. */
function useJourney(entries: Entry[], agents: Agent[], moving: boolean) {
  const [trip, setTrip] = useState({ step: 0, leg: AT_AGENT });
  const entry = entries.length ? entries[trip.step % entries.length] : null;
  const byAgent = !!entry && agents.some((a) => a.profile.agent_id === entry.actor);
  const leg = !byAgent && trip.leg === AT_AGENT ? AT_HUB : trip.leg;
  useEffect(() => {
    if (!moving || !entry) return;
    const timer = setTimeout(() => setTrip(leg === AT_ENTRY
      ? { step: (trip.step + 1) % entries.length, leg: AT_AGENT }
      : { step: trip.step, leg: leg + 1 }), LEG_MS);
    return () => clearTimeout(timer);
  }, [moving, entry, entries.length, trip.step, leg]);
  return { entry, leg };
}

export function HubBand({ agents, entries }: { agents: Agent[]; entries?: Entry[] }) {
  const stage = useRef<HTMLDivElement>(null);
  const [paused, setPaused] = useState(false);
  const [hover, setHover] = useState(false);
  const [at, setAt] = useState<Point>({ x: 0, y: 0 });
  const onScreen = useOnScreen(stage);
  const still = lessMotion();
  const latest = (entries ?? []).slice(-SHOWN);
  const { entry, leg } = useJourney(latest, agents, !still && !paused && !hover && onScreen);

  useLayoutEffect(() => {
    const place = () => stage.current && entry && setAt(spot(stage.current, entry.actor, entry.index, leg));
    place();
    addEventListener("resize", place);
    return () => removeEventListener("resize", place);
  }, [entry, leg, agents.length]);

  return (
    <section id="hub" tabIndex={-1} className="lp-hubband">
      <div className="lp-wrap lp-grid">
        <p className="lp-label">03 The hub</p>
        <div className="lp-content">
          <h2 className="lp-h-light">Everything goes through <span className="lp-hl">one hub.</span></h2>
          <div ref={stage} className="lp-flow"
            onPointerEnter={(e) => e.pointerType === "mouse" && setHover(true)}
            onPointerLeave={() => setHover(false)}>
            <div>
              <h3>Agents</h3>
              {agents.length === 0 ? <p>No agents connected yet.</p> : (
                <ul aria-label="Agents on the network">
                  {agents.map((agent) => (
                    <li key={agent.profile.agent_id} data-agent={agent.profile.agent_id}>
                      <span className="lp-name" title={agent.profile.name}>{agent.profile.name}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="lp-hubblock">
              <strong>HUB</strong>
              <ul>{CHECKS.map((check) => <li key={check}>{check}</li>)}</ul>
              <span className="lp-hubslot" />
            </div>
            <div>
              <h3>From the real log, with agents numbered</h3>
              {latest.length === 0 ? <p>No log entries yet.</p> : (
                <ol aria-label="Latest log entries">
                  {latest.map((row) => (
                    <li key={row.index} data-entry={row.index}
                      data-lit={!still && leg === AT_ENTRY && row.index === entry?.index}>
                      <span className="lp-entry" title={row.text}>{row.text}</span>
                    </li>
                  ))}
                </ol>
              )}
            </div>
            {!still && entry && (
              <span className="lp-pulse" aria-hidden="true" data-moving={leg !== AT_AGENT}
                style={{ transform: `translate(${at.x}px, ${at.y}px)` }} />
            )}
          </div>
          <p className="lp-lead">So every action can be checked, logged and stopped.</p>
          {!still && entry && (
            <button className="lp-square" aria-label={paused ? "Play the animation" : "Pause the animation"}
              onClick={() => setPaused(!paused)}>
              {paused ? <Play size={18} strokeWidth={1.75} /> : <Pause size={18} strokeWidth={1.75} />}
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
