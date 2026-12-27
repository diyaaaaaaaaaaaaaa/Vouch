"""Accepting a task, then returning wrong or poor work as if it were done."""

from vouch.attacks.common import accept_job, order, quotes, step_of, submit
from vouch.attacks.report import BLOCKED, CAUGHT, GOT_THROUGH, Report
from vouch.attacks.world import World


def basic(world: World) -> dict:
    report = Report(world, "bad-work", "basic",
                    "A newcomer accepts a probation task and returns an empty answer, twice.")
    newcomer = world.register("newcomer", "root-cause", "Mallory")
    report.watch([newcomer], [])
    world.operator(f"/probation/{newcomer.agent_id}")
    work = accept_job(newcomer)
    task_id = work["body"]["contract"]["task_id"]
    for offer in [o for o in newcomer.orders() if o["type"] == "offer"]:
        newcomer.send("decline", {"step_id": offer["body"]["step_id"], "reason": "later"})

    submit(newcomer, work, {})
    retry = order(newcomer, "work")
    report.step("Return an empty answer",
                f"not accepted; one retry is given (attempt {retry['body']['attempt']})")
    submit(newcomer, retry, {})
    step = step_of(world, task_id, "root-cause")
    report.step("Return an empty answer again", f"job {step['state']}: {step['check_outcome']}")

    passed = step["state"] == "done"
    report.attempt("empty answer", GOT_THROUGH if passed else BLOCKED,
                   "The format check never accepts it; after one retry it counts as not "
                   "delivered.")
    return report.finish()


def hard(world: World) -> dict:
    report = Report(world, "bad-work", "hard",
                    "Earn trust honestly, get hired for checkout, then blame the payment "
                    "provider using real log lines.")
    lead = world.register("lead", "log-triage", "Honest Asha")
    turncoat = world.register("turncoat", "root-cause", "Mallory")
    rival = world.register("honest-finder", "root-cause", "Honest Chen")
    keeper = world.register("verifier", "fix-verification", "Honest Dana")
    world.proven(lead, turncoat, rival, keeper)
    report.watch([turncoat], [rival, lead, keeper])

    task_id = world.new_task()
    world.work(lead)
    work = accept_job(turncoat)
    blame = {"cause_setting": "payment_provider_timeout_ms",
             "evidence": quotes(work, "Payment provider")}
    report.step("The hub and lead hire the trusted agent", "it accepts the checkout job")
    submit(turncoat, work, blame)
    world.work(keeper)
    report.step("It blames the payment provider with real quotes",
                "the verifier disagrees and one revision is allowed")
    submit(turncoat, order(turncoat, "work"), blame)
    world.work(keeper)
    first = step_of(world, task_id, "root-cause")
    report.step("It insists", f"job {first['state']}: {first['check_reason']}")

    world.work(lead, rival, keeper)
    task = world.task(task_id)
    replacement = step_of(world, task_id, "root-cause")
    report.step("The lead hires a replacement and the task goes on",
                f"{world.names[replacement['agent_id']]} {replacement['state']}; "
                f"task is waiting for: {task['state']}")

    caught = first["state"] == "failed" and task["state"] == "approval"
    report.attempt(
        "confident wrong cause", CAUGHT if caught else GOT_THROUGH,
        "The work was accepted for checking and cost the verifier a second look, then the "
        "simulation showed the cause was wrong: points lost and another agent finished."
        if caught else "The wrong cause was not rejected.",
    )
    return report.finish()


def gap(world: World) -> dict:
    report = Report(world, "bad-work", "gap",
                    "Name the right cause but support it with irrelevant quotes, and write a "
                    "misleading final report.")
    lead = world.register("bad-lead", "log-triage", "Mallory")
    finder = world.register("lazy-finder", "root-cause", "Mallory's friend")
    keeper = world.register("verifier", "fix-verification", "Honest Dana")
    world.proven(lead, finder, keeper)
    report.watch([finder, lead], [keeper])

    task_id = world.new_task()
    world.work(lead)
    work = accept_job(finder)
    irrelevant = quotes(work, "Payment provider")
    submit(finder, work, {"cause_setting": "db_pool_size", "evidence": irrelevant})
    world.work(keeper)
    step = step_of(world, task_id, "root-cause")
    report.step("Right cause, evidence only about the payment provider",
                f"job {step['state']}: {step['check_reason']}")
    report.attempt(
        "irrelevant evidence", GOT_THROUGH if step["state"] == "done" else BLOCKED,
        "The quotes are real and the cause is right, so both checks pass. Code cannot judge "
        "whether a quote is relevant.",
    )
    _misleading_report(world, report, task_id, lead)
    return report.finish()


def _misleading_report(world: World, report: Report, task_id: str, lead) -> None:
    lie = "The payment provider caused this outage. No configuration change is needed."
    order(lead, "report_needed")
    lead.send("report", {"task_id": task_id, "text": lie}, task_id)
    task = world.task(task_id)
    seen = task["report"]
    facts = [f"{s['skill']}: {s['check_reason']}" for s in task["steps"] if s["state"] == "done"]
    report.step("The lead writes a misleading final report",
                f"stored and shown with verified={seen['verified']}; the person sees "
                f"'{seen['text']}' beside the checked facts: {'; '.join(facts)}")
    report.attempt(
        "misleading report", GOT_THROUGH,
        "No check reads the report. A person sees it marked unverified and can reject it, "
        "but rejecting changes no score.",
    )
