"""Operational event retention, data minimization and owner-only export."""

from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from finder import __version__, clients, diagnostics
from finder.config import Problem
from finder.diagnostics import EXPORT_LIMIT, expires_at
from finder.server import create_app
from finder.storage import Store


def epoch(text):
    return int(datetime.fromisoformat(text + "+00:00").timestamp())


@pytest.mark.parametrize(
    ("created", "expiry"),
    [
        ("2023-08-31T16:01:14", "2024-02-29T16:01:14"),
        ("2024-08-31T16:01:14", "2025-02-28T16:01:14"),
        ("2026-12-31T23:59:59", "2027-06-30T23:59:59"),
        ("2024-02-29T00:00:00", "2024-08-29T00:00:00"),
        ("2025-01-01T00:00:00", "2025-07-01T00:00:00"),
    ],
)
def test_six_calendar_months(created, expiry):
    assert expires_at(epoch(created)) == epoch(expiry)


@pytest.mark.parametrize("trigger", ["start", "write", "export", "idle"])
def test_expiry_is_exact_and_preserves_history(tmp_path, monkeypatch, trigger):
    now = epoch("2023-08-31T13:00:00")
    monkeypatch.setattr(diagnostics.time, "time", lambda: now)
    db = Store(tmp_path)
    try:
        db.record({"id": "send:sample", "status": "Confirmed"})
        db.write(owner="test", revision="unchanged")
        db.cache_put("title", {"sample": True})
        db.diagnostics.record("search", "cached")
        now = epoch("2024-02-29T12:59:59")
        assert "cached" in db.diagnostics.export("all")
        assert "cached" not in db.diagnostics.export("month")
        db.diagnostics.record("approve", "confirmed")
        now += 1
        if trigger == "start":
            db.close()
            db = Store(tmp_path)
        elif trigger == "write":
            db.diagnostics.record("refresh")
        elif trigger == "idle":
            db.diagnostics.prune()
        else:
            assert "cached" not in db.diagnostics.export("all")
        assert not db.db.execute("SELECT 1 FROM diagnostics WHERE outcome='cached'").fetchone()
        assert "confirmed" in db.diagnostics.export("all")
        assert db.history()[0]["id"] == "send:sample"
        assert db.read("owner") == "test" and db.read("revision") == "unchanged"
        assert db.db.execute("SELECT 1 FROM cache WHERE k='title'").fetchone()
    finally:
        db.close()


def test_no_free_text_in_events_or_exports(tmp_path):
    db = Store(tmp_path)
    try:
        log = db.diagnostics
        sensitive = "PRIVATE-INPUT-KEEP-OUT"
        log.record(sensitive, "ok")
        log.record("search", sensitive)
        log.failure("search", Problem(sensitive, code=sensitive, upstream_status=sensitive))
        log.failure("library_read", ValueError(sensitive))
        log.record("refresh", "access_denied", 401)
        log.record("refresh", "access_denied", 999)
        assert sensitive not in str(db.db.execute("select * from diagnostics").fetchall())
        # Existing unexpected values in storage are excluded even at export.
        db.db.execute(
            "UPDATE diagnostics SET step=? WHERE outcome='internal_error'", (sensitive,)
        )
        report = log.export("day")
        assert sensitive not in report and "999" not in report and "401" in report
    finally:
        db.close()


def test_only_export_is_bounded(tmp_path):
    db = Store(tmp_path)
    try:
        for _ in range(EXPORT_LIMIT + 1):
            db.diagnostics.record("search", "matches")
        assert db.db.execute("select count(*) from diagnostics").fetchone()[0] == EXPORT_LIMIT + 1
        report = db.diagnostics.export("all")
        assert report.count("| matches |") == EXPORT_LIMIT
        assert "newest 250" in report
    finally:
        db.close()


def test_export_is_private_and_works_during_failed_setup(tmp_path, monkeypatch):
    assert __version__ == (Path(__file__).parents[1] / "VERSION").read_text().strip()
    url = "http://localhost:18787"
    private = "test-credential-example"
    config = {"ll_url": "http://private.example:5299", "ll_key": private}
    calls = []

    def deny(request):
        calls.append(request)
        return httpx.Response(403, text=private)

    monkeypatch.setattr(
        clients, "client", lambda: httpx.Client(transport=httpx.MockTransport(deny))
    )
    with TestClient(
        create_app(tmp_path), base_url=url, headers={"Origin": url, "X-Finder": "1"}
    ) as c:
        assert c.get("/api/diagnostics").status_code == 401
        assert c.post("/api/access/create", json={"password": private}).status_code == 200
        body = {"settings": config, "stage": "library", "revision": ""}
        assert c.post("/api/settings", json=body).status_code == 400
        r = c.get("/api/diagnostics")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        assert list(r.json()) == ["text"]
        report = r.json()["text"]
        assert "library_read | access_denied | 403" in report
        assert private not in report and "private.example" not in report
        assert "http://" not in report and "5299" not in report and "cookie" not in report
        assert __version__ in report and c.get("/api/diagnostics?window=all").status_code == 200
        assert c.get("/api/diagnostics?window=bad").status_code == 422
        assert c.post("/api/logout", json={}).status_code == 200
        assert c.get("/api/diagnostics").status_code == 401
        assert len(calls) == 1


def test_log_write_failure_cannot_repeat_or_hide_a_successful_handoff(tmp_path):
    db = Store(tmp_path)
    try:
        calls = []

        def submit():
            calls.append(1)
            return {"status": "Confirmed"}

        db.db.execute("DROP TABLE diagnostics")
        assert db.diagnostics.call("approve", submit) == {"status": "Confirmed"}
        assert calls == [1]
    finally:
        db.close()


def test_idle_app_purges_expired_rows_without_requests(tmp_path, monkeypatch):
    import time

    from finder import server

    assert server.LOG_CLEANUP_SECONDS == 3600
    monkeypatch.setattr(server, "LOG_CLEANUP_SECONDS", 0.02)
    app = create_app(tmp_path)
    with TestClient(app):
        db = app.state.finder.db
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO diagnostics (created,expires,step,outcome) VALUES (0,1,'search','ok')"
            )
        for _ in range(100):
            with db.guard:
                if not db.db.execute("SELECT 1 FROM diagnostics WHERE expires=1").fetchone():
                    break
            time.sleep(0.01)
        else:
            pytest.fail("Idle cleanup did not run")
        assert db.db.execute("SELECT 1 FROM diagnostics WHERE outcome='started'").fetchone()


def test_client_rejection_does_not_store_raw_response(tmp_path):
    db = Store(tmp_path)
    try:
        response = "Fails. private-payload"
        assert db.diagnostics.call("client_submit", lambda: response) == response
        report = db.diagnostics.export("day")
        assert "client_rejected" in report and "private-payload" not in report
    finally:
        db.close()
