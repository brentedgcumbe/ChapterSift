"""A separate operational log with a closed vocabulary and a six-month lifetime.

No request payload, settings, raw error, book, account or torrent fields enter
this table. Recheck the vocabulary at export too. Logging must never change the
result of an operation, especially after the download client was contacted.
"""

import calendar
import contextlib
import platform
import sqlite3
import sys
import time
from datetime import UTC, datetime

from . import __version__
from .config import Problem

STEPS = frozenset(
    """
service setup_library setup_source setup_save library_read refresh
search_start search search_results search_detail search_stop
client_check client_submit approve dismiss restore recheck
alert_test alert_settings alert_ready alert_stopped alert_attention
""".split()
)
OUTCOMES = frozenset(
    """
ok started interrupted cancelled cached no_matches matches
enabled disabled delivery_failed queue_full
invalid_input conflict not_wanted invalid_hash request_limit
blocked redirect access_denied http_error response_limit not_html
timeout connection_failed invalid_json library_rejected library_format
source_challenge source_format unexpected_result client_login client_version
category_missing client_format client_rejected confirmed already_present category_mismatch
unconfirmed hold_cleared absent internal_error client_v4 client_v5 transmission deluge daemon_offline daemon_changed folder_mismatch book_pending book_repeat
""".split()
)
HANDOFF = {
    "Confirmed": "confirmed",
    "Already present": "already_present",
    "Check category": "category_mismatch",
    "Check folder": "folder_mismatch",
    "Unconfirmed": "unconfirmed",
    "Hold cleared": "hold_cleared",
}
EXPORT_LIMIT = 250
WINDOWS = {"day": 1, "week": 7, "month": 30, "all": None}


def expires_at(timestamp):
    """Six calendar months in UTC, clamping to the target month's last day."""
    dt = datetime.fromtimestamp(timestamp, UTC)
    year, month = divmod(dt.year * 12 + dt.month - 1 + 6, 12)
    month += 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return int(dt.replace(year=year, month=month, day=day).timestamp())


def clean_event(step, outcome, http):
    if step not in STEPS or outcome not in OUTCOMES:
        return None
    if type(http) is not int or not 100 <= http <= 599:
        http = None
    return step, outcome, http


class Diagnostics:
    def __init__(self, store):
        self.store = store
        with store.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS diagnostics (
                  event_id INTEGER PRIMARY KEY, created INTEGER NOT NULL,
                  expires INTEGER NOT NULL, step TEXT NOT NULL,
                  outcome TEXT NOT NULL, http INTEGER
                );
                CREATE INDEX IF NOT EXISTS diagnostics_expiry ON diagnostics(expires);
            """)
        self.prune()

    def prune(self):
        with self.store.transaction() as db:
            db.execute("DELETE FROM diagnostics WHERE expires <= ?", (int(time.time()),))

    def record(self, step, outcome="ok", http=None):
        fields = clean_event(step, outcome, http)
        if fields is None:
            return
        with contextlib.suppress(sqlite3.Error):
            stamp = int(time.time())
            with self.store.transaction() as db:
                db.execute("DELETE FROM diagnostics WHERE expires <= ?", (stamp,))
                db.execute(
                    "INSERT INTO diagnostics(created,expires,step,outcome,http) VALUES(?,?,?,?,?)",
                    (stamp, expires_at(stamp), *fields),
                )

    def failure(self, step, exc):
        if isinstance(exc, Problem):
            code = exc.code if exc.code in OUTCOMES else "internal_error"
            if exc.status == 409 and code == "invalid_input":
                code = "conflict"
            self.record(step, code, exc.upstream_status)
        else:
            self.record(step, "internal_error")

    def call(self, step, fn, *args):
        try:
            result = fn(*args)
        except Exception as exc:
            self.failure(step, exc)
            raise
        outcome = "ok"
        if (
            step == "client_submit"
            and isinstance(result, str)
            and result.strip().lower().startswith("fail")
        ):
            outcome = "client_rejected"
        if step in ("approve", "recheck") and isinstance(result, dict):
            outcome = HANDOFF.get(
                result.get("status"), "absent" if result.get("absent") else "ok"
            )
        self.record(step, outcome)
        return result

    def export(self, window):
        now = int(time.time())
        days = WINDOWS[window]
        start = now - days * 86400 if days else 0
        with self.store.transaction() as db:
            db.execute("DELETE FROM diagnostics WHERE expires <= ?", (now,))
            rows = db.execute(
                """SELECT created,step,outcome,http FROM diagnostics
                   WHERE created BETWEEN ? AND ? AND expires > ?
                   ORDER BY event_id DESC LIMIT ?""",
                (start, now, now, EXPORT_LIMIT + 1),
            ).fetchall()
        arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "amd64": "amd64"}.get(
            platform.machine().lower(), "other"
        )
        runtime = ".".join(map(str, sys.version_info[:3]))
        span = f"{days} day" + ("s" if days != 1 else "") if days else "6 calendar months"
        lines = [
            f"ChapterSift v{__version__} diagnostics",
            f"Runtime: {arch}, Python {runtime}, SQLite {sqlite3.sqlite_version}",
            f"Window: {span}, newest first",
            "Age in seconds before export | Step | Outcome | Upstream HTTP",
        ]
        for stamp, step, outcome, http in rows[:EXPORT_LIMIT]:
            checked = clean_event(step, outcome, http)
            if checked and type(stamp) is int:
                step, outcome, status = checked
                lines.append(f"{now - stamp}s | {step} | {outcome} | {status or '-'}")
        if len(lines) == 4:
            lines.append("No events in this window.")
        if len(rows) > EXPORT_LIMIT:
            lines.append(f"Showing the newest {EXPORT_LIMIT} events in this window.")
        return "\n".join(lines) + "\n"
