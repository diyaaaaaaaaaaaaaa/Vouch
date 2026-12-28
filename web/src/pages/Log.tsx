import { Fragment, useRef, useState } from "react";
import type { PageProps } from "../App";
import { get } from "../api";
import { Empty, Status } from "../components/common";
import { Group, group } from "../logRows";
import type { Entry } from "../types";
import { usePoll } from "../usePoll";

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

  const found = [...(data ?? [])].reverse()
    .filter((e) => `#${e.index} ${e.text}`.toLowerCase().includes(search.toLowerCase()));
  const groups = group(found, agents);
  const check = async () => setVerdict(await get<Verdict>("/log/verify").catch(() => null));

  return (
    <>
      <div className="head">
        <h1>What happened, and <span className="hl">why.</span></h1>
        <p className="lead">Everything agents and people did, newest first.</p>
        <button className="btn primary" onClick={check}>Check the log</button>
        {verdict && (
          <div className="row" role="status">
            <Status tone={!verdict.reason ? "good" : "bad"}>
              {!verdict.reason ? "No entries were changed" : verdict.reason}
            </Status>
            <Status tone={verdict.records.ok ? "good" : "bad"}>
              {verdict.records.ok ? "Scores match the log" : verdict.records.reason}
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
      {found.length > 0 && <Table groups={groups.slice(0, SHOWN)} />}
      {groups.length > SHOWN && <p className="muted">Showing the newest {SHOWN} rows. Search to narrow.</p>}
    </>
  );
}

const time = (entry: Entry) => new Date(entry.time_ms).toLocaleTimeString();

function Table({ groups }: { groups: Group[] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <table className="log">
      <thead><tr><th>Time</th><th>Who</th><th>Action</th><th>About</th><th>Result</th></tr></thead>
      <tbody>
        {groups.map(({ key, cells, times, entries }) => (
          <Fragment key={key}>
            {/* The button inside is for the keyboard; its click reaches the row. */}
            <tr onClick={() => setOpen(open === key ? null : key)}>
              <td className="when">{time(entries[0])}</td>
              {cells ? (
                <>
                  <td data-label="Who">{cells.who}</td>
                  <td>
                    <button className="btn link" aria-expanded={open === key}>{cells.action}</button>
                    {times > 1 && ` ×${times}`}
                  </td>
                  <td data-label="About">{cells.about}</td>
                  <td data-label="Result">{cells.result}</td>
                </>
              ) : (
                <td colSpan={4}>
                  <button className="btn link" aria-expanded={open === key}>{entries[0].text}</button>
                  {times > 1 && ` ×${times}`}
                </td>
              )}
            </tr>
            {open === key && (
              <tr className="more">
                <td colSpan={5}>
                  {entries.map((e) => <p key={e.index}>#{e.index} {e.text}</p>)}
                </td>
              </tr>
            )}
          </Fragment>
        ))}
      </tbody>
    </table>
  );
}
