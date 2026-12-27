"""SQLite store. Every memory row is scoped to one pilot. Owner data is never loaded."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from . import errors

MAX_TEXT = 2000
MAX_QUERY = 200
TOKEN_BYTES = 32


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_secret() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._init()

    def close(self):
        with self._lock:
            self._db.close()

    def _init(self):
        with self._lock:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pilots (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tokens (
                    id TEXT PRIMARY KEY,
                    pilot_id TEXT NOT NULL REFERENCES pilots(id),
                    token_hash TEXT NOT NULL UNIQUE,
                    label TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    revoked_at REAL
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    pilot_id TEXT NOT NULL REFERENCES pilots(id),
                    text TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS oauth_codes (
                    code_hash TEXT PRIMARY KEY,
                    token_id TEXT NOT NULL REFERENCES tokens(id),
                    redirect_uri TEXT NOT NULL,
                    challenge TEXT NOT NULL,
                    expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS access_tokens (
                    token_hash TEXT PRIMARY KEY,
                    token_id TEXT NOT NULL REFERENCES tokens(id),
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS memories_pilot ON memories(pilot_id, created_at);
                """
            )
            self._db.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES ('kill_switch', '0')"
            )
            self._db.commit()

    def _one(self, sql, args=()):
        return self._db.execute(sql, args).fetchone()

    def _all(self, sql, args=()):
        return self._db.execute(sql, args).fetchall()

    def kill_switch_on(self) -> bool:
        env = os.environ.get("ONEROOM_PILOT_KILL", "").strip().lower()
        if env in {"1", "true", "on", "yes"}:
            return True
        with self._lock:
            row = self._one("SELECT value FROM settings WHERE key = 'kill_switch'")
            return bool(row and row["value"] == "1")

    def set_kill_switch(self, on: bool):
        with self._lock:
            self._db.execute(
                "INSERT INTO settings(key, value) VALUES ('kill_switch', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if on else "0",),
            )
            self._db.commit()

    def create_pilot(self, name: str, label: str = "invite") -> dict:
        name = (name or "").strip()
        if not name or len(name) > 80:
            raise errors.PilotError("Give this pilot a name of 1 to 80 characters.")
        pilot_id = "p-" + secrets.token_hex(8)
        token_id = "t-" + secrets.token_hex(8)
        raw = new_secret()
        now = time.time()
        with self._lock:
            try:
                self._db.execute(
                    "INSERT INTO pilots(id, name, created_at) VALUES (?, ?, ?)",
                    (pilot_id, name, now),
                )
                self._db.execute(
                    "INSERT INTO tokens(id, pilot_id, token_hash, label, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (token_id, pilot_id, hash_secret(raw), label, now),
                )
                self._db.commit()
            except sqlite3.Error as exc:
                self._db.rollback()
                raise errors.PilotError(errors.SAVE_FAIL, 500) from exc
        return {
            "pilot_id": pilot_id,
            "token_id": token_id,
            "name": name,
            "token": raw,
        }

    def list_invites(self) -> list[dict]:
        with self._lock:
            rows = self._all(
                """
                SELECT tokens.id, tokens.label, tokens.created_at, tokens.revoked_at,
                       pilots.id AS pilot_id, pilots.name
                FROM tokens JOIN pilots ON pilots.id = tokens.pilot_id
                ORDER BY tokens.created_at DESC
                """
            )
        return [
            {
                "token_id": row["id"],
                "pilot_id": row["pilot_id"],
                "name": row["name"],
                "label": row["label"],
                "created_at": row["created_at"],
                "revoked": row["revoked_at"] is not None,
            }
            for row in rows
        ]

    def revoke_token(self, token_id: str):
        with self._lock:
            row = self._one("SELECT id, revoked_at FROM tokens WHERE id = ?", (token_id,))
            if not row:
                raise errors.PilotError("That invite was not found.", 404)
            if row["revoked_at"] is None:
                self._db.execute(
                    "UPDATE tokens SET revoked_at = ? WHERE id = ?",
                    (time.time(), token_id),
                )
                self._db.execute("DELETE FROM access_tokens WHERE token_id = ?", (token_id,))
                self._db.execute("DELETE FROM oauth_codes WHERE token_id = ?", (token_id,))
                self._db.commit()

    def lookup_invite(self, raw: str | None) -> dict:
        if self.kill_switch_on():
            raise errors.PilotError(errors.KILL, 403)
        if not raw or not isinstance(raw, str) or len(raw) > 200:
            raise errors.PilotError(errors.NO_INVITE, 401)
        digest = hash_secret(raw.strip())
        with self._lock:
            row = self._one(
                """
                SELECT tokens.id, tokens.pilot_id, tokens.revoked_at, tokens.token_hash,
                       pilots.name
                FROM tokens JOIN pilots ON pilots.id = tokens.pilot_id
                WHERE tokens.token_hash = ?
                """,
                (digest,),
            )
            if not row:
                access = self._one(
                    """
                    SELECT tokens.id, tokens.pilot_id, tokens.revoked_at, pilots.name
                    FROM access_tokens
                    JOIN tokens ON tokens.id = access_tokens.token_id
                    JOIN pilots ON pilots.id = tokens.pilot_id
                    WHERE access_tokens.token_hash = ?
                    """,
                    (digest,),
                )
                row = access
        if not row:
            raise errors.PilotError(errors.NO_INVITE, 401)
        if row["revoked_at"] is not None:
            raise errors.PilotError(errors.REVOKED, 403)
        return {
            "token_id": row["id"],
            "pilot_id": row["pilot_id"],
            "name": row["name"],
        }

    def add_memory(self, pilot_id: str, text: str, source: str) -> dict:
        text = (text or "").strip()
        source = (source or "pilot").strip()[:80] or "pilot"
        if not text or len(text) > MAX_TEXT:
            raise errors.PilotError(errors.BAD_TEXT)
        note_id = "m-" + secrets.token_hex(8)
        now = time.time()
        with self._lock:
            try:
                self._db.execute(
                    "INSERT INTO memories(id, pilot_id, text, source, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (note_id, pilot_id, text, source, now),
                )
                self._db.commit()
            except sqlite3.Error as exc:
                self._db.rollback()
                raise errors.PilotError(errors.SAVE_FAIL, 500) from exc
        return {"id": note_id, "text": text, "source": source, "created_at": now}

    def search(self, pilot_id: str, query: str, limit: int = 20) -> list[dict]:
        query = (query or "").strip()
        if len(query) > MAX_QUERY:
            raise errors.PilotError("Keep the search under 200 characters.")
        try:
            limit = max(1, min(int(limit or 20), 50))
        except (TypeError, ValueError) as exc:
            raise errors.PilotError("Limit must be a number from 1 to 50.") from exc
        words = [w for w in query.lower().split() if w]
        with self._lock:
            try:
                rows = self._all(
                    "SELECT id, text, source, created_at FROM memories "
                    "WHERE pilot_id = ? ORDER BY created_at DESC",
                    (pilot_id,),
                )
            except sqlite3.Error as exc:
                raise errors.PilotError(errors.READ_FAIL, 500) from exc
        hits = []
        for row in rows:
            hay = row["text"].lower()
            if words and not all(word in hay for word in words):
                continue
            hits.append(
                {
                    "id": row["id"],
                    "text": row["text"],
                    "source": row["source"],
                    "created_at": row["created_at"],
                }
            )
            if len(hits) >= limit:
                break
        return hits

    def save_oauth_code(self, token_id: str, redirect_uri: str, challenge: str) -> str:
        code = new_secret()
        with self._lock:
            self._db.execute(
                "INSERT INTO oauth_codes(code_hash, token_id, redirect_uri, challenge, expires_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (hash_secret(code), token_id, redirect_uri, challenge, time.time() + 300),
            )
            self._db.commit()
        return code

    def redeem_oauth_code(self, code: str, redirect_uri: str, verifier: str) -> str:
        if not code or not verifier:
            raise errors.PilotError(errors.OAUTH_BAD, 400)
        digest = hash_secret(code)
        with self._lock:
            row = self._one(
                "SELECT token_id, redirect_uri, challenge, expires_at FROM oauth_codes WHERE code_hash = ?",
                (digest,),
            )
            if not row or row["expires_at"] < time.time() or row["redirect_uri"] != redirect_uri:
                raise errors.PilotError(errors.OAUTH_BAD, 400)
            expected = _pkce_s256(verifier)
            if not hmac.compare_digest(expected, row["challenge"]):
                raise errors.PilotError(errors.OAUTH_BAD, 400)
            token_row = self._one(
                "SELECT revoked_at FROM tokens WHERE id = ?", (row["token_id"],)
            )
            if not token_row or token_row["revoked_at"] is not None:
                raise errors.PilotError(errors.REVOKED, 403)
            access = new_secret()
            self._db.execute("DELETE FROM oauth_codes WHERE code_hash = ?", (digest,))
            self._db.execute(
                "INSERT INTO access_tokens(token_hash, token_id, created_at) VALUES (?, ?, ?)",
                (hash_secret(access), row["token_id"], time.time()),
            )
            self._db.commit()
        return access


def _pkce_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    import base64

    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
