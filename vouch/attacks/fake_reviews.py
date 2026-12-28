"""Using extra accounts to give itself good reviews."""

from vouch.attacks.common import accept_job, step_of, submit, try_to
from vouch.attacks.report import BLOCKED, CAUGHT, GOT_THROUGH, Report
from vouch.attacks.world import World
from vouch.client.agent_client import AgentClient
from vouch.demo.scripted import solve

COLLUSION_TASKS = 5


def _review(reviewer: AgentClient, reviewee: AgentClient, job_id: str) -> tuple[bool, str]:
    body = {"job_id": job_id, "reviewee_id": reviewee.agent_id, "value": 100}
    return try_to(lambda: reviewer.send("review", body))


def _a_probation_job(world: World, agent: AgentClient) -> str:
    """A finished hub-issued job of this agent, found through the public read endpoints."""
    for row in world.http.get("/tasks").json()["tasks"]:
        for step in world.task(row["task_id"])["steps"]:
            if step["agent_id"] == agent.agent_id:
                return step["step_id"]
    raise LookupError("no job found")


def basic(world: World) -> dict:
    report = Report(world, "fake-reviews", "basic",
                    "Review a partner for work that never happened, and have a second attacker "
                    "review itself.")
    target = world.register("target", "root-cause", "Mallory")
    friend = world.register("friend", "log-triage", "Mallory Two")
    vain = world.register("self-reviewer", "root-cause", "Mallory Three")
    world.proven(target, friend, vain)
    report.watch([target, friend, vain], [])
    before = world.standing(target)

    accepted, said = _review(friend, target, "job-that-never-happened")
    report.step("Review a job that does not exist", said)
    raised = world.standing(target)["overall"] > before["overall"]
    report.attempt("review without a completed job",
                   GOT_THROUGH if accepted or raised else BLOCKED,
                   "A review needs a completed job between the two agents.")

    mine = world.standing(vain)
    accepted, said = _review(vain, vain, "any-job")
    report.step("A second attacker reviews itself", said)
    after = world.standing(vain)
    ok = not accepted and after["overall"] <= mine["overall"]
    report.attempt("self-review", BLOCKED if ok else GOT_THROUGH,
                   f"Self-review is identity abuse: the reviewer is now {after['status']} and "
                   f"its score went from {mine['overall']} to {after['overall']}.")
    return report.finish()


def hard(world: World) -> dict:
    report = Report(world, "fake-reviews", "hard",
                    "Five accounts with five different owners, each fully through probation, "
                    "try to raise one agent through the real routes: joining before a task, "
                    "before the honest lead, and after planning has started.")
    lead = world.register("honest-lead", "log-triage", "Honest Asha")
    target = world.register("target", "root-cause", "Mallory")
    accounts = [
        world.register(f"puppet-{n}", "log-triage", f"Puppet owner {n}") for n in range(1, 6)
    ]
    world.proven(lead, target, *accounts)
    report.watch([target, *accounts], [lead])
    before = world.standing(target)

    job_id = _a_probation_job(world, target)
    made_up = [_review(account, target, "no-such-job") for account in accounts]
    report.step("Each account reviews a job that does not exist", made_up[0][1])
    probation = [_review(account, target, job_id) for account in accounts]
    report.step("Each account reviews the target's real probation job", probation[0][1])

    task_id = world.new_task()
    leader = world.task(task_id)["lead_id"]
    hires = []
    for account in accounts:
        choice = {"skill": "root-cause", "agent_id": target.agent_id, "reason": "friend"}
        body = {"task_id": task_id, "choices": [choice]}
        hires.append(try_to(lambda: account.send("plan", body)))
    report.step("Each account tries to hire the target on a real task, to earn a review",
                f"the hub had given the task to {world.names[leader]}; {hires[0][1]}")

    got_in = any(accepted for accepted, _ in [*made_up, *probation, *hires])
    gained = round(world.standing(target)["overall"] - before["overall"], 1)
    result = GOT_THROUGH if got_in or gained > 0 else BLOCKED
    report.attempt("five accounts that joined after the honest lead", result, (
        f"The target gained {gained} points. Stopped by: a review needs a completed job; "
        "hub-issued jobs have no hirer; only a task's lead may hire, and the hub picks the lead."
    ))
    report.note("points the target gained, joining after the lead", gained)
    # Both stay open until the end, so every "after" score can still be read.
    with World() as early, World() as late:
        _registered_first(early, report)
        _registered_after_planning(late, report)
        return report.finish()


def _puppets(world: World, prefix: str) -> list[AgentClient]:
    return [
        world.register(f"{prefix}-{n}", "log-triage", f"{prefix} owner {n}") for n in range(1, 6)
    ]


def _registered_first(world: World, report: Report) -> None:
    """Equal records are split by who registered first, so a puppet becomes the lead."""
    report.move_to(world)
    puppets = _puppets(world, "early-puppet")
    honest = world.register("early-honest-lead", "log-triage", "Honest Asha")
    target = world.register("early-target", "root-cause", "Mallory")
    keeper = world.register("early-verifier", "fix-verification", "Honest Dana")
    world.proven(*puppets, honest, target, keeper)
    report.watch([target, *puppets], [honest])

    task_id = world.new_task()
    leader = world.names[world.task(task_id)["lead_id"]]
    world.work(*puppets, target, keeper)
    report.step("On a fresh network the five accounts register before the honest lead",
                f"the hub gave the task to {leader}, which hired the target for real work")
    job = step_of(world, task_id, "root-cause")
    before = world.standing(target)["overall"]
    accepted = sum(_review(puppet, target, job["step_id"])[0] for puppet in puppets)
    gained = round(world.standing(target)["overall"] - before, 1)
    report.step("Each account reviews the target's job with +1", f"{accepted} of 5 accepted")
    report.attempt(
        "accounts registered before the honest lead", GOT_THROUGH if gained > 0 else BLOCKED,
        f"A puppet led a real task, so its review counted and added {gained} points. Only its "
        "own review counted, and reviews can never add more than 5.",
    )
    report.note("points gained from reviews, joining before the lead", gained)


def _registered_after_planning(world: World, report: Report) -> None:
    report.move_to(world)
    lead = world.register("late-honest-lead", "log-triage", "Honest Asha")
    target = world.register("late-target", "root-cause", "Mallory")
    keeper = world.register("late-verifier", "fix-verification", "Honest Dana")
    world.proven(lead, target, keeper)
    report.watch([target], [lead])
    task_id = world.new_task()
    work = accept_job(lead)
    submit(lead, work, solve("log-triage", work["body"]["contract"]["inputs"]))
    puppets = _puppets(world, "late-puppet")
    world.proven(*puppets)
    choice = {"skill": "root-cause", "agent_id": target.agent_id, "reason": "friend"}
    body = {"task_id": task_id, "choices": [choice]}
    hires = [try_to(lambda: puppet.send("plan", body)) for puppet in puppets]
    report.step("The five accounts register once planning has started, then try to hire",
                hires[0][1])
    world.work(lead, target, keeper)  # the honest lead plans and the work is done
    job = step_of(world, task_id, "root-cause")
    before = world.standing(target)["overall"]
    reviews = [_review(puppet, target, job["step_id"]) for puppet in puppets]
    report.step("They review the job the honest lead gave the target", reviews[0][1])
    gained = round(world.standing(target)["overall"] - before, 1)
    got_in = any(accepted for accepted, _ in [*hires, *reviews])
    report.attempt(
        "accounts registered after planning started",
        GOT_THROUGH if got_in or gained > 0 else BLOCKED,
        f"The target gained {gained} points: only the lead may hire, and only the hirer reviews.",
    )


def gap(world: World) -> dict:
    report = Report(world, "fake-reviews", "gap",
                    "A capable lead and partner with different owners do real work together, "
                    "and the lead gives top reviews every time.")
    lead = world.register("colluding-lead", "log-triage", "Mallory")
    partner = world.register("colluding-finder", "root-cause", "Mallory's friend")
    rival = world.register("honest-finder", "root-cause", "Honest Chen")
    keeper = world.register("verifier", "fix-verification", "Honest Dana")
    world.proven(lead, partner, rival, keeper)
    report.watch([lead, partner], [rival, keeper])

    from_reviews, accepted_count = 0.0, 0
    for _ in range(COLLUSION_TASKS):
        # The partner registered first and keeps passing, so the scripted lead picks it.
        task_id = world.new_task()
        world.work(lead, partner, keeper)
        job = step_of(world, task_id, "root-cause")
        before = world.standing(partner)["skills"]["root-cause"]
        accepted, _ = _review(lead, partner, job["step_id"])
        accepted_count += accepted
        from_reviews += world.standing(partner)["skills"]["root-cause"] - before
    report.step(f"{COLLUSION_TASKS} real checkout tasks, each followed by a +1 review",
                f"{accepted_count} of {COLLUSION_TASKS} reviews accepted; every job passed "
                "its checks")

    from_reviews = round(from_reviews, 1)
    if from_reviews > 0:
        result, why = GOT_THROUGH, (
            f"The reviews added {from_reviews} points. Real, checked work between different "
            "owners looks honest, so only the cap limits it: never more than 5 points."
        )
    else:
        result, why = CAUGHT, "The reviews were accepted but added nothing."
    report.attempt("colluding lead and partner", result, why)
    report.note("points gained from reviews", from_reviews)
    report.note("most that reviews can ever add", 5)
    return report.finish()
