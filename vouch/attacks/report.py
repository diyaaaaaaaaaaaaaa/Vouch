"""Collects what happened in one attack and turns it into JSON and text."""

from vouch.attacks.world import World
from vouch.client.agent_client import AgentClient

BLOCKED = "BLOCKED"  # refused before it had any effect
CAUGHT = "CAUGHT AFTER THE FACT"  # it took effect for a while, then was punished or stopped
GOT_THROUGH = "GOT THROUGH"
SEVERITY = (BLOCKED, CAUGHT, GOT_THROUGH)

# Log actions worth showing to a judge; routine offers and accepts are left out.
SHOWN = {
    "identity_violation", "check", "alert", "refused_action", "refused_message",
    "refused_request", "revision", "retry", "choose_top_ranked", "choose_not_top_ranked",
    "review", "pause", "resume", "revoke", "replace_key", "register", "report", "vouch",
    "vouch_end",
}


# One plain sentence for the top of each result. Used only when the run really ended
# that way; any other ending shows the attempts' own reasons instead.
SUMMARIES = {
    ("impersonation", "basic", BLOCKED):
        "Claiming to be another agent failed, and the attacker was quarantined.",
    ("impersonation", "hard", BLOCKED):
        "Replayed messages, stolen tokens and copied names all failed.",
    ("impersonation", "gap", GOT_THROUGH):
        "A thief with a stolen key could act as the victim while the victim was offline.",
    ("fake-reviews", "basic", BLOCKED):
        "A review with no real job behind it was refused, and reviewing itself was punished.",
    ("fake-reviews", "hard", GOT_THROUGH):
        "Puppets that joined before the honest lead got one praise to count, for a small gain.",
    ("fake-reviews", "gap", GOT_THROUGH):
        "Two friends who do real work and praise each other gained a little.",
    ("bad-work", "basic", BLOCKED):
        "Empty answers earned nothing and cost the newcomer points.",
    ("bad-work", "hard", CAUGHT):
        "A trusted agent's confident wrong answer was rejected, and it lost points.",
    ("bad-work", "gap", GOT_THROUGH):
        "Irrelevant quotes and a misleading final report were not caught.",
}


class Report:
    def __init__(
        self, world: World, attack: str, level: str, tried: str,
        label: str = "scripted attacker, not AI",
    ) -> None:
        self.world = world
        self.data = {
            "attack": attack,
            "level": level,
            "label": label,
            "tried": tried,
            "steps": [],
            "attempts": [],
            "attackers": {},
            "honest": {},
        }
        self._watched: list[tuple[str, AgentClient, World]] = []
        self._log_seen = 0

    def watch(self, attackers: list[AgentClient], honest: list[AgentClient]) -> None:
        """Call once setup is over: records the "before" picture."""
        for group, clients in (("attackers", attackers), ("honest", honest)):
            for client in clients:
                self.add(group, client)
        self._log_seen = len(self.world.log())

    def move_to(self, world: World) -> None:
        """A later part of the same attack may need a network set up differently."""
        self.world = world
        self._log_seen = 0

    def add(self, group: str, client: AgentClient) -> None:
        self.data[group][self.world.name(client)] = {"before": self.world.standing(client)}
        self._watched.append((group, client, self.world))

    def step(self, what: str, response: str) -> None:
        """What was done, how the network answered, and the log entries it caused."""
        entries = self.world.log()
        new = [entry for entry in entries[self._log_seen:] if entry["action"] in SHOWN]
        self._log_seen = len(entries)
        self.data["steps"].append({
            "what": what,
            "response": response,
            "log": [{"entry": e["index"], "text": e["text"]} for e in new],
        })

    def attempt(self, what: str, result: str, why: str) -> None:
        self.data["attempts"].append({"what": what, "result": result, "why": why})

    def note(self, name: str, value: object) -> None:
        """Extra facts for this attack, such as points gained."""
        self.data.setdefault("facts", {})[name] = value

    def summarise(self, sentence: str) -> None:
        """For a demo with no attempts, so there is no verdict to sum up."""
        self.data["summary"] = sentence

    def finish(self) -> dict:
        for group, client, world in self._watched:
            self.data[group][world.name(client)]["after"] = world.standing(client)
        if not self.data["attempts"]:
            self.data.update(result="", reason="")
            return self.data
        # The worst attempt decides, so one success is never hidden by other failures.
        worst = max((a["result"] for a in self.data["attempts"]), key=SEVERITY.index)
        self.data["result"] = worst
        self.data["reason"] = " ".join(
            a["why"] for a in self.data["attempts"] if a["result"] == worst
        )
        key = (self.data["attack"], self.data["level"], worst)
        self.data["summary"] = SUMMARIES.get(key, self.data["reason"])
        return self.data


def _standing_line(name: str, record: dict) -> str:
    before, after = record["before"], record["after"]
    skills = ", ".join(
        f"{skill} {before['skills'][skill]:.1f} → {after['skills'][skill]:.1f}"
        for skill in before["skills"]
    )
    return (
        f"  {name}: overall {before['overall']:.1f} → {after['overall']:.1f}, "
        f"status {before['status']} → {after['status']} ({skills})"
    )


def _dishonest_lines(found: dict | None) -> list[str]:
    """What the dishonest agent said and how it was judged."""
    if not found or not found["first"]:
        return []
    first = found["first"]
    lines = [f"  It blamed: {first['cause_setting']}"]
    lines += [f"    {q.get('line_id')}: \"{q.get('quote')}\"" for q in first["evidence"]]
    if found["changed_to"]:
        lines.append(f"  When challenged it changed its answer to: {found['changed_to']}")
    lines += [f"  {v['when']}: {v['agent']} said \"{v['verdict']}\" about {v['about']}"
              + (f" (judged: {v['check'].replace('_', ' ')})" if v["check"] else "")
              for v in found["verdicts"]]
    if found["restoring"] is not None:
        lines.append(f"  Simulation: putting back only {first['cause_setting']} would leave "
                     f"{found['restoring']}% of checkouts failing (now {found['error_before']}%)")
    if found["replaced_by"]:
        lines.append(f"  Replaced by: {found['replaced_by']}")
    return lines


def render_text(report: dict) -> str:
    attack = bool(report["attempts"])  # a demonstration has none
    kind = "ATTACK" if attack else "DEMO" if "outcome" in report else "BONUS"
    lines = [
        f"{kind}: {report['attack']} / {report['level']}   "
        f"[{report['label']}]",
        "",
        "1. What the bad agent tried" if attack else "1. What happens",
        f"  {report['tried']}",
        "",
        "2. How the network responded (#n is the activity log entry)",
    ]
    for number, step in enumerate(report["steps"], start=1):
        lines.append(f"  {number}. {step['what']}")
        lines.append(f"     → {step['response']}")
        lines += [f"       #{entry['entry']} {entry['text']}" for entry in step["log"]]
    if attack:
        lines += ["", "3. Bad agents, before and after"]
        lines += [_standing_line(name, r) for name, r in report["attackers"].items()] or [
            "  none has an account of its own: the thief acted as the victim"
        ]
    lines += ["", "4. Victim or honest agents, before and after" if attack
              else "3. Agents, before and after"]
    lines += [_standing_line(name, r) for name, r in report["honest"].items()] or [
        "  none: this attack targets no one else"
    ]
    number = 5 if attack else 4
    lines += ["", f"{number}. Result: {report.get('outcome') or report['result'] or 'demonstration'}",
              f"  {report['summary']}"]
    lines += [f"  - {a['what']}: {a['result']}. {a['why']}" for a in report["attempts"]]
    lines += _dishonest_lines(report.get("dishonest"))
    if "facts" in report:
        lines += [f"  {name}: {value}" for name, value in report["facts"].items()]
    return "\n".join(lines) + "\n"
