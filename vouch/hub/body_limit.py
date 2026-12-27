"""Refuses large request bodies before anything reads them."""

from collections.abc import Callable

from fastapi.responses import JSONResponse


class BodyLimit:
    def __init__(self, app: Callable, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        # Count what really arrives: a Content-Length header can lie or be missing.
        chunks, size, more = [], 0, True
        while more:
            message = await receive()
            chunks.append(message)
            size += len(message.get("body", b""))
            more = message.get("more_body", False)
            if size > self.max_bytes:
                reason = f"request body is over {self.max_bytes} bytes"
                await JSONResponse({"reason": reason}, status_code=413)(scope, receive, send)
                return

        async def replay() -> dict:
            return chunks.pop(0) if chunks else await receive()

        await self.app(scope, replay, send)
