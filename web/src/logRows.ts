/* One log entry as short words for the table. The full sentence stays the source of truth. */
import type { Agent, Entry } from "./types";
import { MODES, one, OUTCOMES } from "./words";

export type Cells = { who: string; action: string; about: string; result: string };

/* Actions an owner takes. An owner has no name on this page. */
const BY_OWNERS = ["register", "replace_key", "test_owner_created", "pause", "resume", "revoke"];

type Details = Record<string, any>;
type Ctx = { name: (id: string) => string; task: string; reason: string; actor: string };
type Row = (d: Details, ctx: Ctx) => Partial<Cells>;

const short = (text: string) => {
  const first = text.split(/[;:]/)[0];
  const cut = first.length > 48 ? `${first.slice(0, 47).trimEnd()}…` : first;
  return cut.charAt(0).toUpperCase() + cut.slice(1);
};
const change = (d: Details) => `${one(d.score_before)} → ${one(d.score_after)}`;
const onTask = (action: string): Row => (_d, ctx) => ({ action, about: ctx.task });
const onAgent = (action: string): Row => (d, ctx) => ({ action, about: ctx.name(d.agent_id) });
/* The one refused is what the row is about; the network did the refusing. */
const refused: Row = (_d, ctx) => ({
  who: "Network", action: "Refused", about: ctx.actor === "hub" ? "" : ctx.name(ctx.actor),
  result: short(ctx.reason),
});
const chose: Row = (d, ctx) => ({
  action: d.skill === "log-triage" ? "Picked lead" : "Hired", about: ctx.name(d.chosen),
});

function state(set: Details): string {
  const said = [];
  if (set.revoked_by) said.push("Revoked");
  if ("paused_by" in set) said.push(set.paused_by ? "Paused" : "Not paused");
  if ("quarantined" in set) said.push(set.quarantined ? "Quarantined" : "Out of quarantine");
  return said.join(", ");
}

const ROWS: Record<string, Row> = {
  session_open: () => ({ action: "Signed in" }),
  stop_all: () => ({ action: "Stopped all" }),
  resume_all: () => ({ action: "Resumed all" }),
  run_attack: () => ({ action: "Ran a test" }), // the entry does not say which
  test_owner_created: () => ({ action: "Added owner" }),
  allow_owner: () => ({ action: "Allowed owner" }),
  replace_key: (d, ctx) => ({ action: "Replaced key", about: ctx.name(d.new) }),
  release: onAgent("Released agent"),
  pause: onAgent("Paused"),
  resume: onAgent("Resumed"),
  revoke: onAgent("Revoked key"),
  register: onAgent("Registered agent"),
  offer: onAgent("Offered job"),
  hire: onAgent("Reserved job"),
  choose_top_ranked: chose,
  choose_not_top_ranked: chose,
  accept: onTask("Accepted job"),
  decline: onTask("Declined job"),
  submit: onTask("Handed in work"),
  retry: onTask("Gave retry"),
  revision: onTask("Asked revision"),
  job_removed: onTask("Removed job"),
  report: onTask("Wrote report"),
  approved: onTask("Approved report"),
  rejected: onTask("Rejected report"),
  ai_limit: onTask("Got more time"),
  continue_task: onTask("Continued task"),
  check: (d, ctx) => ({
    action: "Work checked", about: ctx.name(d.agent_id),
    result: `${OUTCOMES[d.outcome]}, ${change(d)}`,
  }),
  review: (d, ctx) => ({
    action: "Gave review", about: ctx.name(d.review[2]),
    result: `${d.review[4] > 0 ? "+" : ""}${d.review[4]}`,
  }),
  vouch: onAgent("Vouched"),
  vouch_end: (d, ctx) => ({
    action: "Ended vouch", about: ctx.name(d.agent_id),
    result: d.state === "penalised" ? `Penalty, ${change(d)}` : "No cost",
  }),
  set_mode: (_d, ctx) => ({
    action: "Set mode", result: MODES[ctx.reason.replace("new tasks are ", "")] ?? "",
  }),
  alert: (d, ctx) => ({ action: "Alerted person", about: d.agent_id ? ctx.name(d.agent_id) : "" }),
  identity_violation: (d, ctx) => ({
    action: "Caught identity abuse", about: ctx.name(d.agent_id), result: "Quarantined",
  }),
  agent_state: (d, ctx) => ({
    action: "Changed status", about: ctx.name(d.agent_id), result: state(d.set),
  }),
  refused_request: refused,
  refused_message: refused,
  refused_action: refused,
};

/* Null for an action this page does not know: it then shows the sentence itself. */
export function cells(entry: Entry, agents: Agent[]): Cells | null {
  const row = ROWS[entry.action];
  if (!row) return null;
  const name = (id: string) => {
    const agent = agents.find((a) => a.profile.agent_id === id);
    if (agent) return agent.profile.name;
    if (id === "hub") return "Network";
    if (id === "operator") return "A person";
    return id === entry.actor && BY_OWNERS.includes(entry.action) ? "An owner" : "An agent";
  };
  // The hub's sentence names the task before it quotes anybody.
  const task = entry.text.match(/\bthe ((?:probation )?[a-z]+(?: [a-z]+)?) incident\b/)?.[1];
  const ctx = { name, task: task ? `${task} incident` : "", reason: entry.reason, actor: entry.actor };
  try {
    return { who: name(entry.actor), action: "", about: "", result: "", ...row(entry.details, ctx) };
  } catch {
    return null; // an entry without the expected details is shown as its sentence
  }
}

export type Group = { key: number; cells: Cells | null; times: number; entries: Entry[] };

/* Joins identical entries that follow each other. A repeat count is part of the total. */
export function group(entries: Entry[], agents: Agent[]): Group[] {
  const groups: (Group & { same: string })[] = [];
  for (const entry of entries) {
    const found = cells(entry, agents);
    const same = JSON.stringify([found, entry.text.replace(/ Repeated \d+ more times?\./, "")]);
    const times = 1 + (entry.details.repeats ?? 0);
    const last = groups[groups.length - 1];
    if (last?.same === same) {
      last.times += times;
      last.entries.push(entry);
      last.key = entry.index; // the oldest, so an open row stays open as new ones arrive
    } else {
      groups.push({ same, key: entry.index, cells: found, times, entries: [entry] });
    }
  }
  return groups;
}
