"""Durable queue in one SQLite file.

One writer thread takes waiting requests in batches and commits each batch once.
A caller hears "saved" only after that commit has been flushed to disk.
The waiting line has a hard limit. Past it, callers get Busy straight away.
"""
import hashlib
import json
import queue
import sqlite3
import sys
import threading
import time
from concurrent.futures import Future
from pathlib import Path

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  request_id TEXT NOT NULL,
  phone TEXT NOT NULL,
  ref TEXT NOT NULL,
  urgency INTEGER NOT NULL CHECK (urgency IN (1, 2, 3)),
  service TEXT NOT NULL,
  name TEXT NOT NULL,
  address TEXT NOT NULL,
  zip TEXT NOT NULL,
  details TEXT NOT NULL,
  consent_version TEXT NOT NULL,
  received_at_ms INTEGER NOT NULL,
  updated_at_ms INTEGER NOT NULL,
  UNIQUE (request_id, phone)
);
CREATE INDEX IF NOT EXISTS requests_queue ON requests (urgency, seq);
CREATE INDEX IF NOT EXISTS requests_phone ON requests (phone);
CREATE TABLE IF NOT EXISTS request_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  seq INTEGER NOT NULL REFERENCES requests (seq),
  replaced_at_ms INTEGER NOT NULL,
  old_answers TEXT NOT NULL
);
"""
ANSWERS = ("urgency", "service", "name", "address", "zip", "details", "consent_version")
_STOP = object()


class Busy(Exception):
    """The waiting line is full. Nothing was saved."""


class SaveFailed(Exception):
    """The disk or database refused the save."""


def make_ref(request_id, phone):
    """Short code a person can read out. The same request always gets the same code."""
    alphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
    number = int.from_bytes(hashlib.sha256(f"{request_id}:{phone}".encode()).digest()[:8], "big")
    code = ""
    for _ in range(8):
        number, digit = divmod(number, len(alphabet))
        code += alphabet[digit]
    return f"{code[:4]}-{code[4:]}"


def _open(path, busy_ms):
    conn = sqlite3.connect(path, timeout=busy_ms / 1000, isolation_level=None)
    try:
        mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        if mode != "wal":
            raise sqlite3.OperationalError(f"WAL is not available here (got {mode})")
        conn.execute("PRAGMA synchronous=FULL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, SCHEMA_VERSION):
            raise sqlite3.OperationalError(f"unknown database version {version}")
        if version == 0:
            conn.executescript(SCHEMA)
            conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    except BaseException:
        conn.close()
        raise
    return conn


def _save(conn, record):
    """Store one request inside an open transaction."""
    now = int(time.time() * 1000)
    key = (record["request_id"], record["phone"])
    ref = make_ref(*key)
    row = conn.execute(
        f"SELECT seq, {', '.join(ANSWERS)} FROM requests WHERE request_id=? AND phone=?", key
    ).fetchone()
    if row is None:
        conn.execute(
            f"INSERT INTO requests (request_id, phone, ref, received_at_ms, updated_at_ms, "
            f"{', '.join(ANSWERS)}) VALUES (?,?,?,?,?,{','.join('?' * len(ANSWERS))})",
            (*key, ref, now, now, *(record[a] for a in ANSWERS)))
        return {"ref": ref, "outcome": "new", "urgency": record["urgency"]}

    seq, old = row[0], dict(zip(ANSWERS, row[1:]))
    new = {a: record[a] for a in ANSWERS}
    # An old retry can arrive after a newer edit. Never let that push someone
    # in danger down the list: keep the more urgent of the two answers.
    new["urgency"] = min(old["urgency"], new["urgency"])
    if new == old:
        return {"ref": ref, "outcome": "duplicate", "urgency": old["urgency"]}
    conn.execute(
        "INSERT INTO request_versions (seq, replaced_at_ms, old_answers) VALUES (?,?,?)",
        (seq, now, json.dumps(old, ensure_ascii=False)))
    conn.execute(
        f"UPDATE requests SET updated_at_ms=?, {', '.join(a + '=?' for a in ANSWERS)} WHERE seq=?",
        (now, *(new[a] for a in ANSWERS), seq))
    return {"ref": ref, "outcome": "updated", "urgency": new["urgency"]}


class Store:
    def __init__(self, path, max_waiting=2000, batch=200, busy_ms=5000):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.max_waiting = max_waiting
        self.batch = batch
        self.busy_ms = busy_ms
        self.last_write = "none yet"
        self._line = queue.Queue(maxsize=max_waiting)
        self._closed = False
        _open(self.path, busy_ms).close()  # Fail at start-up, not on the first homeowner.
        self._thread = threading.Thread(target=self._run, name="intake-writer")
        self._thread.start()

    @property
    def waiting(self):
        return self._line.qsize()

    @property
    def alive(self):
        return self._thread.is_alive() and not self._closed

    def submit(self, record):
        """Join the line. Returns a Future that resolves after the save is on disk."""
        if not self.alive:
            raise SaveFailed("the writer is not running")
        future = Future()
        try:
            self._line.put_nowait((record, future))
        except queue.Full:
            raise Busy() from None
        return future

    def close(self):
        """Save everything already in line, then stop."""
        if not self._closed:
            self._closed = True
            self._line.put(_STOP)
        self._thread.join()

    def _run(self):
        conn = None
        stopping = False
        while not stopping:
            jobs = [self._line.get()]
            while len(jobs) < self.batch:
                try:
                    jobs.append(self._line.get_nowait())
                except queue.Empty:
                    break
            if _STOP in jobs:
                stopping = True
                jobs = [j for j in jobs if j is not _STOP]
            jobs = [j for j in jobs if j[1].set_running_or_notify_cancel()]
            if not jobs:
                continue
            try:
                if conn is None:
                    conn = _open(self.path, self.busy_ms)
                conn.execute("BEGIN IMMEDIATE")
                results = [_save(conn, record) for record, _ in jobs]
                conn.execute("COMMIT")
            except Exception as exc:  # Every waiting homeowner must be told.
                self.last_write = "failed"
                print(f"intake: SAVE FAILED for {len(jobs)} request(s): "
                      f"{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                if conn is not None:
                    conn.close()  # Rolls back. The next batch opens a fresh connection.
                    conn = None
                for _, future in jobs:
                    future.set_exception(SaveFailed(str(exc)))
            else:
                self.last_write = "ok"
                for (_, future), result in zip(jobs, results):
                    future.set_result(result)
        if conn is not None:
            conn.close()


def read_queue(path, limit=None):
    """The call list: danger first, then urgent, then the rest. Oldest first in each."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"No request file at {path}")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT *, (SELECT COUNT(*) FROM requests o WHERE o.phone = r.phone) - 1 "
            "AS other_requests_same_phone FROM requests r ORDER BY urgency, seq LIMIT ?",
            (-1 if limit is None else limit,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
