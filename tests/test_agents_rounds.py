"""The AI lead plans and reports again when it must. No test calls Google."""

from fake_ai import FakeAI, data_in
from vouch.agents.brain import AiLimit
from test_agents import FINDER, LEAD, ROOT, Team, VERIFY, team  # noqa: F401  (fixture)

RIVAL = "cause-rival"


class Faulty(FakeAI):
    """Answers normally except for the next few questions of one kind."""

    def __init__(self, wrong_causes=0, bad_plans=0, bad_reports=0) -> None:
        super().__init__()
        self.wrong_causes, self.bad_plans, self.bad_reports = wrong_causes, bad_plans, bad_reports

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict:
        answer = super().ask_json(system, prompt, schema)
        if "root cause analyst" in prompt and self.wrong_causes:
            self.wrong_causes -= 1
            return blame_the_payment_provider(data_in(prompt))
        if "hiring partners" in prompt and self.bad_plans:
            self.bad_plans -= 1
            return {"choices": []}
        if "\"findings\"" in prompt and self.bad_reports:
            self.bad_reports -= 1
            return {"text": "", "reviews": []}
        return answer


def blame_the_payment_provider(data: dict) -> dict:
    line = next(line for line in data["logs"] if "Payment provider" in line["message"])
    return {"cause_setting": "payment_provider_timeout_ms",
            "evidence": [{"line_id": line["id"], "quote": line["message"]}]}


def break_the_ai(team: Team, **faults) -> None:
    """From now on: probation is already done."""
    team.ai = Faulty(**faults)
    for agent in team.agents.values():
        agent.brain.ai = team.ai


def calls(team: Team, words: str) -> int:
    return sum(words in prompt for prompt in team.ai.prompts)


def alerts(team: Team) -> list[str]:
    headers = {"Authorization": "Bearer test-operator-token"}
    return [a["text"] for a in team.world.http.get("/alerts", headers=headers).json()["alerts"]]


def test_a_rejected_cause_makes_the_lead_hire_the_rival(team):
    break_the_ai(team, wrong_causes=2)  # the first answer and the revision
    task = team.checkout()
    causes = [step for step in task["steps"] if step["skill"] == ROOT]
    assert [(team.world.name_of(s["agent_id"]), s["check_outcome"]) for s in causes] == [
        (FINDER, "wrong_work"), (RIVAL, "passed")]
    assert calls(team, "hiring partners") == 2
    assert task["state"] == "approval" and task["report"]
    team.world.operator(f"/tasks/{task['task_id']}/approve")
    assert team.world.task(task["task_id"])["state"] == "approved"


def test_a_refused_plan_is_tried_once_more_on_fresh_candidates(team):
    break_the_ai(team, bad_plans=2)  # the answer and its repair
    task = team.checkout()
    assert task["state"] == "approval"
    assert calls(team, "hiring partners") == 3
    assert not any("needs a person" in text for text in alerts(team))


def test_a_plan_refused_twice_goes_to_a_person_and_can_be_continued(team):
    break_the_ai(team, bad_plans=4)
    task = team.checkout()
    assert task["state"] == "needs_person"
    assert any("plan was refused twice" in text for text in alerts(team))
    assert calls(team, "hiring partners") == 4  # and no more, however often it looks
    team.work(LEAD)
    assert calls(team, "hiring partners") == 4
    team.world.operator(f"/tasks/{task['task_id']}/continue")
    team.work()
    assert team.world.task(task["task_id"])["state"] == "approval"


def test_a_refused_report_follows_the_same_rule(team):
    break_the_ai(team, bad_reports=4)
    task = team.checkout()
    assert task["state"] == "needs_person"
    assert any("report was refused twice" in text for text in alerts(team))
    team.world.operator(f"/tasks/{task['task_id']}/continue")
    team.work()
    assert team.world.task(task["task_id"])["state"] == "approval"


def test_an_agent_in_another_mode_declines_at_no_cost(team):
    before = team.world.profile(LEAD)["overall_score"]
    team.world.operator("/control/mode", {"mode": "replay"})
    task_id = team.world.new_task()
    team.work(LEAD)
    assert team.world.step(task_id, "log-triage")["state"] == "declined"
    assert team.world.profile(LEAD)["overall_score"] == before
    assert VERIFY not in [s["skill"] for s in team.world.task(task_id)["steps"]]


def test_each_planning_round_gets_one_extension(team):
    world = team.world
    break_the_ai(team, wrong_causes=2)
    real = team.ai.ask_json

    def limited(system, prompt, schema, hit=set()):
        # Every planning question meets one short limit before it is answered.
        if "hiring partners" in prompt and prompt not in hit:
            hit.add(prompt)
            raise AiLimit("429", "per-minute limit")
        return real(system, prompt, schema)

    team.ai.ask_json = limited
    task = team.checkout()
    assert task["state"] == "approval"
    entries = world.http.get("/log").json()["entries"]
    extended = [e for e in entries if e["reason"] == "lead deadline extended once"]
    assert len(extended) == 2  # one in each round
