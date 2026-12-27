"""Bounded admission for one process. No database or network I/O under the lock."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class RateLimit:
    def __init__(self, per_client=60, total=600, window=60, clock=monotonic):
        if min(per_client, total, window) <= 0:
            raise ValueError("Limits and window must be positive")
        self.per_client = per_client
        self.total = total
        self.window = window
        self.clock = clock
        self.accepted = deque()
        self.clients = {}
        self.lock = Lock()

    def retry_after(self, client):
        """Return zero on admission, otherwise seconds until both budgets allow a retry."""
        with self.lock:
            now = self.clock()
            while self.accepted and self.accepted[0][0] <= now - self.window:
                _, key = self.accepted.popleft()
                self.clients[key].popleft()
                if not self.clients[key]:
                    del self.clients[key]

            # Rejected clients never allocate an entry or extend the wait.
            recent = self.clients.get(client)
            wait = 0
            if recent and len(recent) >= self.per_client:
                wait = recent[0] + self.window - now
            if len(self.accepted) >= self.total:
                wait = max(wait, self.accepted[0][0] + self.window - now)
            if wait > 0:
                return ceil(wait)
            self.accepted.append((now, client))
            if recent is None:
                self.clients[client] = deque()
            self.clients[client].append(now)
            return 0
