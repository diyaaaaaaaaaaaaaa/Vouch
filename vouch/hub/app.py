"""The HTTP API. Each route opens one transaction and calls one function."""

import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Body, FastAPI, Header, Request
from fastapi.responses import JSONResponse

from vouch.hub import agents, auth, constants, controls, discovery, messages, orders
from vouch.hub import sessions, steps, tasks, views
from vouch.hub.attack_runner import AttackRunner
from vouch.hub.body_limit import BodyLimit
from vouch.hub.dashboard_files import serve_dashboard
from vouch.hub.state import Hub, Refused


def _token(authorization: str) -> str:
    return authorization.removeprefix("Bearer ").strip()


def run_timer(hub: Hub, stop: threading.Event) -> None:
    """Expires offers and jobs, so a silent agent is noticed without any request."""
    while not stop.wait(constants.TIMER_SECONDS):
        try:
            with hub.db.transaction() as conn:
                steps.expire_due(hub, conn)
        except Exception as error:  # the timer must survive one bad pass
            print(f"timer error: {type(error).__name__}: {error}")


def create_app(hub: Hub) -> FastAPI:
    operator_token, _ = auth.load_operator_token(hub)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        with hub.db.transaction() as conn:
            if not controls.stop_all_is_on(conn):
                # Time the hub was switched off must not count against anyone.
                steps.restart_deadlines(hub, conn)
        stop = threading.Event()
        timer = threading.Thread(target=run_timer, args=(hub, stop), daemon=True)
        timer.start()
        yield
        stop.set()
        timer.join()

    app = FastAPI(title="Vouch hub", lifespan=lifespan)
    app.add_middleware(BodyLimit, max_bytes=constants.MAX_BODY_BYTES)
    attacks = AttackRunner(hub.settings.data_dir / "attack_reports")
    serve_dashboard(app)

    @app.exception_handler(Refused)
    def refused(request: Request, error: Refused) -> JSONResponse:
        # The request's own changes were rolled back, so the refusal is logged apart.
        if request.method != "GET":
            with hub.db.transaction() as conn:
                token = _token(request.headers.get("authorization", ""))
                # A stranger can make up endless addresses, so theirs group by reason only.
                details = {}
                if auth.is_signed_in(hub, conn, operator_token, token):
                    path = request.url.path[:constants.MAX_LOGGED_PATH]
                    details = {"method": request.method, "path": path}
                reason = error.reason[:constants.MAX_REASON]
                hub.log_once(conn, "hub", "refused_request", reason, details)
        return JSONResponse({"reason": error.reason}, status_code=error.status)

    def run(work: Callable) -> Any:
        with hub.db.transaction() as conn:
            return work(conn)

    def as_person(authorization: str, work: Callable, operator_only: bool = False) -> Any:
        def checked(conn):
            actor = auth.actor_from_token(hub, conn, operator_token, _token(authorization))
            if operator_only and actor.role != "operator":
                raise Refused("only the operator may do that")
            return work(conn, actor)
        return run(checked)

    # Sign-in and agent traffic

    @app.get("/hub")
    def hub_info() -> dict:
        return {"hub_id": hub.hub_id}

    @app.post("/auth/test-owner")
    def test_owner(body: dict = Body(...)) -> dict:
        return {"token": run(lambda c: auth.owner_sign_in(hub, c, body, create=True))}

    @app.post("/auth/login")
    def login(body: dict = Body(...)) -> dict:
        return {"token": run(lambda c: auth.owner_sign_in(hub, c, body, create=False))}

    @app.post("/auth/demo-operator")
    def demo_operator(request: Request) -> dict:
        client_host = request.client.host if request.client else ""
        headers = request.headers
        return {"token": auth.demo_operator_sign_in(
            hub, client_host, headers.get("host", ""), headers.get("origin", ""))}

    @app.post("/sessions")
    def open_session(body: dict = Body(...)) -> JSONResponse:
        reply = run(lambda c: sessions.open_session(hub, c, body))
        return JSONResponse(reply.body, status_code=reply.status)

    @app.delete("/sessions")
    def close_session(
        body: dict | None = Body(None), authorization: str = Header("")
    ) -> JSONResponse:
        reply = run(lambda c: sessions.close_session(hub, c, _token(authorization), body))
        return JSONResponse(reply.body, status_code=reply.status)

    @app.get("/inbox")
    def inbox(authorization: str = Header("")) -> dict:
        def read(conn):
            agent = sessions.agent_for_token(hub, conn, _token(authorization))
            return {"orders": orders.orders_for(hub, conn, agent)}
        return run(read)

    @app.post("/messages")
    def message(
        body: dict = Body(...),
        authorization: str = Header(""),
        x_vouch_delivery: str = Header(""),
    ) -> JSONResponse:
        reply = run(lambda c: messages.handle_message(
            hub, c, _token(authorization), body, x_vouch_delivery
        ))
        return JSONResponse(reply.body, status_code=reply.status)

    @app.get("/discovery")
    def discover(task_id: str, skill: str, authorization: str = Header("")) -> dict:
        def search(conn):
            agent = sessions.agent_for_token(hub, conn, _token(authorization))
            controls.require_may_act(conn, agent)
            task = conn.execute(
                "SELECT lead_id FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if not task or task["lead_id"] != agent["agent_id"]:
                raise Refused("only this task's lead may search for it", 404)
            if skill not in hub.task_type["skill_order"][1:]:
                raise Refused("that skill is not one a lead hires", 400)
            return {"candidates": discovery.rank(hub, conn, skill, task_id)}
        return run(search)

    # People

    @app.post("/agents")
    def register(body: dict = Body(...), authorization: str = Header("")) -> dict:
        work = lambda c, actor: {"agent_id": agents.register(hub, c, actor, body)}
        return as_person(authorization, work)

    @app.post("/agents/{agent_id}/replace")
    def replace(agent_id: str, body: dict = Body(...), authorization: str = Header("")) -> dict:
        work = lambda c, actor: {"agent_id": agents.replace(hub, c, actor, agent_id, body)}
        return as_person(authorization, work)

    @app.post("/agents/{agent_id}/pause")
    def pause(agent_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.pause(hub, c, a, agent_id))
        return {}

    @app.post("/agents/{agent_id}/resume")
    def resume(agent_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.resume(hub, c, a, agent_id))
        return {}

    @app.post("/agents/{agent_id}/revoke")
    def revoke(agent_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.revoke(hub, c, a, agent_id))
        return {}

    @app.post("/agents/{agent_id}/release")
    def release(agent_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.release(hub, c, agent_id), True)
        return {}

    @app.post("/owners/{owner_id}/allow")
    def allow(owner_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.allow_owner(hub, c, owner_id), True)
        return {}

    @app.post("/probation/{agent_id}")
    def probation(agent_id: str, authorization: str = Header("")) -> dict:
        work = lambda c, a: {"task_ids": tasks.issue_probation(hub, c, agent_id)}
        return as_person(authorization, work, True)

    @app.post("/tasks")
    def create_task(body: dict = Body(...), authorization: str = Header("")) -> dict:
        work = lambda c, a: {"task_id": tasks.create_task(hub, c, body.get("case_id"))}
        return as_person(authorization, work, True)

    @app.post("/tasks/{task_id}/approve")
    def approve(task_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: tasks.decide(hub, c, task_id, True), True)
        return {}

    @app.post("/tasks/{task_id}/reject")
    def reject(task_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: tasks.decide(hub, c, task_id, False), True)
        return {}

    @app.post("/tasks/{task_id}/continue")
    def carry_on(task_id: str, authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: steps.continue_task(hub, c, task_id), True)
        return {"state": run(lambda c: views.task_view(c, task_id))["state"]}

    @app.post("/control/stop-all")
    def stop_all(authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.set_stop_all(hub, c, True), True)
        return {}

    @app.post("/control/resume-all")
    def resume_all(authorization: str = Header("")) -> dict:
        as_person(authorization, lambda c, a: agents.set_stop_all(hub, c, False), True)
        return {}

    @app.post("/control/mode")
    def set_mode(body: dict = Body(...), authorization: str = Header("")) -> dict:
        as_person(authorization,
                  lambda c, a: controls.set_run_mode(hub, c, body.get("mode")), True)
        return {}

    @app.post("/attacks")
    def start_attack(body: dict = Body(...), authorization: str = Header("")) -> dict:
        as_person(authorization,
                  lambda c, a: hub.log(c, "operator", "run_attack", "a person ran an attack"), True)
        attacks.start(body.get("attack"), body.get("level"))
        return {}

    @app.get("/attacks")
    def attack_state() -> dict:
        return attacks.state()

    @app.get("/alerts")
    def alerts(authorization: str = Header("")) -> dict:
        def read(conn, actor):
            rows = conn.execute("SELECT * FROM alerts ORDER BY seq").fetchall()
            mine = [
                dict(row) for row in rows
                if actor.role == "operator" or row["owner_id"] == actor.owner_id
            ]
            return {"alerts": mine}
        return as_person(authorization, read)

    # Open reading: the hub only listens on this computer unless configured otherwise.

    @app.get("/agents")
    def list_agents() -> dict:
        return {"agents": run(views.all_agents)}

    @app.get("/agents/{agent_id}")
    def show_agent(agent_id: str) -> dict:
        return run(lambda c: views.agent_view(c, agent_id))

    @app.get("/status")
    def status() -> dict:
        return run(lambda c: views.status_view(hub, c))

    @app.get("/agents/{agent_id}/history")
    def history(agent_id: str) -> dict:
        return {"changes": run(lambda c: views.history_view(c, agent_id))}

    @app.get("/tasks/{task_id}/story")
    def story(task_id: str) -> dict:
        return run(lambda c: views.story_view(hub, c, task_id))

    @app.get("/tasks")
    def list_tasks() -> dict:
        return {"tasks": run(views.all_tasks)}

    @app.get("/tasks/{task_id}")
    def show_task(task_id: str) -> dict:
        return run(lambda c: views.task_view(c, task_id))

    @app.get("/log")
    def log(after: int = -1) -> dict:
        return {"entries": run(lambda c: views.log_view(hub, c, after))}

    @app.get("/log/verify")
    def log_verify() -> dict:
        return run(lambda c: views.log_status(hub, c))

    return app
