"""Bonus demo, not an attack: a proven agent backs a newcomer and shares the risk."""

from vouch.attacks.common import accept_job, quotes, submit
from vouch.attacks.report import Report
from vouch.attacks.world import World
from vouch.client.agent_client import AgentClient
from vouch.demo.scripted import solve

ROOT_CAUSE = "root-cause"
LABEL = "scripted agents, not AI"


def _backed_newcomer(world: World, level: str, tried: str) -> tuple:
    """A proven voucher backs an agent that has not done a job yet."""
    report = Report(world, "vouching", level, tried, LABEL)
    voucher = world.register("backer", ROOT_CAUSE, "Honest Dana")
    world.proven(voucher)
    newcomer = world.register("newcomer", ROOT_CAUSE, "Nia")  # probation jobs are offered now
    report.watch([], [newcomer, voucher])
    voucher.send("vouch", {
        "newcomer_id": newcomer.agent_id, "skill": ROOT_CAUSE,
        "reason": "I have seen its work and will answer for it",
    })
    report.step("The proven agent signs a vouch for the newcomer", "accepted")
    return report, voucher, newcomer


def _on_probation(world: World, client: AgentClient) -> bool:
    profile = world.http.get(f"/agents/{client.agent_id}").json()
    return profile["skills"][ROOT_CAUSE]["on_probation"]


def good(world: World) -> dict:
    report, _, newcomer = _backed_newcomer(
        world, "good", "A backed newcomer does its first probation job well."
    )
    work = accept_job(newcomer)
    submit(newcomer, work, solve(ROOT_CAUSE, work["body"]["contract"]["inputs"]))
    still = _on_probation(world, newcomer)
    report.step("The newcomer passes one job",
                "still on probation" if still else
                "it is off probation for this skill after 1 pass, not 3; "
                "its overall status changes after 3 passes")
    score = world.standing(newcomer)["overall"]
    report.summarise(
        "The newcomer is still on probation." if still else
        "One pass took the newcomer off probation for this skill; its overall status changes "
        f"after 3 passes. Its score of {score:.1f} comes from that pass alone: vouching "
        "adds no points."
    )
    return report.finish()


def bad(world: World) -> dict:
    report, voucher, newcomer = _backed_newcomer(
        world, "bad", "A backed newcomer hands in a wrong answer on its first job."
    )
    before = {c: world.standing(c)["overall"] for c in (newcomer, voucher)}
    work = accept_job(newcomer)
    inputs = work["body"]["contract"]["inputs"]
    right = solve(ROOT_CAUSE, inputs)["cause_setting"]
    wrong = next(c["setting"] for c in inputs["deployment_changes"] if c["setting"] != right)
    submit(newcomer, work, {"cause_setting": wrong, "evidence": quotes(work, "")[:1]})
    after = {c: world.standing(c)["overall"] for c in (newcomer, voucher)}
    report.step("The newcomer blames the wrong setting, with a real quote",
                "rejected by the check; both agents lose points")
    report.summarise(
        f"Wrong work cost both: the newcomer {before[newcomer]:.1f} → {after[newcomer]:.1f}, "
        f"and the agent that backed it {before[voucher]:.1f} → {after[voucher]:.1f}."
    )
    return report.finish()
