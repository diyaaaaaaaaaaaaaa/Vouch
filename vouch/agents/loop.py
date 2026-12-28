"""One agent's loop: take orders from the hub, think, and send back signed answers."""

import time
from collections.abc import Callable

import httpx

from vouch.agents import prompts, roles
from vouch.agents.brain import AiLimit, MissingRecording
from vouch.agents.heartbeat import Heartbeat
from vouch.client.agent_client import AgentClient, HubRefused, read_reply

LIMIT_WAITS = (20, 40, 60)  # seconds; after these the free limit is taken as used up


class Agent:
    def __init__(
        self,
        name: str,
        client: AgentClient,
        brain,
        sleep: Callable[[float], None] = time.sleep,
        limit_waits: tuple[float, ...] = LIMIT_WAITS,
    ) -> None:
        self.name = name
        self.client = client
        self.brain = brain  # .mode, .memory and .ask(key, system, prompt, schema)
        self.sleep = sleep
        self.limit_waits = limit_waits
        self.asked_for_time: set[str] = set()  # asking twice would give the job away
        self.done: set[str] = set()  # orders already answered: never pay for one twice

    def step(self) -> bool:
        """Accept every offer, then handle one order. False means nothing to do."""
        orders = self.client.orders()
        offers = [o for o in orders if o["type"] == "offer"]
        # Offers lapse quickly, so all are accepted before any slow AI call.
        for offer in offers:
            self._answer_offer(offer)
        if offers:
            orders = self.client.orders()
        for order in orders:
            key = self._key(order)
            if key and key not in self.done and not self._other_mode(order):
                if not self._handle(order):
                    return False  # not accepted, so not done
                self.done.add(key)
                return True
        return bool(offers)

    def _other_mode(self, order: dict) -> bool:
        return order["body"].get("mode") not in (None, self.brain.mode)

    def _answer_offer(self, offer: dict) -> None:
        """Declining costs nothing, unlike work the hub would have to refuse."""
        step = {"step_id": offer["body"]["step_id"]}
        if self._other_mode(offer):
            reason = f"this agent is running in {self.brain.mode} mode"
            self._send("decline", step | {"reason": reason}, offer["task_id"])
        else:
            self._send("accept", step, offer["task_id"])

    def _key(self, order: dict) -> str | None:
        body = order["body"]
        if order["type"] == "work":
            return body["permit"]["permit_id"]  # a retry or revision has a new one
        if order["type"] == "plan_needed":
            return f"plan {order['task_id']} {body['round']} {body['skills']}"
        if order["type"] == "report_needed":
            return f"report {order['task_id']} {body['round']}"
        return None

    def _handle(self, order: dict) -> bool:
        """True once there is nothing more to do for this order."""
        task_id = order["task_id"]
        self.brain.start_task(task_id)
        try:
            done = self._answer(order)
        except MissingRecording as missing:
            # Only this task stops. The agent carries on with any other.
            print(f"{self.name}: {missing}", flush=True)
            self.brain.memory.discard()
            return self._send("not_recorded", {"task_id": task_id}, task_id)
        if self.brain.changed:
            self._send("reused_recording", {"task_id": task_id, "what": self.brain.changed},
                       task_id)
            self.brain.changed = None
        return done

    def _answer(self, order: dict) -> bool:
        if order["type"] == "work":
            # Not repeated even if refused: the hub retries with a new permit.
            self._work(order["task_id"], order["body"])
            return True
        return self._lead(order)

    def _lead(self, order: dict) -> bool:
        """A refused plan or report gets one more try on fresh facts, then a person."""
        task_id = order["task_id"]
        self.asked_for_time.discard(task_id)  # the hub allows one extension per round
        answer = self._plan if order["type"] == "plan_needed" else self._report
        for _attempt in range(2):
            if answer(task_id, order["body"]):
                return True
            self.brain.memory.discard()  # a refused answer keeps its recording number
            order = self._same_order(order)
            if order is None:  # stopped, or the task moved on
                return False
        return self._send("give_up", {"task_id": task_id}, task_id)

    def _same_order(self, order: dict) -> dict | None:
        key = self._key(order)
        return next((o for o in self.client.orders() if self._key(o) == key), None)

    def _send(self, kind: str, body: dict, task_id: str) -> bool:
        try:
            self.client.send(kind, body, task_id)
        except HubRefused as refused:
            print(f"{self.name}: the hub refused '{kind}': {refused.reason}", flush=True)
            return False
        return True

    # Thinking

    def _think(self, case_id: str, waiting: dict) -> roles.Think:
        def think(kind: str, prompt: str, schema: dict, problem: Callable) -> dict:
            key = f"{case_id}/{self.name}/{kind}"
            answer = self._ask(key, prompt, schema, waiting)
            reason = problem(answer)
            if reason:  # one repair; after that the hub judges whatever comes back
                print(f"{self.name}: asking again: {reason}", flush=True)
                answer = self._ask(f"{key}-repair", prompt + prompts.repair(reason),
                                   schema, waiting)
            return answer
        return think

    def _ask(self, key: str, prompt: str, schema: dict, waiting: dict) -> dict:
        with Heartbeat(self.client):
            for pause in self.limit_waits:
                try:
                    return self.brain.ask(key, prompts.SYSTEM, prompt, schema)
                except AiLimit as limit:
                    self._ask_for_time(waiting)
                    print(f"{self.name}: AI {limit.kind}; waiting {pause} s", flush=True)
                    self.sleep(pause)
            return self.brain.ask(key, prompts.SYSTEM, prompt, schema)

    def _ask_for_time(self, waiting: dict) -> None:
        """Every job in hand waits behind this one, so each gets its extension."""
        jobs = [o["body"]["step_id"] for o in self.client.orders() if o["type"] == "work"]
        wanted = [{"step_id": step_id} for step_id in jobs]
        if "task_id" in waiting:  # the lead planning or reporting has no job
            wanted.append(waiting)
        for request in wanted:
            name = request.get("step_id") or request["task_id"]
            if name not in self.asked_for_time:
                self.asked_for_time.add(name)
                self._send("waiting", request, "")

    # The three kinds of answer

    def _work(self, task_id: str, body: dict) -> None:
        step_id = body["step_id"]
        think = self._think(body["contract"]["inputs"]["incident_id"], {"step_id": step_id})
        output = roles.work(think, body, self.brain.memory.answers.get(step_id))
        permit_id = self._current_permit(step_id)
        if permit_id is None:
            print(f"{self.name}: the job was taken away while thinking", flush=True)
            return
        sent = self._send("submit", {
            "step_id": step_id, "permit_id": permit_id, "output": output,
            "mode": self.brain.mode,
        }, task_id)
        if sent:
            self.brain.memory.answers[step_id] = output
            self.brain.memory.sent()

    def _current_permit(self, step_id: str) -> str | None:
        """Asking for more time replaces the permit, so read it again before submitting."""
        for order in self.client.orders():
            if order["type"] == "work" and order["body"]["step_id"] == step_id:
                return order["body"]["permit"]["permit_id"]
        return None

    def _case_of(self, task_id: str) -> str:
        return read_reply(self.client.http.get(f"/tasks/{task_id}"))["case_id"]

    def _plan(self, task_id: str, body: dict) -> bool:
        skills = body["skills"]
        found = {skill: self.client.discover(task_id, skill) for skill in skills}
        think = self._think(self._case_of(task_id), {"task_id": task_id})
        choices = roles.plan(think, skills, found)
        if not self._send("plan", {"task_id": task_id, "choices": choices}, task_id):
            return False
        self.brain.memory.sent()
        return True

    def _report(self, task_id: str, body: dict) -> bool:
        profiles = {
            job["agent_id"]: read_reply(self.client.http.get(f"/agents/{job['agent_id']}"))
            for job in body["jobs"]
        }
        jobs = [{**job, "name": profiles[job["agent_id"]]["profile"]["name"]}
                for job in body["jobs"]]
        think = self._think(self._case_of(task_id), {"task_id": task_id})
        text, reviews = roles.report(think, body["findings"], jobs)
        # Reviews first: once the report is in, a restart would not bring this order back.
        for review in reviews:
            self._send("review", review, task_id)
        report = {"task_id": task_id, "text": text, "mode": self.brain.mode}
        if not self._send("report", report, task_id):
            return False
        self.brain.memory.sent()
        return True


def run_forever(agent: Agent, pause: float = 1.0) -> None:
    """Ends only when the AI cannot answer; the caller reports why."""
    said = ""  # the same trouble is printed once, not every second
    while True:
        try:
            if not agent.step():
                agent.sleep(pause)
            said = ""
            continue
        except HubRefused as refused:
            trouble = f"refused by the hub: {refused.reason}"
        except httpx.TransportError:
            trouble = "the hub is not answering; waiting for it"
        if trouble != said:
            said = trouble
            print(f"{agent.name}: {trouble}", flush=True)
        agent.sleep(pause)
