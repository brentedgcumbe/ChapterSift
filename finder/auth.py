"""Local single-owner access. No cloud identity or shared default password."""

import hashlib
import hmac
import secrets
import threading
import time

from .config import Problem


def verifier(password, salt):
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=bytes.fromhex(salt),
        n=2**15,
        r=8,
        p=3,
        dklen=32,
        maxmem=64 * 1024 * 1024,
    ).hex()


def set_password(db, password):
    if len(password.strip()) < 12 or len(password) > 256:
        raise Problem("Choose a password with 12 to 256 characters.")
    salt = secrets.token_hex(16)
    db.write(owner={"salt": salt, "verifier": verifier(password, salt)})


class Access:
    def __init__(self, db):
        self.db = db
        self.guard = threading.Lock()
        self.failed = []
        self.sessions = {}

    def authorized(self, token):
        with self.guard:
            return self.sessions.get(token, 0) > time.monotonic()

    def sign_in(self, password, create):
        with self.guard:
            now = time.monotonic()
            self.failed = [t for t in self.failed if t > now - 60]
            if len(self.failed) >= 5:
                raise Problem("Too many attempts. Wait a minute before trying again.", 429)
            owner = self.db.read("owner")
            if create:
                if owner:
                    raise Problem("An owner password already exists. Sign in instead.", 409)
                set_password(self.db, password)
            elif not owner or not hmac.compare_digest(
                owner["verifier"], verifier(password, owner["salt"])
            ):
                self.failed.append(now)
                raise Problem("Incorrect ChapterSift password. Try again.", 403)
            self.failed.clear()
            token = secrets.token_urlsafe(32)
            self.sessions = {s: t for s, t in self.sessions.items() if t > now}
            self.sessions[token] = now + 12 * 3600
            return token

    def sign_out(self, token):
        with self.guard:
            self.sessions.pop(token, None)
