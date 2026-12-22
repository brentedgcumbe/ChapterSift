"""Bounded search runs and explicit, individually confirmed handoffs."""

import contextlib
import hashlib
import json
import secrets
import threading
import time

from . import clients, source
from .config import CATEGORY, CLIENT_NAMES, Problem

DAY = 86400


def identity(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def result_key(cfg, book, item):
    return identity(cfg.ll_url, book["id"], item["url"], item["hash"])


def title_key(title, author):
    # Require a known author for a text match. The library ID is also
    # checked, so a correction to the metadata does not lose the warning.
    a, t = source.tokens(author), source.tokens(title)
    return identity("title", t, a) if a and t else None


def previous_submissions(history):
    index = {}
    for row in history:
        if not row["id"].startswith("send:"):
            continue
        keys = (row.get("library_ref"), title_key(row.get("book", ""), row.get("author", "")))
        blocked = row["status"] in ("Unconfirmed", "Sending")
        for key in keys:
            if not key:
                continue
            current = index.get(key)
            if current and (current["blocked"], current["time"]) >= (blocked, row["time"]):
                continue
            index[key] = {
                "blocked": blocked,
                "status": row["status"],
                "name": row.get("name", ""),
                "client": CLIENT_NAMES[row.get("client", "qbittorrent")],
                "time": row["time"],
                "check": identity(row["id"], row["status"], row["time"]),
            }
    return index


def prior_for(index, cfg, book):
    keys = (identity("library", cfg.ll_url, book["id"]), title_key(book["title"], book["author"]))
    return max(
        (index[k] for k in keys if k in index),
        default=None,
        key=lambda r: (r["blocked"], r["time"]),
    )


def target_key(cfg):
    # The original category-based queue used only the qBittorrent base URL.
    if cfg.client == "qbittorrent":
        return identity(cfg.qb_url)
    return identity(cfg.client, cfg.qb_url, cfg.destination, cfg.daemon_ref)


def cache_key(cfg, book):
    return "book:" + identity(cfg.ll_url, cfg.abb_url, book, cfg.results)


def active_items(db, cfg, book):
    entries, t = db.cache_get(cache_key(cfg, book), max(cfg.days, cfg.empty_days) * DAY)
    if time.time() - t >= (cfg.days if entries else cfg.empty_days) * DAY:
        return None, 0
    return entries, t


class Run:
    def __init__(self, db, cfg, books):
        self.db, self.cfg, self.books = db, cfg, books
        self.stop = threading.Event()
        self.ready = False
        self.state = {
            "running": True,
            "message": "Preparing search…",
            "count": 0,
            "total": len(books),
            "requests": 0,
            "cached": 0,
            "wait": 0,
            "error": False,
        }
        self.publish()

    def publish(self, **updates):
        self.state.update(updates)
        self.db.write(job=self.state)

    def check(self):
        if self.stop.is_set():
            raise Problem(
                "Search cancelled. Completed results are still available.", code="cancelled"
            )

    def page(self, url, parser, ttl):
        step = "search_detail" if parser is source.detail else "search_results"
        self.check()
        key = "page:" + url
        data, stamp = self.db.cache_get(key, ttl)
        if (
            data is not None
            and time.time() - stamp < (self.cfg.days if data else self.cfg.empty_days) * DAY
        ):
            self.db.diagnostics.record(step, "cached")
            return data, stamp
        if self.state["requests"] >= self.cfg.requests:
            raise Problem(
                "Request limit reached. Completed results were saved. Select the remaining titles to continue.",
                code="request_limit",
            )
        until = self.db.read("last_request", 0) + self.cfg.delay
        if until > time.time():
            self.publish(wait=until)
            self.stop.wait(min(self.cfg.delay, max(0, until - time.time())))
        self.check()
        self.publish(wait=0, requests=self.state["requests"] + 1)
        self.db.write(last_request=time.time())
        try:
            with clients.client() as http:
                html = clients.request(http, "AudioBookBay", "GET", url)
        except Exception as exc:
            self.db.diagnostics.failure(step, exc)
            raise
        finally:
            self.db.write(last_request=time.time())
        try:
            data = parser(html)
        except Exception as exc:
            self.db.diagnostics.failure(step, exc)
            raise
        if step == "search_detail":
            self.db.diagnostics.record(step, "ok" if data.get("hash") else "invalid_hash")
        else:
            self.db.diagnostics.record(step, "matches" if data else "no_matches")
        stamp = time.time()
        self.db.cache_put(key, data, stamp)
        return data, stamp

    def search(self, book):
        cfg = self.cfg
        entries, _ = active_items(self.db, cfg, book)
        if entries is not None:
            self.publish(cached=self.state["cached"] + 1)
            return
        previous_requests = self.state["requests"]
        ttl = cfg.days * DAY
        hits, stamp = self.page(
            source.query_url(cfg.abb_url, book),
            lambda raw: source.results(raw, cfg.abb_url, book)[:50],
            max(ttl, cfg.empty_days * DAY),
        )
        entries = []
        seen = set()
        for hit in hits[: cfg.results]:
            details, when = self.page(hit["url"], source.detail, ttl)
            stamp = min(stamp, when)
            item = {**hit, **details}
            signature = item["hash"] or item["url"]
            if signature in seen:
                continue
            seen.add(signature)
            item["strong"], item["reason"] = source.assess(book, item["name"])
            entries.append(item)
            # A later block must not erase previous work. Incomplete sets
            # remain resumable using the underlying page cache.
            self.db.cache_put("partial:" + cache_key(cfg, book), entries, stamp)
        self.db.cache_put(cache_key(cfg, book), entries, stamp)
        # An all-cache run or a previously decided edition needs no new review.
        if entries and not self.ready and self.state["requests"] > previous_requests:
            self.ready = self.db.needs_review(
                ("send:" + item["hash"], "skip:" + result_key(cfg, book, item))
                for item in entries
                if item["hash"]
            )

    def execute(self):
        alert = None
        try:
            for i, book in enumerate(self.books):
                self.check()
                self.publish(message="Searching for " + book["title"], wait=0)
                self.search(book)
                self.publish(count=i + 1)
                self.check()
            self.db.diagnostics.record(
                "search", "cached" if self.state["cached"] == len(self.books) else "ok"
            )
            self.publish(message="Search complete.", error=False)
            if self.ready:
                alert = "ready"
        except Problem as ex:
            self.db.diagnostics.failure("search", ex)
            self.publish(message=ex.message, error=True)
            if ex.code != "cancelled" and not self.stop.is_set():
                alert = "stopped"
        except Exception:
            if not self.stop.is_set():
                alert = "stopped"
            self.db.diagnostics.record("search", "internal_error")
            self.publish(
                message="Search stopped after an unexpected error. Check storage and the source page.",
                error=True,
            )
        finally:
            self.publish(running=False, wait=0)
        if alert:
            self.db.alerts.queue(alert)


class Finder:
    def __init__(self, db):
        self.db = db
        self.exclusive = threading.Lock()
        self.thread = None
        self.run = None
        last = db.read("job")
        db.diagnostics.record("service", "started")
        if last and last["running"]:
            db.diagnostics.record("search", "interrupted")
            db.write(
                job={
                    **last,
                    "running": False,
                    "error": True,
                    "wait": 0,
                    "message": "Restart interrupted the search. Choose remaining titles to resume.",
                }
            )
            db.alerts.queue("stopped")
        for row in db.history():
            if row["status"] == "Sending":
                db.diagnostics.record("approve", "unconfirmed")
                self.unknown(row)

    def close(self):
        if self.thread and self.thread.is_alive():
            self.run.stop.set()
            self.thread.join()

    @contextlib.contextmanager
    def action(self, revision):
        if not self.exclusive.acquire(blocking=False):
            raise Problem("Another action is in progress. Please wait.", 409)
        try:
            if self.thread and self.thread.is_alive():
                raise Problem("Finish or stop the current search first.", 409)
            if revision != self.db.read("revision", ""):
                raise Problem(
                    "Settings changed in another tab. Reload ChapterSift and review again.",
                    409,
                )
            yield self.db.settings()
        finally:
            self.exclusive.release()

    def settings(self, cfg, stage, revision):
        with self.action(revision) as old:
            cfg.prepare(old, stage)
            if stage == "source":
                return {"message": "Domain saved for this setup. No request sent."}
            books = self.db.diagnostics.call("library_read", clients.wanted, cfg)
            if stage == "library":
                return {"message": f"LazyLibrarian connected. Wanted audiobooks: {len(books)}."}
            message = "Search only. No download client connected."
            if cfg.enabled:
                with clients.download_client(cfg) as client:
                    if cfg.client == "qbittorrent":
                        version = {4: "client_v4", 5: "client_v5"}.get(
                            getattr(client, "major", None), "ok"
                        )
                        path = client.category()
                        message = "qBittorrent connected. Approved items will use the audiobooks category."
                        if not path:
                            message += " No category path reported. Check the effective folder in qBittorrent before starting."
                    else:
                        version = "transmission" if cfg.client == "transmission" else "deluge"
                        message = f"{CLIENT_NAMES[cfg.client]} connected. Check the folder on a paused item before starting."
                    self.db.diagnostics.record("client_check", version)
            self.db.configure(cfg, books, secrets.token_hex(12))
            return {"message": message}

    def refresh(self, revision):
        with self.action(revision) as cfg:
            if not cfg:
                raise Problem("Connect LazyLibrarian first.")
            books = self.db.diagnostics.call("library_read", clients.wanted, cfg)
            self.db.write(books=books, updated=time.time(), job=None)
            return {"message": f"Refreshed {len(books)} wanted audiobooks."}

    def start(self, revision, ids):
        with self.action(revision) as cfg:
            if not cfg or not 1 <= len(ids) <= cfg.titles or len(set(ids)) != len(ids):
                raise Problem("Select one or more unique wanted titles within your limit.")
            books = {b["id"]: b for b in self.db.read("books", [])}
            if any(k not in books for k in ids):
                raise Problem("The wanted list changed. Refresh and try again.")
            self.run = Run(self.db, cfg, [books[k] for k in ids])
            self.thread = threading.Thread(target=self.run.execute, name="search", daemon=True)
            self.thread.start()
            return {"message": "Search started."}

    def cancel(self):
        if self.run:
            self.run.stop.set()
        return {"message": "Stopping after the current request."}

    def items(self, cfg, book, revision, internal=False):
        entries, stamp = active_items(self.db, cfg, book)
        partial = False
        if entries is None:
            entries, stamp = self.db.cache_get("partial:" + cache_key(cfg, book), cfg.days * DAY)
            partial = bool(entries)
        items = []
        for item in entries or []:
            items.append(
                {
                    **{k: v for k, v in item.items() if internal or k != "trackers"},
                    "magnet": source.magnet(item) if item["hash"] and not cfg.enabled else "",
                    "id": identity(revision, book, item),
                    "key": result_key(cfg, book, item),
                }
            )
        return {**book, "searched": stamp, "items": items, "partial": partial}

    def state(self):
        with self.db.guard:
            cfg = self.db.settings()
            if not cfg:
                return {"configured": False}
            revision = self.db.read("revision")
            history = self.db.history()
            previous = previous_submissions(history)
            books = [self.items(cfg, b, revision) for b in self.db.read("books")]
            for book in books:
                prior = prior_for(previous, cfg, book)
                if prior:
                    book["prior"] = prior
                    if prior["blocked"]:
                        for item in book["items"]:
                            item["magnet"] = ""
            return {
                "configured": True,
                "settings": cfg.public(),
                "revision": revision,
                "books": books,
                "job": self.db.read("job"),
                "updated": self.db.read("updated"),
                "history": history,
            }

    def find_item(self, cfg, revision, book_id, item_id):
        if cfg:
            for b in self.db.read("books", []):
                if b["id"] == book_id:
                    for item in self.items(cfg, b, revision, internal=True)["items"]:
                        if item["id"] == item_id:
                            return b, item
        raise Problem("This result expired or changed. Select the title and search again.", 409)

    @staticmethod
    def row(book, item):
        return {
            "book": book["title"],
            "author": book["author"],
            "name": item["name"],
            "url": item["url"],
            "hash": item["hash"],
            "key": item["key"],
        }

    def dismiss(self, revision, book_id, item_id):
        with self.action(revision) as cfg:
            b, i = self.find_item(cfg, revision, book_id, item_id)
            self.db.record(
                {
                    **self.row(b, i),
                    "status": "Dismissed",
                    "id": "skip:" + i["key"],
                    "message": "Hidden from approval until restored.",
                }
            )
        return {"message": "Dismissed. Restore it from History."}

    def restore(self, revision, key):
        with self.action(revision):
            self.db.restore(key)
        return {"message": "Dismissal removed."}

    def unknown(self, row):
        name = CLIENT_NAMES[row.get("client", "qbittorrent")]
        result = self.db.record(
            {
                **row,
                "status": "Unconfirmed",
                "message": f"Check {name} before taking further action. ChapterSift will not resend this hash automatically.",
            }
        )

        self.db.alerts.queue("attention")
        return result

    def verified(self, row, found, duplicate=False):
        client = row.get("client", "qbittorrent")
        name = CLIENT_NAMES[client]
        category = client == "qbittorrent"
        status = "Already present" if duplicate else "Confirmed"
        route = "under audiobooks" if category else "in the selected folder"
        message = (
            f"Already in {name}. Nothing added." if duplicate else f"Found in {name} {route}."
        )
        correct = found.get("category") == CATEGORY if category else found.get("route_ok") is True
        warning = not correct
        if not correct:
            status = "Check category" if category else "Check folder"
            message = f"Hash found in {name}. Verify its {'category' if category else 'folder'} there. ChapterSift left the existing item in place."
        elif (
            not duplicate
            and row["paused"]
            and not str(found.get("state", "")).lower().startswith(("paused", "stopped"))
        ):
            warning = True
            message = f"Destination confirmed. Verify the paused state in {name}."
        result = self.db.record({**row, "status": status, "message": message})
        if warning and row.get("status") != "Unconfirmed":
            self.db.alerts.queue("attention")
        return result

    def approve(self, revision, book_id, item_id, paused, previous=""):
        with self.action(revision) as cfg:
            book, item = self.find_item(cfg, revision, book_id, item_id)
            if not cfg.enabled or cfg.paused != paused:
                raise Problem("Check the approved download settings and review again.")
            magnet = source.magnet(item)
            key = "send:" + item["hash"]
            history = self.db.history()
            for old in history:
                if old["id"] in (key, "skip:" + item["key"]):
                    raise Problem("This result already has a decision. Check History.", 409)
            prior = prior_for(previous_submissions(history), cfg, book)
            if prior and prior["blocked"]:
                raise Problem(
                    "This audiobook has an unresolved submission. Check History before approving another edition.",
                    409,
                    code="book_pending",
                )
            if prior and previous != prior["check"]:
                raise Problem(
                    "A previous edition is in History. Review it and confirm you want another copy.",
                    409,
                    code="book_repeat",
                )
            if book not in self.db.diagnostics.call("library_read", clients.wanted, cfg):
                raise Problem(
                    "LazyLibrarian no longer lists this exact audiobook as wanted. Refresh first.",
                    409,
                    code="not_wanted",
                )
            row = {
                **self.row(book, item),
                "id": key,
                "target": target_key(cfg),
                "library_ref": identity("library", cfg.ll_url, book["id"]),
                "client": cfg.client,
                "paused": cfg.paused,
            }
            with clients.download_client(cfg) as client:
                if cfg.client == "qbittorrent":
                    client.category()
                found = client.find(item["hash"])
                if found:
                    return self.verified(row, found, True)
                # Durable intent before the only write. Unknown outcomes stay
                # locked through a crash, restart, second click or HTTP timeout.
                self.db.record(
                    {
                        **row,
                        "status": "Sending",
                        "message": f"Waiting for {CLIENT_NAMES[cfg.client]}.",
                    }
                )
                try:
                    self.db.diagnostics.call("client_submit", client.add, magnet)
                    for interval in (0.2, 0.6, 1.0):
                        time.sleep(interval)
                        found = client.find(item["hash"])
                        if found:
                            return self.verified(row, found)
                except Exception:
                    return self.unknown(row)
                return self.unknown(row)

    def recheck(self, revision, key, release):
        with self.action(revision) as cfg:
            row = next((r for r in self.db.history() if r["id"] == key), None)
            if (
                not cfg
                or not cfg.enabled
                or not row
                or row["status"] != "Unconfirmed"
                or row["target"] != target_key(cfg)
            ):
                raise Problem(
                    "Reconnect the original download client and destination before checking this decision."
                )
            with clients.download_client(cfg) as client:
                found = client.find(row["hash"])
            if found:
                return self.verified(row, found)
            if not release:
                return {
                    "message": "Hash not found. Check the download client before clearing the hold.",
                    "absent": True,
                }
            if time.time() - row["time"] < 60:
                raise Problem("Wait one minute after submission before clearing this hold.")
            released_id = "released:" + secrets.token_hex(12)
            with self.db.transaction() as db:
                db.execute("DELETE FROM reviews WHERE id=?", (key,))
                db.execute(
                    "INSERT INTO reviews VALUES (?,?,?)",
                    (
                        released_id,
                        time.time(),
                        json.dumps(
                            {
                                **row,
                                "id": released_id,
                                "status": "Hold cleared",
                                "message": "Verified absent. Any new submission needs a new approval.",
                            }
                        ),
                    ),
                )
            return {"message": "Hold cleared. No download was sent."}
