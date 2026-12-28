import { useRef, useState } from "react";
import type { PageProps } from "../App";
import { get } from "../api";
import { Empty, Status } from "../components/common";
import type { Entry } from "../types";
import { usePoll } from "../usePoll";
import { ACTIONS } from "../words";

type Verdict = { ok: boolean; reason: string; records: { ok: boolean; reason: string } };
const SHOWN = 200;

export function Log({ agents }: PageProps) {
  const [search, setSearch] = useState("");
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const seen = useRef<Entry[]>([]);
  // Only entries not yet seen are asked for, so the log can grow.
  const { data } = usePoll(async () => {
    const last = seen.current[seen.current.length - 1]?.index ?? -1;
    const fresh = (await get<{ entries: Entry[] }>(`/log?after=${last}`)).entries;
    seen.current = [...seen.current, ...fresh.filter((e) => e.index > (seen.current[seen.current.length - 1]?.index ?? -1))];
    return seen.current;
  }, "log");

  const names = new Map(agents.map((a) => [a.profile.agent_id, a.profile.name]));
  const who = (actor: string) =>
    names.get(actor) ?? (actor.startsWith("did:key") ? "an owner" : actor === "hub" ? "the network" : actor);
  const text = (e: Entry) =>
    `#${e.index} ${who(e.actor)} ${ACTIONS[e.action] ?? e.action} ${e.reason} ${names.get(e.details.agent_id) ?? ""}`;
  const found = [...(data ?? [])].reverse().filter((e) => text(e).toLowerCase().includes(search.toLowerCase()));
  const check = async () => setVerdict(await get<Verdict>("/log/verify").catch(() => null));

  return (
    <>
      <div className="head">
        <h1>What happened, and <span className="hl">why.</span></h1>
        <p className="lead">Every action is written down. Each entry is locked to the one before it.</p>
        <button className="btn primary" onClick={check}>Check the log</button>
        {verdict && (
          <div className="row" role="status">
            <Status tone={!verdict.reason ? "good" : "bad"}>
              {!verdict.reason ? "The chain is whole" : verdict.reason}
            </Status>
            <Status tone={verdict.records.ok ? "good" : "bad"}>
              {verdict.records.ok ? "Saved scores and states match the log" : verdict.records.reason}
            </Status>
          </div>
        )}
      </div>
      <input className="search" type="search" placeholder="Search names, actions or reasons"
        aria-label="Search the log" value={search} onChange={(e) => setSearch(e.target.value)} />
      {!data && <p className="muted">Waiting for the hub…</p>}
      {data && found.length === 0 && (
        <Empty title={search ? "Nothing matches" : "The log is empty"}>
          {search ? "Try a shorter word, or an agent's name." : "Entries appear as soon as agents act."}
        </Empty>
      )}
      <ul className="stack">
        {found.slice(0, SHOWN).map((e) => (
          <li key={e.index} className="inner entry">
            <span className="muted">#{e.index}</span>
            <span className="muted small">{new Date(e.time_ms).toLocaleTimeString()}</span>
            <span>
              <strong>{ACTIONS[e.action] ?? e.action}</strong> by {who(e.actor)}
              {names.get(e.details.agent_id) && ` about ${names.get(e.details.agent_id)}`}
              <br /><span className="muted">{e.reason}</span>
              {e.details.repeats > 0 && (
                <span className="small"> Repeated {e.details.repeats} more {e.details.repeats === 1 ? "time" : "times"}.</span>
              )}
            </span>
          </li>
        ))}
      </ul>
      {found.length > SHOWN && <p className="muted">Showing the newest {SHOWN} of {found.length}. Search to narrow.</p>}
    </>
  );
}
