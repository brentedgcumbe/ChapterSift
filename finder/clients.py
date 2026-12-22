"""Minimal remote API clients. Credentials stay out of URLs, logs and UI errors."""

import contextlib
import hashlib
import json
import re
import time

import httpx

from . import __version__
from .config import CATEGORY, Problem, same_folder


def client():
    return httpx.Client(
        timeout=httpx.Timeout(15, connect=7),
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": f"ChapterSift/{__version__}", "Accept-Encoding": "identity"},
    )


def request(c, label, method, url, *, limit=2_000_000, negotiate=False, **kw):
    start = time.monotonic()
    try:
        with c.stream(method, url, **kw) as res:
            if res.status_code == 409 and negotiate and label == "Transmission":
                token = res.headers.get("X-Transmission-Session-Id", "")
                if not re.fullmatch(r"[!-~]{1,256}", token):
                    raise Problem(
                        "Transmission did not return a valid session header.",
                        code="client_format",
                    )
                c.headers["X-Transmission-Session-Id"] = token
                return None
            if res.status_code in (401, 403, 429, 503) and label == "AudioBookBay":
                raise Problem(
                    f"AudioBookBay blocked or limited the request (HTTP {res.status_code}). Search stopped. Check the site manually before trying later.",
                    code="blocked",
                    upstream_status=res.status_code,
                )
            if res.is_redirect:
                raise Problem(
                    f"{label} redirected the request. Check the exact service URL. ChapterSift did not follow it.",
                    code="redirect",
                    upstream_status=res.status_code,
                )
            if res.status_code in (401, 403):
                raise Problem(
                    f"{label} denied access. Check credentials and Web UI access from the container.",
                    code="access_denied",
                    upstream_status=res.status_code,
                )
            if res.status_code != 200:
                raise Problem(
                    f"{label} returned HTTP {res.status_code}. Check its address and settings.",
                    code="http_error",
                    upstream_status=res.status_code,
                )
            out = bytearray()
            for data in res.iter_bytes(chunk_size=65536):
                if len(out) + len(data) > limit or time.monotonic() - start > 35:
                    raise Problem(
                        f"{label} response was too large or too slow. Request stopped.",
                        code="response_limit",
                        upstream_status=res.status_code,
                    )
                out.extend(data)
            if (
                label == "AudioBookBay"
                and "html" not in res.headers.get("content-type", "").lower()
            ):
                raise Problem(
                    "AudioBookBay returned a non-HTML response. Search stopped.",
                    code="not_html",
                    upstream_status=res.status_code,
                )
            return out.decode("utf-8-sig", errors="replace")
    except (httpx.HTTPError, OSError, ValueError, UnicodeError) as exc:
        raise Problem(
            f"Could not reach {label}. Check the address, port, Docker network and TLS certificate. Inside Docker, localhost means ChapterSift itself.",
            code="timeout" if isinstance(exc, httpx.TimeoutException) else "connection_failed",
        ) from None


def parse_json(raw, label):
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise Problem(
            f"{label} returned an unexpected response. Check the API address and login settings.",
            code="invalid_json",
        ) from None


def parse_books(raw):
    data = parse_json(raw, "LazyLibrarian")
    if isinstance(data, dict):
        if data.get("Success") is False or data.get("error"):
            raise Problem(
                "LazyLibrarian rejected the request. Check that its API is enabled and the read-only key is correct.",
                code="library_rejected",
            )
        data = data.get("Data", data.get("data", data.get("books")))
    if not isinstance(data, list):
        raise Problem(
            "Expected a book list from LazyLibrarian. Check the API key and installed version.",
            code="library_format",
        )
    books = {}
    for row in data:
        if not isinstance(row, dict):
            raise Problem(
                "LazyLibrarian returned an unexpected book record.", code="library_format"
            )
        rec = {k.lower(): str(v or "").strip() for k, v in row.items()}
        if "audiostatus" not in rec:
            raise Problem(
                "LazyLibrarian did not return AudioStatus. No ebook records were imported.",
                code="library_format",
            )
        if rec["audiostatus"].casefold() != "wanted":
            continue
        key, title, author = (
            rec.get("bookid"),
            rec.get("bookname"),
            rec.get("authorname", ""),
        )
        if not key or not title or len(key) > 256 or max(len(title), len(author)) > 1000:
            raise Problem(
                "A wanted book needs a valid BookID and BookName. Check the LazyLibrarian response.",
                code="library_format",
            )
        books[key] = {"id": key, "title": title, "author": author}
    return sorted(books.values(), key=lambda b: b["title"].casefold())


def wanted(cfg):
    with client() as c:
        raw = request(
            c,
            "LazyLibrarian",
            "POST",
            cfg.ll_url + "/api",
            data={"apikey": cfg.ll_key, "cmd": "getAllBooks", "audiostatus": "Wanted"},
            limit=40_000_000,
        )
    return parse_books(raw)


class QB:
    def __init__(self, cfg):
        self.cfg = cfg
        self.base = cfg.qb_url + "/api/v2/"
        self.http = client()
        self.http.headers.update({"Referer": cfg.qb_url + "/"})

    def call(self, path, method="GET", **kw):
        return request(self.http, "qBittorrent", method, self.base + path, **kw).strip()

    def __enter__(self):
        try:
            result = self.call(
                "auth/login",
                "POST",
                data={"username": self.cfg.qb_user, "password": self.cfg.qb_password},
            )
            if result != "Ok.":
                raise Problem(
                    "qBittorrent login failed. Verify the Web UI username and password before trying again.",
                    code="client_login",
                )
            version = self.call("app/version")
            match = re.match(r"^v?([45])\.(\d+)", version)
            if not match or match.groups() == ("4", "0"):
                raise Problem(
                    "Expected qBittorrent 4.1–4.6 or 5.x with Web API v2.", code="client_version"
                )
            self.major = int(match[1])
            return self
        except Exception:
            self.http.close()
            raise

    def __exit__(self, *exc):
        with contextlib.suppress(Problem):
            self.call("auth/logout", "POST")
        self.http.close()

    def category(self):
        categories = parse_json(self.call("torrents/categories"), "qBittorrent")
        if not isinstance(categories, dict) or CATEGORY not in categories:
            raise Problem(
                "The audiobooks category is missing in qBittorrent. Check its name and download folder there first.",
                code="category_missing",
            )
        return bool(
            isinstance(categories[CATEGORY], dict) and categories[CATEGORY].get("savePath")
        )

    def find(self, infohash):
        rows = parse_json(self.call("torrents/info", params={"hashes": infohash}), "qBittorrent")
        if not isinstance(rows, list) or any(
            not isinstance(r, dict) or str(r.get("hash", "")).lower() != infohash for r in rows
        ):
            raise Problem(
                "Could not verify the qBittorrent duplicate check. Inspect the Web UI first.",
                code="client_format",
            )
        return rows[0] if rows else None

    def add(self, magnet):
        fields = {
            "urls": magnet,
            "category": CATEGORY,
            "autoTMM": "true",
            "stopped" if self.major == 5 else "paused": str(self.cfg.paused).lower(),
        }
        # A single multipart form, no client-supplied paths, no retries.
        return self.call("torrents/add", "POST", files={k: (None, v) for k, v in fields.items()})


def download_client(cfg):
    if cfg.client == "transmission":
        return Transmission(cfg)
    if cfg.client == "deluge":
        return Deluge(cfg)
    return QB(cfg)


class Transmission:
    """Transmission 3/4 RPC. Only a read-only session handshake can negotiate twice."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.url = cfg.qb_url + "/transmission/rpc"
        self.http = client()
        if cfg.qb_user:
            self.http.auth = httpx.BasicAuth(cfg.qb_user, cfg.qb_password)

    def call(self, method, args, handshake=False):
        data = {"method": method, "arguments": args, "tag": 1}
        body = request(
            self.http, "Transmission", "POST", self.url, json=data, negotiate=handshake
        )
        if body is None and handshake:
            body = request(self.http, "Transmission", "POST", self.url, json=data)
        obj = parse_json(body, "Transmission")
        if (
            not isinstance(obj, dict)
            or obj.get("tag") != 1
            or obj.get("result") != "success"
            or not isinstance(obj.get("arguments"), dict)
        ):
            raise Problem(
                "Transmission could not confirm the RPC response. Check the client and its RPC URL.",
                code="client_format",
            )
        return obj["arguments"]

    def __enter__(self):
        try:
            session = self.call(
                "session-get", {"fields": ["version", "rpc-version"]}, handshake=True
            )
            version = re.match(r"^([34])\.", str(session.get("version", "")))
            if not version or not isinstance(session.get("rpc-version"), int):
                raise Problem(
                    "Use Transmission 3 or 4 with its RPC interface enabled.",
                    code="client_version",
                )
            self.major = int(version[1])
            return self
        except Exception:
            self.http.close()
            raise

    def __exit__(self, *exc):
        self.http.close()

    def find(self, digest):
        rows = self.call(
            "torrent-get", {"ids": [digest], "fields": ["hashString", "downloadDir", "status"]}
        ).get("torrents")
        if (
            not isinstance(rows, list)
            or len(rows) > 1
            or (
                rows
                and (
                    not isinstance(rows[0], dict)
                    or str(rows[0].get("hashString", "")).lower() != digest
                )
            )
        ):
            raise Problem(
                "Transmission returned an unexpected hash check. Inspect the client first.",
                code="client_format",
            )
        if not rows:
            return None
        row = rows[0]
        return {
            "hash": digest,
            "route_ok": same_folder(row.get("downloadDir"), self.cfg.destination),
            "state": "stopped" if row.get("status") == 0 else "running",
        }

    def add(self, magnet):
        reply = self.call(
            "torrent-add",
            {"filename": magnet, "download-dir": self.cfg.destination, "paused": self.cfg.paused},
        )
        if not isinstance(reply.get("torrent-added", reply.get("torrent-duplicate")), dict):
            raise Problem(
                "Transmission did not confirm the add. Check the client before doing anything else.",
                code="client_rejected",
            )


class Deluge:
    """Use an already connected Deluge Web host. Never switch or start daemons."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.http = client()
        self.url = cfg.qb_url + "/json"
        self.request_id = 0
        self.active = False

    def call(self, method, *args):
        self.request_id += 1
        body = request(
            self.http,
            "Deluge",
            "POST",
            self.url,
            json={"method": method, "params": list(args), "id": self.request_id},
            limit=8_000_000 if method == "core.get_session_state" else 2_000_000,
        )
        result = parse_json(body, "Deluge")
        if (
            not isinstance(result, dict)
            or result.get("id") != self.request_id
            or result.get("error") is not None
            or "result" not in result
        ):
            raise Problem(
                "Deluge did not confirm the request. Check the web password and the connected daemon.",
                code="client_format",
            )
        return result["result"]

    def check_daemon(self):
        if self.call("web.connected") is not True:
            raise Problem(
                "Connect to the intended daemon in Deluge Web, then test again. ChapterSift will not switch it.",
                code="daemon_offline",
            )
        hosts = self.call("web.get_hosts")
        if not isinstance(hosts, list) or not 1 <= len(hosts) <= 32:
            raise Problem(
                "Could not identify the active Deluge daemon. Check the Web host list.",
                code="client_format",
            )
        for host in hosts:
            if not isinstance(host, list) or len(host) < 3 or not isinstance(host[0], str):
                raise Problem("Unexpected Deluge Web host list.", code="client_format")
            status = self.call("web.get_host_status", host[0])
            if (
                isinstance(status, list)
                and len(status) >= 3
                and status[0] == host[0]
                and status[1] == "Connected"
            ):
                if not str(status[2]).startswith("2."):
                    raise Problem("Use a connected Deluge 2 daemon.", code="client_version")
                ref = hashlib.sha256(json.dumps(host[:3]).encode()).hexdigest()
                if self.cfg.daemon_ref and self.cfg.daemon_ref != ref:
                    raise Problem(
                        "The active Deluge daemon changed. Check the connection and save Settings again.",
                        code="daemon_changed",
                    )
                self.cfg.daemon_ref = ref
                return
        raise Problem(
            "Choose a connected daemon in Deluge Web, then test again.", code="daemon_offline"
        )

    def __enter__(self):
        try:
            if not self.call("auth.login", self.cfg.qb_password):
                raise Problem(
                    "Deluge Web login failed. Check the Web UI password.", code="client_login"
                )
            self.active = True
            self.check_daemon()
            return self
        except Exception:
            self.__exit__()
            raise

    def __exit__(self, *exc):
        if self.active:
            with contextlib.suppress(Problem):
                self.call("auth.delete_session")
        self.http.close()

    def find(self, digest):
        ids = self.call("core.get_session_state")
        if not isinstance(ids, list) or not all(
            isinstance(h, str) and re.fullmatch(r"[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?", h)
            for h in ids
        ):
            raise Problem(
                "Deluge returned an unexpected list of torrent identifiers.", code="client_format"
            )
        if not any(h.lower() == digest for h in ids):
            return None
        row = self.call(
            "core.get_torrent_status",
            digest,
            ["state", "download_location", "move_completed", "move_completed_path"],
        )
        if not isinstance(row, dict) or "state" not in row:
            raise Problem(
                "Deluge did not return the item's state. Check the client first.",
                code="client_format",
            )
        path = (
            row.get("move_completed_path")
            if row.get("move_completed")
            else row.get("download_location")
        )
        return {
            "hash": digest,
            "route_ok": same_folder(path, self.cfg.destination),
            "state": row["state"],
        }

    def add(self, magnet):
        self.check_daemon()
        added = self.call(
            "core.add_torrent_magnet",
            magnet,
            {
                "add_paused": self.cfg.paused,
                "download_location": self.cfg.destination,
                "move_completed": False,
            },
        )
        if not isinstance(added, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", added):
            raise Problem(
                "Deluge did not confirm the add. Check the client before doing anything else.",
                code="client_rejected",
            )
