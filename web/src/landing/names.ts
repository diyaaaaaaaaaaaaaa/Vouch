import type { Agent, Entry } from "../types";

/* On the landing page agents are numbered in the hub's order. Dashboard pages keep names. */
export const numbered = (agents: Agent[]): Agent[] =>
  agents.map((agent, i) => ({ ...agent, profile: { ...agent.profile, name: `Agent ${i + 1}` } }));

/* The same real entries, with only the agents' names swapped for their numbers. */
export function renumbered(entries: Entry[], agents: Agent[]): Entry[] {
  if (agents.length === 0) return entries;
  const numbers = new Map(agents.map((agent, i) => [agent.profile.name, `Agent ${i + 1}`]));
  // Longest first, and whole names only: a name never matches inside another word.
  const names = [...numbers.keys()].sort((a, b) => b.length - a.length)
    .map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const whole = new RegExp(`(?<![a-z0-9-])(${names.join("|")})(?![a-z0-9-])`, "g");
  return entries.map((entry) => ({ ...entry, text: entry.text.replace(whole, (name) => numbers.get(name)!) }));
}
