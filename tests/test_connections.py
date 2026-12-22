"""Offline contract tests. Synthetic fixtures only."""

import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from finder import clients, source
from finder.config import Problem, Settings, abb_url, service_url

BOOK = {"title": "The Time Machine", "author": "H. G. Wells", "id": "123"}
BASE = "https://shelf.example"
HASH = "abcde12345" * 4
SEARCH = """<div id="content"><div class="post">
<div class="postTitle"><h2><a href="/abss/time-machine/">The Time Machine - H. G. Wells</a></h2></div>
<div class="postInfo">Language: English<span>Keywords: Adventure</span></div>
<div class="postContent"><p>Format: <span>M4B</span> / Bitrate: 64 Kbps<br>
File Size: <span>103</span> MBs</p></div></div></div>"""
DETAIL = f"""<div class="post"><div class="postTitle"><h1>The Time Machine – H. G. Wells</h1></div>
<p>Narrated by: Sample Actor<br>Duration: 3 hr 14 min<br>Published: 2021</p>
<table><tr><td>Tracker:</td><td>udp://tracker.example:9000/announce</td></tr>
<tr><td>Tracker:</td><td>http://localhost/announce</td></tr>
<tr><td>Tracker:</td><td>https://name:secret@host.example/announce</td></tr>
<tr><td>Info Hash:</td><td>{HASH}</td></tr></table></div>"""


def test_api_audio_not_ebook():
    data = [
        {"BookID": i, "BookName": "Sample", "AuthorName": "Author", "Status": s, "AudioStatus": a}
        for i, (a, s) in enumerate(
            [
                ("Open", "Wanted"),
                ("Wanted", "Skipped"),
                ("Snatched", "Wanted"),
                ("Wanted", "Wanted"),
            ],
            1,
        )
    ]
    assert [i["id"] for i in clients.parse_books(json.dumps({"Data": data}))] == ["2", "4"]
    assert clients.parse_books("[]") == []


@pytest.mark.parametrize(
    "raw",
    [
        "login page",
        '{"Success":false,"Error":"SECRET"}',
        '[{"Status":"Wanted"}]',
        '[{"AudioStatus":"Wanted"}]',
    ],
)
def test_bad_library_response(raw):
    with pytest.raises(Problem) as ex:
        clients.parse_books(raw)
    assert "SECRET" not in str(ex.value)


def test_readonly_post(monkeypatch):
    def mock(r):
        assert r.method == "POST"
        assert str(r.url) == "http://library:5299/sub/api"
        assert parse_qs(r.content.decode()) == {
            "cmd": ["getAllBooks"],
            "audiostatus": ["Wanted"],
            "apikey": ["safe-fixture"],
        }
        return httpx.Response(200, json=[])

    monkeypatch.setattr(
        clients, "client", lambda: httpx.Client(transport=httpx.MockTransport(mock))
    )
    assert clients.wanted(Settings(ll_url="http://library:5299/sub", ll_key="safe-fixture")) == []


@pytest.mark.parametrize(
    "bad",
    [
        "http://example.com",
        "test.example/a",
        "user:pass@site.example",
        "127.0.0.1",
        "localhost",
        "host.local",
        "host.example:9999",
        "example.com?x=1",
        "https://host.example\\@bad.example",
    ],
)
def test_reject_bad_domain(bad):
    with pytest.raises(Problem):
        abb_url(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "http://u:s@ll:5299",
        "http://test:99999",
        "http://ll/a?api=pass",
        "ftp://hello",
        "http://test\n.com",
        "http://test/../hello",
    ],
)
def test_bad_service(bad):
    with pytest.raises(Problem):
        service_url(bad, "LazyLibrarian", "/api")


def test_endpoints_and_secrets():
    assert (
        service_url("https://host.example/path/api/", "LazyLibrarian", "/api")
        == "https://host.example/path"
    )
    assert service_url("library:5299", "LazyLibrarian", "/api") == "http://library:5299"
    old = Settings(
        ll_url="http://one",
        ll_key="secret",
        qb_url="http://two",
        qb_user="owner",
        qb_password="private",
        enabled=True,
        abb_url=BASE,
    )
    copy = Settings(**old.public())
    copy.prepare(old)
    assert copy.ll_key == "secret" and copy.qb_password == "private"
    for field in ("ll_url", "qb_url", "qb_user"):
        changed = Settings(**{**old.public(), field: "elsewhere"})
        with pytest.raises(Problem):
            changed.prepare(old)


@pytest.mark.parametrize("code", [301, 302, 403, 429, 500, 503])
def test_block_redirect_http_error(code):
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(code, headers={"Location": "https://elsewhere.example"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c, pytest.raises(Problem):
        clients.request(c, "AudioBookBay", "GET", BASE)
    assert len(calls) == 1


def test_source_parse():
    assert source.query_url(BASE, BOOK) == BASE + "/?s=the+time+machine"
    result = source.results(SEARCH, BASE, BOOK)[0]
    assert (
        result["language"] == "English"
        and result["format"] == "M4B"
        and result["size"] == "103 MB"
    )
    assert result["url"] == BASE + "/abss/time-machine/"
    item = source.detail(DETAIL)
    assert item["hash"] == HASH and item["duration"] == "3 hr 14 min" and item["year"] == "2021"
    assert item["narrator"] == "Sample Actor"
    assert item["trackers"] == ["udp://tracker.example:9000/announce"]
    assert source.assess(BOOK, item["name"])[0]
    assert not source.assess(BOOK, "The Time Machine")[0]
    assert not source.assess(BOOK, "H. G. Wells: Collected Works")[0]
    item["name"] = "Gödel & the ? # +"
    magnet = source.magnet(item)
    assert " " not in magnet and parse_qs(urlsplit(magnet).query) == {
        "xt": ["urn:btih:" + HASH],
        "dn": [item["name"]],
        "tr": item["trackers"],
    }
    assert source.results("<h2>No results found</h2>", BASE, BOOK) == []


@pytest.mark.parametrize(
    "hashval",
    ["broken", "a" * 39, "a" * 41, "z" * 40, "0" * 40, HASH + "&tr=https://bad.example"],
)
def test_no_invalid_magnet(hashval):
    item = source.detail(DETAIL.replace(HASH, hashval))
    assert not item["hash"]
    with pytest.raises(Problem):
        source.magnet(item)


@pytest.mark.parametrize(
    "page",
    [
        "<html>Just a moment...</html>",
        '<script src="/challenge-platform/x"></script>',
        "login required",
        SEARCH.replace("/abss/", "//different.example/abss/"),
        SEARCH.replace("/abss/", "/wp-admin/"),
        SEARCH.replace("The Time Machine", "Unrelated"),
    ],
)
def test_stop_on_unexpected_source(page):
    with pytest.raises(Problem):
        source.results(page, BASE, BOOK)


def test_qb_api(monkeypatch):
    for version, field in (("v4.6.1", "paused"), ("v5.1.0", "stopped")):
        calls = []

        def handle(r, version=version, field=field, calls=calls):
            calls.append(r.url.path)
            assert r.headers["referer"] == "http://download:8080/"
            path = r.url.path.removeprefix("/api/v2/")
            if path == "auth/login":
                return httpx.Response(200, text="Ok.", headers={"set-cookie": "SID=fake; path=/"})
            assert "SID=fake" in r.headers["cookie"]
            if path == "app/version":
                return httpx.Response(200, text=version)
            if path == "torrents/categories":
                return httpx.Response(200, json={"audiobooks": {"savePath": "/sample"}})
            if path == "torrents/info":
                return httpx.Response(200, json=[])
            if path == "torrents/add":
                body = r.content.decode()
                assert f'name="{field}"\r\n\r\ntrue' in body
                assert 'name="category"\r\n\r\naudiobooks' in body
                assert 'name="autoTMM"\r\n\r\ntrue' in body
                assert "savepath" not in body and body.count("magnet:?") == 1
                return httpx.Response(200, text="Ok.")
            assert path == "auth/logout"
            return httpx.Response(200)

        monkeypatch.setattr(
            clients,
            "client",
            lambda handle=handle: httpx.Client(transport=httpx.MockTransport(handle)),
        )
        with clients.QB(
            Settings(qb_url="http://download:8080", qb_user="name", qb_password="password")
        ) as q:
            assert q.category()
            assert q.find(HASH) is None
            assert q.add(source.magnet(source.detail(DETAIL))) == "Ok."
        assert len(calls) == 6
