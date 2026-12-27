"""Start the hub: python -m vouch.hub"""

import uvicorn

from vouch.hub.app import create_app
from vouch.hub.auth import load_operator_token
from vouch.hub.config import load_settings
from vouch.hub.state import Hub
from vouch.hub.views import log_status


def main() -> None:
    settings = load_settings()
    hub = Hub(settings)
    _, token_source = load_operator_token(hub)
    with hub.db.transaction() as conn:
        log = log_status(hub, conn)
    # flush: otherwise these lines are lost when output is piped.
    print(f"Hub ID: {hub.hub_id}")
    print(f"Operator token is in: {token_source}", flush=True)  # never the token itself
    if log["reason"]:
        print(f"WARNING: the activity log fails its check: {log['reason']}", flush=True)
    if not log["records"]["ok"]:
        print(f"WARNING: saved records differ from the log: {log['records']['reason']}",
              flush=True)
    uvicorn.run(create_app(hub), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
