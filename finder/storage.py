"""Single-process storage. Only one worker may own this volume at a time."""

import contextlib
import fcntl
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from cryptography.fernet import Fernet

from .alerts import Alerts
from .config import Settings
from .diagnostics import Diagnostics


class Store:
    def __init__(self, root):
        root = Path(root)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = (root / "owner.lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(
                "ChapterSift is already running on this volume. Use one replica."
            ) from None
        self.guard = threading.RLock()
        self.db = sqlite3.connect(root / "finder.sqlite", check_same_thread=False)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cache(k TEXT PRIMARY KEY, t REAL, v TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, t REAL, v TEXT NOT NULL);
        """)
        path = root / "settings.key"
        if not path.exists() and self.read("settings") is None and self.read("alerts") is None:
            with path.open("xb") as f:
                os.chmod(path, 0o600)
                f.write(Fernet.generate_key())
        self.box = Fernet(path.read_bytes())
        self.diagnostics = Diagnostics(self)
        self.alerts = Alerts(self)

    def close(self):
        self.alerts.close()
        self.db.close()
        self.lock.close()

    @contextlib.contextmanager
    def transaction(self):
        with self.guard, self.db:
            yield self.db

    def read(self, key, default=None):
        with self.guard:
            row = self.db.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
            return json.loads(row[0]) if row else default

    def write(self, **values):
        with self.transaction() as db:
            db.executemany(
                "INSERT OR REPLACE INTO kv VALUES (?,?)",
                [(k, json.dumps(v)) for k, v in values.items()],
            )

    def settings(self):
        encoded = self.read("settings")
        return (
            Settings.model_validate_json(self.box.decrypt(encoded.encode())) if encoded else None
        )

    def configure(self, cfg, books, revision):
        self.write(
            settings=self.box.encrypt(cfg.model_dump_json().encode()).decode(),
            books=books,
            revision=revision,
            job=None,
            updated=time.time(),
        )

    def cache_get(self, k, ttl):
        with self.guard:
            row = self.db.execute("SELECT t,v FROM cache WHERE k=?", (k,)).fetchone()
        if row and time.time() - row[0] < ttl:
            return json.loads(row[1]), row[0]
        return None, 0

    def cache_put(self, k, v, stamp=None):
        now = time.time()
        with self.transaction() as db:
            db.execute("DELETE FROM cache WHERE t < ?", (now - 30 * 86400,))
            db.execute(
                "INSERT OR REPLACE INTO cache VALUES (?,?,?)",
                (k, stamp or now, json.dumps(v)),
            )

    def needs_review(self, entries):
        # Check the indexed decision IDs without loading an entire reading history.
        # A notification lookup must never turn a completed search into a failure.
        with self.guard, contextlib.suppress(sqlite3.Error):
            return any(
                not self.db.execute(
                    "SELECT 1 FROM reviews WHERE id IN (?, ?) LIMIT 1", (sent, skipped)
                ).fetchone()
                for sent, skipped in entries
            )
        return False

    def history(self):
        with self.guard:
            return [
                json.loads(row[0])
                for row in self.db.execute("SELECT v FROM reviews ORDER BY t DESC")
            ]

    def record(self, row):
        row = {**row, "time": time.time()}
        with self.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO reviews VALUES (?,?,?)",
                (row["id"], row["time"], json.dumps(row)),
            )
        return row

    def restore(self, key):
        with self.transaction() as db:
            db.execute(
                "DELETE FROM reviews WHERE id=? AND json_extract(v,'$.status')='Dismissed'",
                (key,),
            )
