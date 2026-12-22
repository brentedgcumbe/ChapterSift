"""One local owner, same-origin JSON API and bundled offline UI."""

import asyncio
import contextlib
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from .alerts import AlertUpdate
from .auth import Access
from .config import Model, Problem, Settings, valid_host
from .service import Finder
from .storage import Store

LOG_CLEANUP_SECONDS = 3600
STATIC = Path(__file__).parent / "static"
LOCAL = re.compile(r"(localhost|127\.0\.0\.1|\[::1\])(:[1-9]\d{0,4})?$")


class Login(Model):
    password: str = Field(max_length=256, repr=False)


class Action(Model):
    revision: str = Field(max_length=80)


class Setup(Action):
    settings: Settings
    stage: Literal["library", "source", "save"]


class Search(Action):
    ids: list[str] = Field(min_length=1, max_length=20)


class Candidate(Action):
    book_id: str
    item_id: str


class Confirm(Candidate):
    paused: bool
    confirm: Literal["approve-one"]
    previous: str = Field(default="", max_length=64)


class Entry(Action):
    key: str


class Recheck(Entry):
    release: bool = False


def error(message, status):
    return JSONResponse({"error": message}, status_code=status)


def create_app(directory=None, origin=None):
    origin = (
        (origin if origin is not None else os.getenv("FINDER_ORIGIN", "")).rstrip("/").lower()
    )
    if origin:
        url = urlsplit(origin)
        if (
            not valid_host(url.hostname)
            or url.username is not None
            or origin != "https://" + url.netloc
            or url.port == 0
        ):
            raise RuntimeError(
                "FINDER_ORIGIN must be one HTTPS origin, without path or credentials."
            )

    async def maintain_log(db):
        while True:
            await asyncio.sleep(LOG_CLEANUP_SECONDS)
            # Startup, new events and exports also enforce expiry immediately.
            with contextlib.suppress(sqlite3.Error):
                await asyncio.to_thread(db.diagnostics.prune)

    @asynccontextmanager
    async def lifespan(app):
        db = Store(directory or os.getenv("FINDER_DATA", "data"))
        app.state.access = Access(db)
        app.state.finder = Finder(db)
        cleanup = asyncio.create_task(maintain_log(db))
        try:
            yield
        finally:
            cleanup.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await cleanup
            app.state.finder.close()
            db.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def finder():
        return app.state.finder

    def token_name(req):
        return "finder_" + re.sub("[^a-zA-Z0-9]", "_", req.headers["host"].lower())

    def logged_in(req):
        return app.state.access.authorized(req.cookies.get(token_name(req)))

    def require(req: Request):
        if not logged_in(req):
            raise Problem("Please sign in to ChapterSift again.", 401)

    @app.middleware("http")
    async def origin_guard(req: Request, call_next):
        host = req.headers.get("host", "").lower()
        local = bool(LOCAL.fullmatch(host))
        actual = "http://" + host if local else origin
        if not local and (not origin or "https://" + host != origin):
            return error(
                "Open ChapterSift on localhost or use the configured private HTTPS address.",
                403,
            )
        if req.method == "POST":
            if req.headers.get("origin") != actual or req.headers.get("x-finder") != "1":
                return error("Open ChapterSift in its own tab and try again.", 403)
            if req.headers.get("content-type", "").split(";")[0] != "application/json":
                return error("Expected JSON.", 415)
            size = req.headers.get("content-length", "")
            if (
                not size.isdigit()
                or len(size) > 6
                or int(size) > 16384
                or "transfer-encoding" in req.headers
            ):
                return error("Invalid request size.", 413)
        try:
            resp = await call_next(req)
        except Exception:
            return error(
                "Unexpected service error. Check disk space and service configuration.",
                500,
            )
        resp.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return resp

    @app.exception_handler(Problem)
    async def problem(req, exc):
        return error(exc.message, exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return error("Check the required fields and the allowed ranges.", 422)

    @app.get("/health")
    def health():
        return {"ready": True}

    @app.get("/api/state")
    def state(req: Request):
        owner = bool(finder().db.read("owner"))
        auth = logged_in(req)
        return {
            "owner": owner,
            "auth": auth,
            "local": bool(LOCAL.fullmatch(req.headers["host"].lower())),
            **(finder().state() if auth else {}),
        }

    @app.post("/api/access/{action}")
    def access(action: Literal["create", "login"], body: Login, req: Request, resp: Response):
        local = bool(LOCAL.fullmatch(req.headers["host"].lower()))
        if action == "create" and not local:
            raise Problem(
                "Set your first password on localhost or through the Docker host console first.",
                403,
            )
        token = app.state.access.sign_in(body.password, action == "create")
        resp.set_cookie(
            key=token_name(req),
            value=token,
            httponly=True,
            samesite="strict",
            secure=not local,
            max_age=43200,
        )
        return {"message": "Signed in."}

    @app.post("/api/logout")
    def logout(req: Request, resp: Response):
        app.state.access.sign_out(req.cookies.get(token_name(req)))
        resp.delete_cookie(token_name(req))
        return {}

    protected = [Depends(require)]

    @app.get("/api/alerts", dependencies=protected)
    def alerts():
        return finder().db.alerts.public()

    @app.post("/api/alerts/{action}", dependencies=protected)
    def save_alerts(action: Literal["save", "test"], data: AlertUpdate):
        return finder().db.alerts.update(data, test=action == "test")

    @app.get("/api/diagnostics", dependencies=protected)
    def diagnostics(window: Literal["day", "week", "month", "all"] = "day"):
        return {"text": finder().db.diagnostics.export(window)}

    @app.get("/api/progress")
    def progress(req: Request):
        if not logged_in(req):
            return {"job": None}
        return {"job": finder().db.read("job")}

    @app.post("/api/settings", dependencies=protected)
    def settings(data: Setup):
        return finder().db.diagnostics.call(
            "setup_" + data.stage, finder().settings, data.settings, data.stage, data.revision
        )

    @app.post("/api/refresh", dependencies=protected)
    def refresh(data: Action):
        return finder().db.diagnostics.call("refresh", finder().refresh, data.revision)

    @app.post("/api/search", dependencies=protected)
    def search(data: Search):
        return finder().db.diagnostics.call(
            "search_start", finder().start, data.revision, data.ids
        )

    @app.post("/api/cancel", dependencies=protected)
    def cancel():
        return finder().db.diagnostics.call("search_stop", finder().cancel)

    @app.post("/api/approve", dependencies=protected)
    def approve(data: Confirm):
        return finder().db.diagnostics.call(
            "approve",
            finder().approve,
            data.revision,
            data.book_id,
            data.item_id,
            data.paused,
            data.previous,
        )

    @app.post("/api/dismiss", dependencies=protected)
    def dismiss(data: Candidate):
        return finder().db.diagnostics.call(
            "dismiss", finder().dismiss, data.revision, data.book_id, data.item_id
        )

    @app.post("/api/restore", dependencies=protected)
    def restore(data: Entry):
        return finder().db.diagnostics.call("restore", finder().restore, data.revision, data.key)

    @app.post("/api/recheck", dependencies=protected)
    def recheck(data: Recheck):
        return finder().db.diagnostics.call(
            "recheck", finder().recheck, data.revision, data.key, data.release
        )

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/assets", StaticFiles(directory=STATIC / "assets", check_dir=False))
    return app


app = create_app()
