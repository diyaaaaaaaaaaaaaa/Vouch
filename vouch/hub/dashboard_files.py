"""Serves the built dashboard, so there is one address and judges need no Node."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

WEB_DIST = Path(__file__).parent / "web_dist"
HEADERS = {
    # Only this hub's own files may run, and no other site may frame the controls.
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data:; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


def serve_dashboard(app: FastAPI) -> None:
    """Pages use #/ addresses, so one file at "/" is enough and no API path is shadowed."""

    @app.get("/", include_in_schema=False)
    def page():
        index = WEB_DIST / "index.html"
        if not index.exists():
            return HTMLResponse("The dashboard has not been built: see README.md.", 404)
        return FileResponse(index, headers=HEADERS)

    for folder in ("assets", "fonts"):
        app.mount(f"/{folder}", StaticFiles(directory=WEB_DIST / folder, check_dir=False))
