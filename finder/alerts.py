"""Opt-in, fixed-content notifications. No job or book fields are forwarded."""

import contextlib
import re
import secrets
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

from pydantic import Field

from .config import Model, Problem, valid_host

SCHEMES = frozenset(
    "apprise apprises ntfy ntfys gotify gotifys slack discord tgram pover mailtos json jsons".split()
)
MESSAGES = {
    "test": ("Test alert", "Your ChapterSift test message reached this destination.", "info"),
    "ready": (
        "Results ready",
        "A search has results ready to review. Open Wanted in ChapterSift.",
        "success",
    ),
    "stopped": (
        "Search stopped",
        "A search stopped before completion. Open ChapterSift to check progress.",
        "warning",
    ),
    "attention": (
        "Check a submission",
        "Check History and the download client before taking further action.",
        "warning",
    ),
}
EMAIL = re.compile(r"[^\s@,;<>]{1,128}@[^\s@,;<>]{1,190}\.[A-Za-z]{2,63}")


class AlertSettings(Model):
    mode: Literal["off", "smtp", "url"] = "off"
    ready: bool = True
    stopped: bool = True
    attention: bool = True
    url: str = Field(default="", max_length=2048, repr=False)
    host: str = Field(default="", max_length=253)
    port: int = Field(default=587, ge=1, le=65535)
    security: Literal["starttls", "ssl", "insecure"] = "starttls"
    username: str = Field(default="", max_length=320)
    password: str = Field(default="", max_length=512, repr=False)
    sender: str = Field(default="", max_length=320)
    recipient: str = Field(default="", max_length=320)

    def public(self):
        return {
            **self.model_dump(exclude={"password", "url"}),
            "has_password": bool(self.password),
            "has_url": bool(self.url),
        }

    def prepare(self, old):
        if self.mode == "off":
            # Turning alerts off discards the destination and login.
            return AlertSettings()
        if not (self.ready or self.stopped or self.attention):
            raise Problem("Choose at least one event or turn alerts off.")
        if self.mode == "url":
            url = self.url.strip() or (old.url if old.mode == "url" else "")
            try:
                parts = urlsplit(url)
                if (
                    parts.scheme not in SCHEMES
                    or not url.startswith(parts.scheme + "://")
                    or not parts.netloc
                    or re.search(r"[\s\x00-\x1f\x7f]", url)
                    or "://" in url.split("://", 1)[1]
                    or parts.fragment
                    or any(c in url.lower() for c in ("%00", "%0a", "%0d"))
                    or any(
                        k.lower()
                        in {
                            "verify",
                            "redirects",
                            "pgp",
                            "pgppub",
                            "pgpprv",
                            "wkd",
                            "attach",
                            "include",
                            "template",
                            "pgpkey",
                            "pgpprivkey",
                            "pgp_key",
                            "pgp_privkey",
                        }
                        for k, _ in parse_qsl(parts.query, keep_blank_values=True)
                    )
                ):
                    raise ValueError()
            except ValueError:
                raise Problem(
                    "Enter a single supported Apprise URL. Use the SMTP form for email or check the examples in the guide."
                ) from None
            return AlertSettings(
                mode="url",
                url=url,
                ready=self.ready,
                stopped=self.stopped,
                attention=self.attention,
            )
        self.url = ""
        self.host = self.host.strip().lower()
        self.username = self.username.strip()
        self.sender = self.sender.strip()
        self.recipient = self.recipient.strip()
        if not valid_host(self.host) or any(
            re.search(r"[\x00-\x1f\x7f]", v) for v in (self.username, self.sender, self.recipient)
        ):
            raise Problem(
                "Enter the SMTP server hostname without a protocol or port and check the email fields."
            )
        if not EMAIL.fullmatch(self.sender) or not EMAIL.fullmatch(self.recipient):
            raise Problem("Enter one sender and one recipient email address.")
        if (
            old.mode == "smtp"
            and not self.password
            and (self.host, self.port, self.security, self.username)
            == (old.host, old.port, old.security, old.username)
        ):
            self.password = old.password
        if self.security == "insecure" and (self.username or self.password):
            raise Problem(
                "The unencrypted relay option cannot send a username or password. Choose STARTTLS or TLS."
            )
        if bool(self.username) != bool(self.password):
            raise Problem("For SMTP authentication enter both a username and a password.")
        return self


class AlertUpdate(Model):
    revision: str = Field(max_length=64)
    settings: AlertSettings


def deliver(settings, event):
    # Secrets go to stdin only. Providers can log remote replies, including URLs.
    # Isolate output and cap the runtime, even for a slow or unavailable service.
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "finder.notify", event],
            input=settings.model_dump_json().encode(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        return proc.returncode == 0
    except (subprocess.SubprocessError, OSError):
        return False


class Alerts:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="notification")
        self.capacity = threading.BoundedSemaphore(6)

    def close(self):
        self.executor.shutdown(wait=True, cancel_futures=True)

    def read(self):
        row = self.store.read("alerts")
        if not row:
            return "", AlertSettings()
        return row["revision"], AlertSettings.model_validate_json(
            self.store.box.decrypt(row["data"].encode())
        )

    def public(self):
        revision, settings = self.read()
        return {"revision": revision, "settings": settings.public()}

    def update(self, body, test):
        if not self.lock.acquire(blocking=False):
            raise Problem("An alert test or update is already in progress.", 409)
        try:
            revision, old = self.read()
            if revision != body.revision:
                raise Problem("Alert settings changed. Close and reopen Alerts.", 409)
            cfg = body.settings.prepare(old)
            if test:
                if cfg.mode == "off":
                    raise Problem("Choose a destination before testing.")
                ok = deliver(cfg, "test")
                self.store.diagnostics.record("alert_test", "ok" if ok else "delivery_failed")
                if not ok:
                    raise Problem(
                        "Test delivery failed. Check the destination, authentication, port and TLS settings. No changes saved.",
                        code="delivery_failed",
                    )
                return {
                    "message": "Test sent. Check your destination, then save to enable alerts."
                }
            if cfg.mode != "off" and not deliver(cfg, "validate"):
                raise Problem(
                    "Apprise could not use this destination. Check the fields or URL. No changes saved."
                )
            encoded = self.store.box.encrypt(cfg.model_dump_json().encode()).decode()
            self.store.write(alerts={"revision": secrets.token_hex(12), "data": encoded})
            self.store.diagnostics.record(
                "alert_settings", "disabled" if cfg.mode == "off" else "enabled"
            )
            return {
                **self.public(),
                "message": "Alerts off. Destination removed."
                if cfg.mode == "off"
                else "Alert settings saved.",
            }
        finally:
            self.lock.release()

    def queue(self, event):
        # Notification failures must never alter the search or approval result.
        with contextlib.suppress(Exception):
            revision, cfg = self.read()
            if (
                event not in ("ready", "stopped", "attention")
                or cfg.mode == "off"
                or not getattr(cfg, event)
            ):
                return
            if not self.capacity.acquire(blocking=False):
                self.store.diagnostics.record("alert_" + event, "queue_full")
                return
            try:
                self.executor.submit(self._send, revision, event)
            except Exception:
                self.capacity.release()
                raise

    def _send(self, revision, event):
        try:
            current, cfg = self.read()
            if revision != current or cfg.mode == "off":
                return
            success = deliver(cfg, event)
            self.store.diagnostics.record(
                "alert_" + event, "ok" if success else "delivery_failed"
            )
        except Exception:
            self.store.diagnostics.record("alert_" + event, "delivery_failed")
        finally:
            self.capacity.release()
