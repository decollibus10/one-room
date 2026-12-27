"""One local database per contractor. No HTTP route chooses the database."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
FIELDS = ("id", "received_at", "emergency", "name", "phone", "location", "service", "notes")
COLUMNS = ", ".join((*FIELDS, "called_at"))
PAGE_SIZE = 20
SCHEMA = """
CREATE TABLE IF NOT EXISTS callbacks (
    id TEXT PRIMARY KEY NOT NULL,
    received_at TEXT NOT NULL,
    emergency INTEGER NOT NULL CHECK (emergency IN (0,1)),
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    location TEXT NOT NULL,
    service TEXT NOT NULL,
    notes TEXT NOT NULL,
    called_at TEXT,
    done INTEGER AS (called_at IS NOT NULL),
    priority INTEGER AS (1 - emergency)
);
CREATE INDEX IF NOT EXISTS queue_order ON callbacks
    (done, priority, received_at, id);
"""


def connect(path, *, create=False):
    mode = "rwc" if create else "rw"
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode={mode}", uri=True, timeout=0.25)
    db.row_factory = sqlite3.Row
    return db


def validate(record, contractor):
    if not isinstance(record, dict) or set(record) != {*FIELDS, "contractor_id"}:
        raise ValueError("Expected the documented fields")
    if record["contractor_id"] != contractor:
        raise ValueError("Wrong contractor")
    for key, limit in zip(FIELDS, (64, 32, None, 100, 32, 200, 64, 500)):
        if key == "emergency":
            if type(record[key]) is not bool:
                raise ValueError("Expected true or false for emergency")
            continue
        value = record[key]
        if not isinstance(value, str) or len(value) > limit or "\0" in value:
            raise ValueError(f"Invalid {key}")
        if key != "notes" and not value.strip():
            raise ValueError(f"Missing {key}")
        value.encode("utf-8")
    if not ID.fullmatch(record["id"]):
        raise ValueError("Invalid id")
    if not re.fullmatch(r"\+?[0-9 ().-]+", record["phone"]) or not re.search(r"\d", record["phone"]):
        raise ValueError("Invalid phone")
    try:
        stamp = datetime.strptime(record["received_at"], "%Y-%m-%dT%H:%M:%SZ")
        if stamp.isoformat() + "Z" != record["received_at"]:
            raise ValueError
    except ValueError:
        raise ValueError("Expected UTC received_at like 2026-12-28T10:00:00Z") from None
    return tuple(record[key] for key in FIELDS)


def import_rows(path, contractor, lines):
    """Import an entire batch or roll back. Replaying it preserves called_at."""
    with closing(connect(path, create=True)) as db, db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("Could not enable SQLite WAL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        inserted = repeated = 0
        for number, line in enumerate(lines, 1):
            try:
                values = validate(json.loads(line), contractor)
            except ValueError as error:
                raise ValueError(f"Line {number}: {error}") from None
            existing = db.execute(f"SELECT {COLUMNS} FROM callbacks WHERE id=?", (values[0],)).fetchone()
            if existing:
                if tuple(existing)[:-1] != values:
                    raise ValueError(f"Line {number}: ID reused with different details")
                repeated += 1
            else:
                db.execute("INSERT INTO callbacks VALUES (?,?,?,?,?,?,?,?,NULL)", values)
                inserted += 1
        if not inserted and not repeated:
            raise ValueError("No records in input")
        return inserted, repeated


def mark_called(db, entry_id):
    with db:
        result = db.execute(
            """UPDATE callbacks SET called_at = COALESCE(called_at, ?)
               WHERE id = ?""",
            (datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
             entry_id),
        )
        if not result.rowcount:
            raise LookupError("No such call")


ORDER = " ORDER BY priority, received_at, id"


def all_rows(db):
    return db.execute(f"SELECT {COLUMNS} FROM callbacks ORDER BY done, priority, received_at, id")


def page(db, done, after=None):
    sql = f"SELECT {COLUMNS} FROM callbacks WHERE done = ?"
    args = [int(done)]
    if after:
        # The anchor remains valid if someone calls back while we are paging.
        anchor = db.execute(
            "SELECT priority, received_at, id FROM callbacks WHERE id=?", (after,)
        ).fetchone()
        if anchor is None:
            raise LookupError("Missing page anchor")
        sql += " AND (priority, received_at, id) > (?, ?, ?)"
        args.extend(anchor)
    rows = db.execute(sql + ORDER + " LIMIT ?", [*args, PAGE_SIZE + 1]).fetchall()
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE
