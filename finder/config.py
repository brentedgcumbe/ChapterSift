"""Input validation and deployment-independent defaults."""

import ipaddress
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

CATEGORY = "audiobooks"
CLIENT_NAMES = {"qbittorrent": "qBittorrent", "transmission": "Transmission", "deluge": "Deluge"}


class Problem(Exception):
    """Only use fixed, non-sensitive, human-readable messages here."""

    def __init__(self, message, status=400, *, code="invalid_input", upstream_status=None):
        self.code = code
        self.upstream_status = upstream_status
        self.message = message
        self.status = status
        super().__init__(message)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Settings(Model):
    ll_url: str = Field(default="", max_length=512)
    ll_key: str = Field(default="", max_length=512, repr=False)
    abb_url: str = Field(default="", max_length=300)
    # Keep the original field names for saved configurations. Only one
    # client can be active and credentials are scoped to its type and URL.
    client: Literal["qbittorrent", "transmission", "deluge"] = "qbittorrent"
    destination: str = Field(default="", max_length=1024)
    daemon_ref: str = Field(default="", max_length=64, repr=False)
    qb_url: str = Field(default="", max_length=512)
    qb_user: str = Field(default="", max_length=100)
    qb_password: str = Field(default="", max_length=512, repr=False)
    enabled: bool = False
    paused: bool = True
    delay: int = Field(default=30, ge=10, le=600)
    titles: int = Field(default=5, ge=1, le=20)
    requests: int = Field(default=20, ge=1, le=60)
    results: int = Field(default=3, ge=1, le=8)
    days: int = Field(default=7, ge=1, le=30)
    empty_days: int = Field(default=3, ge=1, le=30)

    def public(self):
        return self.model_dump(exclude={"ll_key", "qb_password", "daemon_ref"})

    def prepare(self, old, stage="save"):
        self.ll_url = service_url(self.ll_url, "LazyLibrarian", "/api")
        self.ll_key = self.ll_key.strip()
        if not self.ll_key and old and self.ll_url == old.ll_url:
            self.ll_key = old.ll_key
        if not self.ll_key:
            raise Problem("Enter a LazyLibrarian API key for this address.")
        if stage == "library":
            return
        self.abb_url = abb_url(self.abb_url)
        if stage == "source":
            return
        self.daemon_ref = ""
        if not self.enabled:
            self.qb_user = self.qb_url = self.qb_password = self.destination = ""
            self.client = "qbittorrent"
            self.paused = True
            return
        name = CLIENT_NAMES[self.client]
        suffix = {
            "qbittorrent": "/api/v2",
            "transmission": "/transmission/rpc",
            "deluge": "/json",
        }[self.client]
        self.qb_url = service_url(self.qb_url, name, suffix)
        if self.client == "transmission":
            self.qb_url = self.qb_url.removesuffix("/transmission/web").removesuffix(
                "/transmission"
            )
        self.qb_user = self.qb_user.strip() if self.client != "deluge" else ""
        if (
            not self.qb_password
            and old
            and old.enabled
            and self.client == old.client
            and (self.qb_url, self.qb_user) == (old.qb_url, old.qb_user)
        ):
            self.qb_password = old.qb_password
        if self.client == "transmission":
            if bool(self.qb_user) != bool(self.qb_password) or ":" in self.qb_user:
                raise Problem(
                    "For Transmission, enter both RPC credentials or leave both empty if authentication is off. Usernames cannot contain a colon."
                )
        elif self.client == "deluge":
            if not self.qb_password:
                raise Problem("Enter the password for the Deluge web interface.")
        elif not (self.qb_user and self.qb_password):
            raise Problem("Enter the Web UI username and password for this qBittorrent address.")
        self.destination = folder(self.destination) if self.client != "qbittorrent" else ""


def folder(raw):
    """Require an explicit absolute client path, never a local mount or the root."""
    path = raw.strip()
    windows = bool(re.match(r"^[A-Za-z]:[\\/]", path))
    parts = path.replace(chr(92), "/").rstrip("/").split("/")
    if (
        not (windows or path.startswith("/"))
        or len(parts) < 2
        or any(v in ("", ".", "..") for v in parts[1:])
        or re.search(r"[\x00-\x1f\x7f]", raw)
        or (not windows and chr(92) in path)
    ):
        raise Problem(
            "Enter an absolute folder on the download client, such as /downloads/audiobooks. Do not use a root or relative path."
        )
    return path.rstrip("/" + chr(92))


def same_folder(left, right):
    if not isinstance(left, str) or not left or not right:
        return False
    if re.match("^[A-Za-z]:", right):
        left, right = (value.replace(chr(92), "/").casefold() for value in (left, right))
    return left.rstrip("/") == right.rstrip("/")


def valid_host(name):
    if not name or len(name) > 253:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return all(
            re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}", part) for part in name.split(".")
        )


def service_url(raw, label, suffix):
    url = raw.strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    msg = f"Enter the {label} address including its port. Leave out credentials, query strings and fragments."
    try:
        parts = urlsplit(url)
        if (
            parts.scheme not in ("http", "https")
            or not valid_host(parts.hostname)
            or parts.username is not None
            or parts.port == 0
            or parts.netloc.endswith(":")
            or re.search(r"[?#\\\s\x00-\x1f]", url)
            or not re.fullmatch(r"(/[A-Za-z0-9_~.-]+)*", parts.path)
            or any(x in (".", "..") for x in parts.path.split("/"))
        ):
            raise Problem(msg)
        return f"{parts.scheme}://{parts.netloc.lower()}{parts.path.removesuffix(suffix)}"
    except ValueError:
        raise Problem(msg) from None


def public_name(name):
    return (
        valid_host(name)
        and "." in name
        and "_" not in name
        and re.search(r"\.[a-zA-Z]{2,63}$", name) is not None
        and not name.lower().endswith(
            (".local", ".internal", ".localhost", ".lan", ".home", ".arpa")
        )
    )


def abb_url(raw):
    host = re.sub(r"^https://", "", raw.strip().lower()).rstrip("/")
    if not public_name(host):
        raise Problem(
            "Enter the AudioBookBay domain only, without a path, port or credentials. ChapterSift uses HTTPS."
        )
    return "https://" + host
