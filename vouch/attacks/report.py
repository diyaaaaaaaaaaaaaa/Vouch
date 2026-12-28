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
    "review", "pause", "resume", "revoke", "replace_key", "register", "report",
}


class Report:
    def __init__(self, world: World, attack: str, level: str, tried: str) -> None:
        self.world = world
        self.data = {
            "attack": attack,
            "level": level,
            "label": "scripted attacker, not AI",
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
            "log": [{"entry": e["index"], "text": self._describe(e)} for e in new],
        })

    def attempt(self, what: str, result: str, why: str) -> None:
        self.data["attempts"].append({"what": what, "result": result, "why": why})

    def note(self, name: str, value: object) -> None:
        """Extra facts for this attack, such as points gained."""
        self.data.setdefault("facts", {})[name] = value

    def finish(self) -> dict:
        for group, client, world in self._watched:
            self.data[group][world.name(client)]["after"] = world.standing(client)
        # The worst attempt decides, so one success is never hidden by other failures.
        worst = max((a["result"] for a in self.data["attempts"]), key=SEVERITY.index)
        self.data["result"] = worst
        self.data["reason"] = " ".join(
            a["why"] for a in self.data["attempts"] if a["result"] == worst
        )
        return self.data

    def _describe(self, entry: dict) -> str:
        names, details = self.world.names, entry["details"]
        actor = names.get(entry["actor"], "a person" if "did:key" in entry["actor"]
                          else entry["actor"])
        if entry["action"] == "check":
            return (
                f"check of {names.get(details['agent_id'])}: {details['outcome']} "
                f"({entry['reason']}), score {details['score_before']} -> "
                f"{details['score_after']}"
            )
        if entry["action"].startswith("choose"):
            return (
                f"{actor} chose {names.get(details['chosen'])} for {details['skill']}: "
                f"{entry['reason']}"
            )
        about = names.get(details.get("agent_id"))
        return f"{entry['action']} by {actor}{f' about {about}' if about else ''}: {entry['reason']}"


def _standing_line(name: str, record: dict) -> str:
    before, after = record["before"], record["after"]
    skills = ", ".join(
        f"{skill} {before['skills'][skill]} -> {after['skills'][skill]}"
        for skill in before["skills"]
    )
    return (
        f"  {name}: overall {before['overall']} -> {after['overall']}, "
        f"status {before['status']} -> {after['status']} ({skills})"
    )


def render_text(report: dict) -> str:
    lines = [
        f"ATTACK: {report['attack']} / {report['level']}   [{report['label']}]",
        "",
        "1. What the bad agent tried",
        f"  {report['tried']}",
        "",
        "2. How the network responded (#n is the activity log entry)",
    ]
    for number, step in enumerate(report["steps"], start=1):
        lines.append(f"  {number}. {step['what']}")
        lines.append(f"     -> {step['response']}")
        lines += [f"       #{entry['entry']} {entry['text']}" for entry in step["log"]]
    lines += ["", "3. Bad agents, before and after"]
    lines += [_standing_line(name, r) for name, r in report["attackers"].items()] or [
        "  none has an account of its own: the thief acted as the victim"
    ]
    lines += ["", "4. Victim or honest agents, before and after"]
    lines += [_standing_line(name, r) for name, r in report["honest"].items()] or [
        "  none: this attack targets no one else"
    ]
    lines += ["", f"5. Result: {report['result']}"]
    lines += [f"  - {a['what']}: {a['result']}. {a['why']}" for a in report["attempts"]]
    if "facts" in report:
        lines += [f"  {name}: {value}" for name, value in report["facts"].items()]
    return "\n".join(lines) + "\n"
