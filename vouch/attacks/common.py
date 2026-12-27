"""Small things several attacks share."""

from vouch.attacks.world import World
from vouch.client.agent_client import AgentClient, HubRefused


def try_to(action) -> tuple[bool, str]:
    """Run an attacker's request. Returns (accepted, what the hub said)."""
    try:
        action()
    except HubRefused as refused:
        return False, f"refused ({refused.status}): {refused.reason}"
    return True, "ACCEPTED"


def post_message(
    world: World, message: dict, token: str, delivery: str = ""
) -> tuple[bool, str]:
    """Send exact bytes over the wire, as someone who captured or forged them would."""
    headers = {"Authorization": f"Bearer {token}", "X-Vouch-Delivery": delivery}
    response = world.http.post("/messages", json=message, headers=headers)
    if response.status_code == 200:
        return True, "ACCEPTED"
    return False, f"refused ({response.status_code}): {response.json().get('reason')}"


def order(client: AgentClient, kind: str) -> dict:
    return next(o for o in client.orders() if o["type"] == kind)


def accept_job(client: AgentClient) -> dict:
    """Take the offered job and return the work order."""
    offer = order(client, "offer")
    client.send("accept", {"step_id": offer["body"]["step_id"]})
    return order(client, "work")


def submit(client: AgentClient, work: dict, output: dict, mode: str = "scripted") -> None:
    client.send("submit", {
        "step_id": work["body"]["step_id"],
        "permit_id": work["body"]["permit"]["permit_id"],
        "output": output,
        "mode": mode,
    })


def step_of(world: World, task_id: str, skill: str) -> dict:
    """The newest step for a skill."""
    return [s for s in world.task(task_id)["steps"] if s["skill"] == skill][-1]


def quotes(work: dict, containing: str) -> list[dict]:
    """Real log lines from the contract whose message contains a word."""
    return [
        {"line_id": line["id"], "quote": line["message"]}
        for line in work["body"]["contract"]["inputs"]["logs"]
        if containing in line["message"]
    ]
