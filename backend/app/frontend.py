"""Serve the built front end (frontend/dist) from the API process, when FRONTEND_DIST is set.

One origin for the page and the API keeps the cookies SameSite and lets the security headers
middleware give the page its Content-Security-Policy. A path that is not a file is a client-side
route and gets index.html; a path under /api never does, so a mistyped API call is still a 404.
"""

from pathlib import Path

from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope


class SinglePageApp(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or scope["path"].startswith("/api"):
                raise
            return await super().get_response("index.html", scope)


def frontend_app(dist: str) -> SinglePageApp | None:
    """The static app for the built front end, or None when the folder has no index.html."""
    folder = Path(dist)
    if not (folder / "index.html").is_file():
        return None
    return SinglePageApp(directory=folder, html=True)
