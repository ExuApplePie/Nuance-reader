"""Opens the local SQLite file and upgrades it with the numbered scripts in migrations/."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: Path, migrations: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            for script in sorted(migrations.glob("*.sql")):
                number = int(script.name.split("_")[0])
                if number > version:
                    sql = script.read_text(encoding="utf-8")
                    db.executescript(f"BEGIN; {sql}; PRAGMA user_version = {number}; COMMIT;")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """One short connection per job, because the web page runs on several threads."""
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commits, or rolls back if something fails
                yield db
        finally:
            db.close()
