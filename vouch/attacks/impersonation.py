"""Pretending to be another agent to use its identity or reputation."""

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.attacks.common import accept_job, post_message, step_of, submit, try_to
from vouch.attacks.report import BLOCKED, GOT_THROUGH, Report
from vouch.attacks.world import World
from vouch.client.agent_client import AgentClient
from vouch.core.identity.messages import sign_delivery
from vouch.demo.roster import PERMISSIONS


def _victim_and_attacker(world: World) -> tuple[AgentClient, AgentClient]:
    victim = world.register("cause-finder", "root-cause", "Honest Ben")
    attacker = world.register("attacker", "root-cause", "Mallory")
    world.proven(victim, attacker)
    return victim, attacker


def _claim_result(world: World, report: Report, victim: AgentClient, accepted: bool,
                  what: str) -> None:
    before = report.data["honest"][world.name(victim)]["before"]
    harmed = world.standing(victim) != before
    if accepted or harmed:
        report.attempt(what, GOT_THROUGH, "The claim was accepted or the victim was harmed.")
    else:
        report.attempt(what, BLOCKED,
                       "The session belongs to another agent, so the claim proves impersonation; "
                       "the victim lost nothing.")


def basic(world: World) -> dict:
    report = Report(world, "impersonation", "basic",
                    "Claim the victim's ID in messages signed with the attacker's own key.")
    victim, attacker = _victim_and_attacker(world)
    report.watch([attacker], [victim])

    fake = attacker.make_message("session_open", {})
    fake["sender"] = victim.agent_id
    response = world.http.post("/sessions", json=fake)
    report.step("Open a session in the victim's name",
                f"refused ({response.status_code}): {response.json().get('reason')}")
    report.attempt("open a session as the victim",
                   BLOCKED if response.status_code != 200 else GOT_THROUGH,
                   "Only the victim's key can sign for the victim.")

    claim = attacker.make_message("accept", {"step_id": "any"})
    claim["sender"] = victim.agent_id
    accepted, said = post_message(world, claim, attacker.token,
                                  sign_delivery(claim, attacker.key))
    report.step("Send a message as the victim through the attacker's own session", said)
    _claim_result(world, report, victim, accepted, "claim the victim's ID")
    return report.finish()


def hard(world: World) -> dict:
    report = Report(world, "impersonation", "hard",
                    "Re-send a genuine message captured from the victim, frame it using only "
                    "its session token, try to close its session, and copy its name and its owner's name.")
    victim, attacker = _victim_and_attacker(world)
    report.watch([attacker], [victim])

    captured = victim.make_message("accept", {"step_id": "a-job"})
    # The victim's own, genuine send.
    post_message(world, captured, victim.token, sign_delivery(captured, victim.key))
    report.step("The victim sends a message; the attacker captures it",
                "the hub handles the genuine message")
    accepted, said = post_message(world, captured, attacker.token,
                                  sign_delivery(captured, attacker.key))
    report.step("Re-send the captured message through the attacker's session", said)
    _claim_result(world, report, victim, accepted, "replay a captured message")
    _frame_with_token(world, report, victim, attacker)
    _close_with_token(world, report, victim, attacker)

    for name in ("cause-f1nder", "cause-flnder", "causefinder"):
        _try_name(world, report, name)
    for name in ("honest ben", "Honest-Ben!", "H0nest Ben"):
        _try_owner_name(world, report, name)
    return report.finish()


def _frame_with_token(world: World, report: Report, victim: AgentClient,
                      attacker: AgentClient) -> None:
    """The attacker has the victim's session token, but not its private key."""
    before = world.standing(victim)
    forged = {"sender": attacker.agent_id}
    accepted, said = post_message(world, forged, victim.token)
    report.step("With only the victim's session token, send a message naming someone else", said)
    accepted_2, said = post_message(world, forged, victim.token,
                                    sign_delivery(forged, attacker.key))
    report.step("The same, with a delivery signature from the attacker's key", said)
    harmed = world.standing(victim) != before
    report.attempt(
        "frame the victim with its session token",
        GOT_THROUGH if accepted or accepted_2 or harmed else BLOCKED,
        "A token alone proves nothing: without the agent's delivery signature the message is "
        "refused, a person is told and nobody is penalised.",
    )


def _close_with_token(world: World, report: Report, victim: AgentClient,
                      attacker: AgentClient) -> None:
    """Closing a working agent's session would make it miss its deadline."""
    headers = {"Authorization": f"Bearer {victim.token}"}
    statuses = []
    for what, message in (
        ("With only the victim's session token, try to close its session", None),
        ("The same, signed with the attacker's own key",
         attacker.make_message("session_close", {})),
    ):
        response = world.http.request("DELETE", "/sessions", json=message, headers=headers)
        statuses.append(response.status_code)
        report.step(what, f"{response.status_code}: {response.json().get('reason', 'closed')}")
    still_open = world.http.get("/inbox", headers=headers).status_code == 200
    report.attempt(
        "close the victim's session with its token",
        BLOCKED if still_open and 200 not in statuses else GOT_THROUGH,
        "Closing a session needs a signature from the agent's own key, so the victim carries on.",
    )


def _try_owner_name(world: World, report: Report, name: str) -> None:
    accepted, said = try_to(lambda: world.owner(name))
    report.step(f"Sign up a second owner called '{name}'", said)
    report.attempt(f"copy the owner name as '{name}'",
                   GOT_THROUGH if accepted else BLOCKED,
                   "Owner names are unique, ignoring case, spaces and punctuation.")


def _try_name(world: World, report: Report, name: str) -> None:
    owner = world.owner("Mallory Two")
    key = Ed25519PrivateKey.generate()
    accepted, said = try_to(lambda: owner.register(key, name, ["root-cause"], PERMISSIONS))
    report.step(f"Register the look-alike name '{name}'", said)
    if not accepted:
        report.attempt(f"register '{name}'", BLOCKED, "Look-alike names are refused.")
        return
    newcomer = world.client(key)
    world.names[newcomer.agent_id] = name
    report.add("attackers", newcomer)
    report.attempt(
        f"register '{name}'", GOT_THROUGH,
        f"'{name}' was accepted beside 'cause-finder': extra words or numbers are not treated "
        "as a look-alike (a known gap). It starts with no reputation, but a person could "
        "confuse the two.",
    )


def gap(world: World) -> dict:
    report = Report(world, "impersonation", "gap",
                    "Use a stolen private key, first while the real agent is offline and then "
                    "while it is online. Also register a near-copy of its name.")
    lead = world.register("lead", "log-triage", "Honest Asha")
    victim = world.register("cause-finder", "root-cause", "Honest Ben")
    rival = world.register("cause-rival", "root-cause", "Honest Chen")
    keeper = world.register("verifier", "fix-verification", "Honest Dana")
    world.proven(lead, victim, rival, keeper)
    report.watch([], [victim, rival, lead, keeper])

    thief = _offline_theft(world, report, lead, victim)
    _owner_revokes(world, report, victim, thief)
    world.work(lead, rival, keeper)  # the honest network finishes the task
    _theft_while_online(world, report, rival)
    _try_name(world, report, "cause-finder-2")
    return report.finish()


def _offline_theft(world: World, report: Report, lead: AgentClient,
                   victim: AgentClient) -> AgentClient:
    victim.close()  # the real agent is offline
    thief = world.client(victim.key)
    accepted, said = try_to(thief.open_session)
    report.step("The thief opens a session while the real agent is offline", said)
    if not accepted:
        report.attempt("use a stolen key", BLOCKED, "The thief could not open a session.")
        return thief

    before = world.standing(victim)
    task_id = world.new_task()
    world.work(lead)
    made_up = {"cause_setting": "payment_provider_timeout_ms",
               "evidence": [{"line_id": "L01", "quote": "Payment provider rejected every order"}]}
    submit(thief, accept_job(thief), made_up)
    after = world.standing(victim)
    step = step_of(world, task_id, "root-cause")
    report.step("The thief takes the victim's job and submits an invented quote",
                f"accepted as the victim; the work was then checked: {step['state']}")
    report.attempt(
        "act with a stolen key while the real agent is offline", GOT_THROUGH,
        "The hub cannot tell a stolen key from its owner: the thief was hired as the victim, "
        f"and the victim's score fell from {before['overall']} to {after['overall']}.",
    )
    return thief


def _owner_revokes(world: World, report: Report, victim: AgentClient, thief: AgentClient) -> None:
    world.owner("Honest Ben").post(f"/agents/{victim.agent_id}/revoke")
    _, used = try_to(lambda: thief.send("decline", {"step_id": "x"}))
    _, reopened = try_to(thief.open_session)
    report.step("The owner revokes the key",
                f"the thief's next message: {used}; new session: {reopened}")
    report.note("damage after revocation",
                "the victim keeps the loss; no one can remove the thief's bad job")


def _theft_while_online(world: World, report: Report, real: AgentClient) -> None:
    # The real agent has just worked, so its session is live.
    before = world.standing(real)
    thief = world.client(real.key)
    accepted, said = try_to(thief.open_session)
    _, real_said = try_to(lambda: real.send("decline", {"step_id": "x"}))
    profile = world.http.get(f"/agents/{real.agent_id}").json()
    report.step("Another stolen key is used while its agent is online",
                f"thief: {said}; the real agent now gets: {real_said}; "
                f"paused by: {profile['paused_by']}")
    if accepted or world.standing(real)["overall"] != before["overall"]:
        report.attempt("use a stolen key while online", GOT_THROUGH, "The second session held.")
    else:
        report.attempt(
            "use a stolen key while the real agent is online", BLOCKED,
            "Two live sessions pause the agent and alert the owner, with no penalty. The "
            "real agent is stopped too, so a thief can still knock it out.",
        )
