"""Local recovery for the Docker host owner. Run with the service stopped."""

import os
from getpass import getpass

from .auth import set_password
from .config import Problem
from .storage import Store

if __name__ == "__main__":
    os.umask(0o077)
    try:
        db = Store(os.getenv("FINDER_DATA", "data"))
        password = getpass("New ChapterSift password (at least 12 characters): ")
        if password != getpass("Confirm password: "):
            raise Problem("Passwords did not match. No change.")
        set_password(db, password)
        db.close()
        print("ChapterSift password saved. Start the service again.")
    except (Problem, RuntimeError) as e:
        raise SystemExit(str(e)) from None
