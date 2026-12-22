"""The only delivery targets used by these tests are loopback receivers."""

import contextlib
import json
import socketserver
import subprocess
import threading
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import pytest
from fastapi.testclient import TestClient

from finder import alerts
from finder.alerts import AlertSettings, AlertUpdate, deliver
from finder.config import Problem, Settings
from finder.server import create_app
from finder.service import Finder, Run
from finder.storage import Store

from .test_connections import BASE, BOOK, DETAIL, HASH, SEARCH
from .test_workflow import simulate_run

SMTP = {
    "mode": "smtp",
    "host": "127.0.0.1",
    "sender": "alerts@example.org",
    "recipient": "reader@example.org",
}
PRIVATE = "example-key-for-a-test"
URL = "apprises://alerts.example.org/" + PRIVATE


class CaptureAPI(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.server.received.append(
            (self.path, self.headers.get("X-Apprise-Config-ID"), parse_qs(body))
        )
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(b"{}")


class CaptureSMTP(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        self.wfile.write(b"220 localhost SMTP\r\n")
        while line := self.rfile.readline():
            cmd = line.split(b" ", 1)[0].strip().upper()
            if cmd == b"DATA":
                self.wfile.write(b"354 begin\r\n")
                data = []
                while part := self.rfile.readline():
                    if part == b".\r\n":
                        break
                    data.append(part)
                self.server.received.append(
                    BytesParser(policy=policy.default).parsebytes(b"".join(data))
                )
            elif cmd == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            self.wfile.write(b"250 OK\r\n")


@contextlib.contextmanager
def sink(handler):
    cls = HTTPServer if handler is CaptureAPI else socketserver.TCPServer
    with cls(("127.0.0.1", 0), handler) as server:
        server.received = []
        server.status = 200
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture
def store(tmp_path):
    db = Store(tmp_path)
    yield db
    db.close()


def test_apprise_api_with_local_receiver(store):
    with sink(CaptureAPI) as server:
        uri = f"apprise://127.0.0.1:{server.server_address[1]}/{PRIVATE}"
        settings = AlertSettings(mode="url", url=uri, stopped=False)
        update = AlertUpdate(settings=settings, revision="")
        service = store.alerts
        assert service.public()["settings"]["mode"] == "off"
        assert "Test sent" in service.update(update, True)["message"]
        assert store.read("alerts") is None
        assert service.update(update, False)["settings"]["has_url"]
        assert len(server.received) == 1
        service.queue("stopped")
        service.queue("ready")
        service.queue("attention")
        service.executor.submit(lambda: None).result(timeout=15)
        assert len(server.received) == 3
        for (path, key, data), event in zip(
            server.received, ("test", "ready", "attention"), strict=True
        ):
            title, body, level = alerts.MESSAGES[event]
            assert (path, key) == ("/notify", PRIVATE)
            assert data == {"title": ["ChapterSift · " + title], "body": [body], "type": [level]}
        server.status = 503
        revision = service.public()["revision"]
        with pytest.raises(Problem, match="Test delivery failed"):
            service.update(
                AlertUpdate(revision=revision, settings=AlertSettings(mode="url")), True
            )
        assert len(server.received) == 4
        assert service.read() == (revision, settings)
        log = store.diagnostics.export("day")
        assert "alert_test | delivery_failed" in log and "alert_ready | ok" in log
        for value in (log, str(store.read("alerts")), str(service.public())):
            assert PRIVATE not in value and "127.0.0.1" not in value


def test_smtp_on_loopback_and_no_silent_tls_downgrade():
    with sink(CaptureSMTP) as server:
        cfg = AlertSettings(**SMTP, port=server.server_address[1], security="insecure")
        assert deliver(cfg, "validate") and not server.received
        assert deliver(cfg, "test")
        assert len(server.received) == 1
        msg = server.received[0]
        assert msg["From"].addresses[0].addr_spec == cfg.sender
        assert msg["To"].addresses[0].addr_spec == cfg.recipient
        assert "Test alert" in msg["Subject"]
        assert alerts.MESSAGES["test"][1] in msg.get_body().get_content()
        assert not list(msg.iter_attachments())
        cfg.security = "starttls"
        assert not deliver(cfg, "test")
        assert len(server.received) == 1


def test_private_alert_routes_and_stale_edits(tmp_path, monkeypatch):
    origin = "http://localhost:18787"
    app = create_app(tmp_path)
    attempts = []
    monkeypatch.setattr(
        alerts, "deliver", lambda cfg, event: attempts.append((cfg, event)) or True
    )
    with TestClient(app, base_url=origin, headers={"Origin": origin, "X-Finder": "1"}) as c:
        payload = {"revision": "", "settings": {"mode": "url", "url": URL}}
        for path in ("save", "test"):
            assert c.post("/api/alerts/" + path, json=payload).status_code == 401
        assert c.get("/api/alerts").status_code == 401
        assert c.post("/api/access/create", json={"password": PRIVATE}).is_success
        assert (
            c.post(
                "/api/alerts/test", headers={"Origin": "https://example.org"}, json=payload
            ).status_code
            == 403
        )
        assert not attempts
        saved = c.post("/api/alerts/save", json=payload)
        assert saved.is_success and PRIVATE not in saved.text
        assert c.post("/api/alerts/save", json=payload).status_code == 409
        before = c.get("/api/alerts")
        assert PRIVATE not in before.text and "no-store" == before.headers["cache-control"]
        assert "has_url" not in c.get("/api/state").text
        revision = before.json()["revision"]
        assert c.post(
            "/api/alerts/test", json={"revision": revision, "settings": {"mode": "url"}}
        ).is_success
        assert [(cfg.url, event) for cfg, event in attempts] == [(URL, "validate"), (URL, "test")]
        off = c.post("/api/alerts/save", json={"revision": revision, "settings": {"mode": "off"}})
        assert off.is_success and not off.json()["settings"]["has_url"]
        assert app.state.finder.db.alerts.read()[1].url == ""
        assert PRIVATE not in c.get("/api/diagnostics").text
        assert c.post("/api/logout", json={}).is_success
        assert c.get("/api/alerts").status_code == 401


@pytest.mark.parametrize(
    "url",
    [
        "",
        "file:///tmp/source",
        "dbus://local",
        "mailto://user:pass@example.org",
        "https://alerts.example.org",
        URL + "?verify=no",
        URL + "?%76erify=false",
        URL + "?attach=local",
        URL + "?pgppub=local",
        URL + "?redirects=yes",
        URL + "%0Abad",
        URL + "\n" + URL,
        URL + "," + URL,
        URL + "#more",
    ],
)
def test_reject_unusable_or_unsafe_destinations(url):
    with pytest.raises(Problem) as exc:
        AlertSettings(mode="url", url=url).prepare(AlertSettings())
    assert PRIVATE not in str(exc.value)


def test_secure_mail_url_must_keep_encryption():
    cfg = AlertSettings(
        mode="url", url="mailtos://alerts:sample@example.org/reader@example.org?mode=insecure"
    )
    assert not deliver(cfg.prepare(AlertSettings()), "validate")


@pytest.mark.parametrize(
    "change",
    [{"host": "other.example.org"}, {"port": 465}, {"username": "another"}, {"security": "ssl"}],
)
def test_saved_password_scoped_to_server_and_login(change):
    old = AlertSettings(**SMTP, username="owner", password=PRIVATE)
    new = {**SMTP, "username": "owner"}
    assert AlertSettings(**new).prepare(old).password == PRIVATE
    assert PRIVATE not in str(old.public())
    with pytest.raises(Problem):
        AlertSettings(**{**new, **change}).prepare(old)


@pytest.mark.parametrize(
    "change",
    [
        {"sender": "bad\nFrom: a@example.org"},
        {"recipient": "a@b.org,other@example.org"},
        {"username": "owner", "password": "secret", "security": "insecure"},
        {"host": "https://smtp.example.org"},
        {"ready": False, "attention": False, "stopped": False},
    ],
)
def test_invalid_smtp_input(change):
    with pytest.raises(Problem):
        AlertSettings(**{**SMTP, **change}).prepare(AlertSettings())


def test_credentials_persist_privately_across_restart(tmp_path):
    db = Store(tmp_path)
    cfg = AlertSettings(**SMTP, username="operator", password=PRIVATE)
    try:
        saved = db.alerts.update(AlertUpdate(revision="", settings=cfg), False)
        assert saved["settings"]["has_password"] and PRIVATE not in str(saved)
        assert PRIVATE not in str(db.read("alerts"))
    finally:
        db.close()
    db = Store(tmp_path)
    try:
        assert db.alerts.read() == (saved["revision"], cfg)
        assert db.alerts.public()["settings"]["has_password"]
        assert PRIVATE not in db.diagnostics.export("all")
    finally:
        db.close()


def test_only_fresh_and_undecided_results_notify(store, monkeypatch):
    events = []
    monkeypatch.setattr(store.alerts, "queue", events.append)
    cfg = Settings(ll_url="http://library:5299", abb_url=BASE)
    store.configure(cfg, [BOOK], "test")
    simulate_run(store, cfg, monkeypatch, [SEARCH, DETAIL])
    simulate_run(store, cfg, monkeypatch, [])
    assert events == ["ready"]
    f = Finder(store)
    item = f.state()["books"][0]["items"][0]
    f.dismiss("test", BOOK["id"], item["id"])
    with store.transaction() as db:
        db.execute("DELETE FROM cache")
    simulate_run(store, cfg, monkeypatch, [SEARCH, DETAIL])
    with store.transaction() as db:
        db.execute("DELETE FROM cache")
    simulate_run(store, cfg, monkeypatch, ["No results found"])
    cancelled = Run(store, cfg, [BOOK])
    cancelled.stop.set()
    cancelled.execute()
    assert events == ["ready"]
    with store.transaction() as db:
        db.execute("DELETE FROM cache")
    simulate_run(store, cfg, monkeypatch, ["<h1>CAPTCHA</h1>"])
    assert events == ["ready", "stopped"]


def test_warning_is_sent_after_decision_and_not_repeated_on_recheck(store, monkeypatch):
    f = Finder(store)
    events = []

    def capture(event):
        events.append((event, store.history()[0]["status"]))

    monkeypatch.setattr(store.alerts, "queue", capture)
    row = {"id": "send:" + HASH, "hash": HASH, "paused": True}
    held = f.unknown(row)
    f.verified(held, {"category": "elsewhere"})
    f.verified(row, {"category": "audiobooks", "state": "pausedDL"})
    assert events == [("attention", "Unconfirmed")]
    f.verified(row, {"category": "audiobooks", "state": "downloading"})
    f.verified(row, {"category": "elsewhere"})
    assert events[-2:] == [("attention", "Confirmed"), ("attention", "Check category")]


def test_blocked_provider_never_retries_or_replays_old_queue(store, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    attempts = []

    def block(cfg, event):
        if event == "validate":
            return True
        attempts.append(event)
        entered.set()
        release.wait(4)
        return False

    monkeypatch.setattr(alerts, "deliver", block)
    svc = store.alerts
    svc.queue("ready")
    assert not attempts
    reply = svc.update(
        AlertUpdate(revision="", settings=AlertSettings(mode="url", url=URL)), False
    )
    try:
        svc.queue("ready")
        assert entered.wait(3)
        for _ in range(6):
            svc.queue("stopped")
        assert "queue_full" in store.diagnostics.export("all")
        svc.update(AlertUpdate(revision=reply["revision"], settings=AlertSettings()), False)
    finally:
        release.set()
    svc.executor.submit(lambda: None).result(timeout=6)
    assert attempts == ["ready"]
    assert "alert_ready | delivery_failed" in store.diagnostics.export("all")


def test_secret_transport_and_hard_timeout(monkeypatch):
    def hang(args, **kwargs):
        assert PRIVATE not in repr(args)
        assert json.loads(kwargs["input"])["url"] == URL
        assert kwargs["stdout"] == kwargs["stderr"] == subprocess.DEVNULL
        assert kwargs["timeout"] == 15
        raise subprocess.TimeoutExpired(args, 15)

    monkeypatch.setattr(subprocess, "run", hang)
    assert not deliver(AlertSettings(mode="url", url=URL), "test")


def test_stop_during_last_request_is_quiet(store, monkeypatch):
    events = []
    cfg = Settings(ll_url="http://library:5299", abb_url=BASE)
    store.configure(cfg, [BOOK], "sample")
    run = Run(store, cfg, [BOOK])

    def finish_after_stop(_):
        run.ready = True
        run.stop.set()

    monkeypatch.setattr(run, "search", finish_after_stop)
    monkeypatch.setattr(store.alerts, "queue", events.append)
    run.execute()
    assert not run.state["running"] and "cancelled" in run.state["message"]
    assert not events


def test_alert_state_damage_cannot_change_search_result(store, monkeypatch):
    cfg = Settings(ll_url="http://library:5299", abb_url=BASE)
    store.configure(cfg, [BOOK], "test")
    store.write(alerts={"revision": "abc", "data": "malformed"})
    state, _, _ = simulate_run(store, cfg, monkeypatch, [SEARCH, DETAIL])
    assert not state["error"] and state["count"] == 1
    assert Finder(store).state()["books"][0]["items"][0]["hash"] == HASH
