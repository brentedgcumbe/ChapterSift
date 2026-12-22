import time

import pytest
from fastapi.testclient import TestClient

from finder import clients, source
from finder.config import Problem, Settings
from finder.server import create_app
from finder.service import Finder, Run, cache_key
from finder.storage import Store

from .test_connections import BASE, BOOK, DETAIL, HASH, SEARCH


@pytest.fixture
def db(tmp_path):
    store = Store(tmp_path)
    yield store
    store.close()


@pytest.fixture
def cfg():
    return Settings(
        ll_url="http://library:5299",
        ll_key="library-key",
        abb_url=BASE,
        qb_url="http://download:8080",
        qb_user="test",
        qb_password="qb-secret",
        enabled=True,
    )


def simulate_run(db, cfg, monkeypatch, pages):
    calls = []

    def request(c, label, method, url, **kw):
        assert label == "AudioBookBay" and method == "GET"
        calls.append(url)
        return pages.pop(0)

    monkeypatch.setattr(clients, "request", request)
    run = Run(db, cfg, [BOOK])
    delays = []
    monkeypatch.setattr(run.stop, "wait", lambda n: delays.append(n))
    run.execute()
    return run.state, calls, delays


def test_cache_backoff_and_caps(db, cfg, monkeypatch):
    db.configure(cfg, [BOOK], "test")
    state, calls, delays = simulate_run(db, cfg, monkeypatch, [SEARCH, DETAIL])
    assert len(calls) == 2 and state["count"] == 1
    assert len(delays) == 1 and 28 <= delays[0] <= 30
    state, calls, _ = simulate_run(db, cfg, monkeypatch, [])
    assert not calls and state["cached"] == 1
    item = Finder(db).state()["books"][0]["items"][0]
    assert item["hash"] == HASH and not item["magnet"]
    cfg.enabled = False
    db.configure(cfg, [BOOK], "new")
    item = Finder(db).state()["books"][0]["items"][0]
    assert item["magnet"].startswith("magnet:?xt=urn:btih:" + HASH)


def test_resume_and_block(db, cfg, monkeypatch):
    cfg.requests = 2
    db.configure(cfg, [BOOK], "test")
    pages = SEARCH + SEARCH.replace("machine/", "machine-2/")
    state, calls, _ = simulate_run(db, cfg, monkeypatch, [pages, DETAIL])
    assert state["error"] and "limit" in state["message"] and len(calls) == 2
    assert Finder(db).state()["books"][0]["partial"]
    state, calls, _ = simulate_run(db, cfg, monkeypatch, ["<h1>CAPTCHA</h1>"])
    assert state["error"] and "block" in state["message"] and len(calls) == 1
    state, calls, _ = simulate_run(db, cfg, monkeypatch, [DETAIL.replace(HASH, "c" * 40)])
    assert not state["error"] and len(calls) == 1
    book = Finder(db).state()["books"][0]
    assert not book["partial"] and len(book["items"]) == 2


def test_empty_cache_lifetime(db, cfg, monkeypatch):
    cfg.days = 1
    db.configure(cfg, [BOOK], "test")
    simulate_run(db, cfg, monkeypatch, ["No results found"])
    with db.transaction() as conn:
        conn.execute("update cache set t=t-172800")
    state, calls, _ = simulate_run(db, cfg, monkeypatch, [])
    assert state["cached"] == 1 and not calls
    with db.transaction() as conn:
        conn.execute("update cache set t=t-172800")
    state, calls, _ = simulate_run(db, cfg, monkeypatch, ["No results found"])
    assert state["requests"] == 1 and calls


def test_cancel_and_lock(db, cfg):
    db.configure(cfg, [BOOK], "r")
    db.write(last_request=time.time())
    f = Finder(db)
    f.start("r", [BOOK["id"]])
    try:
        with pytest.raises(Problem, match="stop"):
            f.start("r", [BOOK["id"]])
        with pytest.raises(Problem):
            f.refresh("r")
    finally:
        f.cancel()
        f.close()
    assert "cancelled" in db.read("job")["message"] and db.read("job")["requests"] == 0


def test_single_instance_and_restart(tmp_path, cfg):
    s = Store(tmp_path)
    with pytest.raises(RuntimeError):
        Store(tmp_path)
    s.configure(cfg, [BOOK], "restart")
    s.record({"id": "send:" + HASH, "status": "Sending"})
    Run(s, cfg, [BOOK])
    s.close()
    s = Store(tmp_path)
    try:
        view = Finder(s).state()
        assert view["history"][0]["status"] == "Unconfirmed" and not view["job"]["running"]
        assert "qb-secret" not in str(view) and "library-key" not in str(view)
        assert s.settings() == cfg
        assert "library-key" not in s.read("settings")
    finally:
        s.close()


class FakeQB:
    def __init__(self):
        self.exists = None
        self.sends = []
        self.timeout = False
        self.missing = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def category(self):
        if self.missing:
            raise Problem("Missing category")
        return True

    def find(self, h):
        return self.exists

    def add(self, url):
        self.sends.append(url)
        if self.timeout:
            raise TimeoutError
        self.exists = {"category": "audiobooks", "hash": HASH, "state": "stoppedDL"}


@pytest.fixture
def flow(db, cfg, monkeypatch):
    qb = FakeQB()
    monkeypatch.setattr(clients, "QB", lambda c: qb)
    monkeypatch.setattr(clients, "wanted", lambda c: [BOOK])
    f = Finder(db)
    f.settings(cfg, "save", "")
    assert not qb.sends
    entry = {**source.detail(DETAIL), "url": BASE + "/abss/book/"}
    db.cache_put(cache_key(cfg, BOOK), [entry])
    state = f.state()
    item = state["books"][0]["items"][0]
    return f, qb, (state["revision"], BOOK["id"], item["id"])


def test_only_approved_hash(flow):
    f, q, args = flow
    with pytest.raises(Problem):
        f.approve(*args, False)
    with pytest.raises(Problem):
        f.approve(args[0], args[1], "untrusted", True)
    with pytest.raises(Problem):
        f.approve("old", args[1], args[2], True)
    f.dismiss(*args)
    with pytest.raises(Problem):
        f.approve(*args, True)
    f.restore(args[0], f.state()["history"][0]["id"])
    assert not q.sends
    assert f.approve(*args, True)["status"] == "Confirmed"
    with pytest.raises(Problem):
        f.approve(*args, True)
    assert len(q.sends) == 1 and HASH in q.sends[0]


def test_duplicate(flow):
    f, q, args = flow
    q.exists = {"hash": HASH, "category": "audiobooks"}
    assert f.approve(*args, True)["status"] == "Already present" and not q.sends


def test_category_or_book_missing(flow, monkeypatch):
    f, q, args = flow
    q.missing = True
    with pytest.raises(Problem):
        f.approve(*args, True)
    q.missing = False
    monkeypatch.setattr(clients, "wanted", lambda c: [])
    with pytest.raises(Problem):
        f.approve(*args, True)
    assert not q.sends


def test_uncertain_fails_closed(flow):
    f, q, args = flow
    q.timeout = True
    result = f.approve(*args, True)
    assert result["status"] == "Unconfirmed"
    with pytest.raises(Problem):
        f.approve(*args, True)
    assert f.recheck(args[0], result["id"], False)["absent"]
    with pytest.raises(Problem):
        f.recheck(args[0], result["id"], True)
    q.exists = {"hash": HASH, "category": "audiobooks", "state": "pausedDL"}
    assert f.recheck(args[0], result["id"], False)["status"] == "Confirmed"
    assert len(q.sends) == 1


def test_search_only_and_bad_ids(flow, cfg):
    f, q, args = flow
    cfg.enabled = False
    f.settings(cfg, "save", args[0])
    assert f.db.settings().qb_password == ""
    state = f.state()
    with pytest.raises(Problem):
        f.approve(state["revision"], args[1], state["books"][0]["items"][0]["id"], True)
    for ids in [[], ["absent"], [args[1], args[1]]]:
        with pytest.raises(Problem):
            f.start(state["revision"], ids)
    assert not q.sends


@pytest.mark.parametrize("host_port", [18787, 18788])
def test_auth_origin_and_credentials(tmp_path, cfg, monkeypatch, host_port):
    monkeypatch.setattr(clients, "wanted", lambda c: [BOOK])
    origin = f"http://localhost:{host_port}"
    headers = {"origin": origin, "X-Finder": "1"}
    owner = {"password": "Owner test passphrase"}
    with TestClient(create_app(tmp_path), base_url=origin, headers=headers) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/api/state").json()["owner"] is False
        assert c.post("/api/search", json={}).status_code == 401
        assert (
            c.post(
                "/api/access/create", json=owner, headers={"Origin": "https://unknown.example"}
            ).status_code
            == 403
        )
        assert c.get("/api/state", headers={"host": "unknown.example"}).status_code == 403
        assert c.post("/api/access/create", json=owner).status_code == 200
        assert c.post("/api/access/create", json=owner).status_code == 409
        cfg.enabled = False
        data = {"stage": "save", "revision": "", "settings": cfg.model_dump()}
        assert c.post("/api/settings", json=data).status_code == 200
        view = c.get("/api/state")
        assert "library-key" not in view.text and "qb-secret" not in view.text
        assert view.json()["books"][0]["id"] == BOOK["id"]
        for payload in [
            {},
            {"revision": "", "book_id": "123", "item_id": "fake", "paused": True},
            {"confirm": "approve-one", "magnet": "fake"},
        ]:
            assert c.post("/api/approve", json=payload).status_code == 422
        bad = c.post("/api/settings", json={**data, "secret": "secret-body"})
        assert bad.status_code == 422 and "secret-body" not in bad.text
        assert c.post("/api/logout", json={}).status_code == 200
        assert "books" not in c.get("/api/state").json()
        assert c.post("/api/access/login", json=owner).status_code == 200


def test_proxy_requires_local_setup(tmp_path):
    domain = "https://books.example"
    with TestClient(
        create_app(tmp_path, domain), base_url=domain, headers={"Origin": domain, "X-Finder": "1"}
    ) as c:
        assert (
            c.post("/api/access/create", json={"password": "Temporary sample"}).status_code == 403
        )
        assert c.get("/api/state").json()["local"] is False


def another_edition(finder, cfg, book=BOOK):
    new = {**source.detail(DETAIL.replace(HASH, "d" * 40)), "url": BASE + "/abss/alternate/"}
    finder.db.cache_put(cache_key(cfg, book), [new])
    return finder.state()["books"][0]


def test_known_title_needs_current_acknowledgment_even_after_restart(flow):
    f, q, args = flow
    f.approve(*args, True)
    q.exists = None
    f = Finder(f.db)
    book = another_edition(f, f.db.settings())
    other = (args[0], book["id"], book["items"][0]["id"], True)
    assert not book["prior"]["blocked"]
    for previous in ("", "old-confirmation"):
        with pytest.raises(Problem, match="previous edition"):
            f.approve(*other, previous)
    assert len(q.sends) == 1
    f.approve(*other, book["prior"]["check"])
    assert len(q.sends) == 2 and "d" * 40 in q.sends[-1]
    with pytest.raises(Problem, match="already has a decision"):
        f.approve(*other, book["prior"]["check"])


def test_unconfirmed_work_is_held_across_editions_and_clients(flow):
    f, q, args = flow
    q.timeout = True
    assert f.approve(*args, True)["status"] == "Unconfirmed"
    cfg = f.db.settings()
    cfg.client = "transmission"
    cfg.destination = "/downloads/books"
    f.db.configure(cfg, [BOOK], "new")
    book = another_edition(f, cfg)
    assert book["prior"]["blocked"]
    with pytest.raises(Problem, match="unresolved"):
        f.approve("new", book["id"], book["items"][0]["id"], True, book["prior"]["check"])
    with pytest.raises(Problem, match="original"):
        f.recheck("new", "send:" + HASH, False)
    assert len(q.sends) == 1


def test_book_warning_follows_id_or_normalized_title_and_author(flow):
    f, q, args = flow
    f.approve(*args, True)
    cfg = f.db.settings()
    for changed, expected in [
        ({"title": "Corrected title"}, True),
        ({"title": "THE Time-Machine", "id": "new"}, True),
        ({"author": "Other author", "id": "other"}, False),
        ({"author": "", "id": "blank"}, False),
    ]:
        f.db.configure(cfg, [{**BOOK, **changed}], "r")
        assert ("prior" in f.state()["books"][0]) == expected


def test_misrouted_folder_is_distinct_from_confirmed(flow):
    f, _, _ = flow
    row = {"id": "send:sample", "client": "transmission", "paused": True}
    assert f.verified(row, {"route_ok": False, "state": "stopped"})["status"] == "Check folder"
