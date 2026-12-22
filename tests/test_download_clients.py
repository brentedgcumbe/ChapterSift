"""Transport-level simulations for the two folder-based clients."""

import json

import httpx
import pytest

from finder import clients, source
from finder.config import Problem, Settings, folder, same_folder
from finder.service import target_key

from .test_connections import BASE, HASH

PATH = "/downloads/audiobooks"
MAGNET = source.magnet({"name": "Example", "hash": HASH, "trackers": []})


def config(kind, **settings):
    values = dict(
        ll_url="http://library:5299",
        ll_key="example",
        abb_url=BASE,
        qb_url="http://client:8080",
        qb_user="example",
        qb_password="sample",
        enabled=True,
        client=kind,
        destination=PATH,
    )
    values.update(settings)
    return Settings(**values)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "/",
        "C:/",
        "books",
        "~/test",
        "/test/../books",
        "//server/books",
        "/etc/./audio",
        "/books\n",
        "/a//b",
    ],
)
def test_destination_has_to_be_absolute_and_specific(value):
    with pytest.raises(Problem):
        folder(value)


def test_folder_comparison():
    assert folder("/books/audio/") == "/books/audio" and same_folder(
        "/books/audio/", "/books/audio"
    )
    assert same_folder("D:\\Media\\Audio", "d:/media/audio")
    assert not same_folder("/books/Audio", "/books/audio")


def test_switch_client_clears_password_and_changes_recheck_target():
    old = config("qbittorrent")
    old.prepare(None)
    new = config("transmission", qb_password="")
    with pytest.raises(Problem):
        new.prepare(old)
    assert target_key(new) != target_key(old)
    assert target_key(new.model_copy(update={"destination": "/other"})) != target_key(new)
    new = config(
        "transmission", qb_user="", qb_password="", qb_url="http://example:9091/transmission/web/"
    )
    new.prepare(None)
    assert new.qb_url == "http://example:9091"
    new = config("deluge", qb_url="http://example:8112/json")
    new.prepare(None)
    assert not new.qb_user and "daemon_ref" not in new.public()
    assert new.qb_url == "http://example:8112"
    new.enabled = False
    new.prepare(None)
    assert not any((new.qb_user, new.qb_password, new.qb_url, new.destination, new.daemon_ref))


@pytest.mark.parametrize("paused", [True, False])
def test_transmission_handshake_folder_and_add(monkeypatch, paused):
    cfg = config("transmission", paused=paused)
    cfg.prepare(None)
    calls = []

    def handler(r):
        data = json.loads(r.content)
        assert r.url.path == "/transmission/rpc"
        assert r.headers["authorization"].startswith("Basic ")
        method = data["method"]
        calls.append(method)
        args = data["arguments"]
        if not r.headers.get("X-Transmission-Session-Id"):
            return httpx.Response(409, headers={"X-Transmission-Session-Id": "synthetic"})
        if method == "session-get":
            reply = {"rpc-version": 19, "version": "4.1.5"}
        elif method == "torrent-get":
            assert args["ids"] == [HASH]
            reply = {
                "torrents": [{"hashString": HASH, "status": 0, "downloadDir": PATH}]
                if "torrent-add" in calls
                else []
            }
        else:
            assert method == "torrent-add"
            assert args == {"filename": MAGNET, "paused": paused, "download-dir": PATH}
            reply = {"torrent-added": {"hashString": HASH}}
        return httpx.Response(200, json={"arguments": reply, "result": "success", "tag": 1})

    monkeypatch.setattr(
        clients, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    with clients.download_client(cfg) as remote:
        assert not remote.find(HASH)
        remote.add(MAGNET)
        assert remote.find(HASH)["route_ok"]
    assert calls == ["session-get", "session-get", "torrent-get", "torrent-add", "torrent-get"]


def test_transmission_does_not_retry_write_on_session_change(monkeypatch):
    calls = []

    def handler(r):
        method = json.loads(r.content)["method"]
        calls.append(method)
        if method == "session-get":
            return httpx.Response(
                200,
                json={
                    "arguments": {"version": "3.00", "rpc-version": 16},
                    "result": "success",
                    "tag": 1,
                },
            )
        return httpx.Response(409, headers={"X-Transmission-Session-Id": "new-session"})

    monkeypatch.setattr(
        clients, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    with clients.download_client(config("transmission")) as remote, pytest.raises(Problem):
        remote.add(MAGNET)
    assert calls == ["session-get", "torrent-add"]


@pytest.mark.parametrize("new_host", [True, False])
def test_deluge_existing_daemon_only(monkeypatch, new_host):
    cfg = config("deluge")
    cfg.prepare(None)
    calls = []

    def handler(r):
        data = json.loads(r.content)
        assert r.url.path == "/json"
        method, args = data["method"], data["params"]
        calls.append(method)
        if method == "core.add_torrent_magnet":
            assert args == [
                MAGNET,
                {"add_paused": True, "download_location": PATH, "move_completed": False},
            ]
        host = "second" if new_host and calls.count("web.get_hosts") > 1 else "first"
        value = {
            "auth.login": "sample-session",
            "web.connected": True,
            "web.get_hosts": [[host, "localhost", 58846, "example"]],
            "web.get_host_status": [host, "Connected", "2.2.0"],
            "core.get_session_state": [HASH] if "core.add_torrent_magnet" in calls else [],
            "core.add_torrent_magnet": HASH,
            "core.get_torrent_status": {
                "state": "Paused",
                "download_location": PATH,
                "move_completed": False,
            },
            "auth.delete_session": True,
        }[method]
        return httpx.Response(200, json={"result": value, "error": None, "id": data["id"]})

    monkeypatch.setattr(
        clients, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    with clients.download_client(cfg) as remote:
        assert not remote.find(HASH)
        if new_host:
            with pytest.raises(Problem, match="daemon changed"):
                remote.add(MAGNET)
        else:
            remote.add(MAGNET)
            assert remote.find(HASH)["route_ok"]
    assert calls[-1] == "auth.delete_session"
    assert "web.connect" not in calls and calls.count("core.add_torrent_magnet") == int(
        not new_host
    )
