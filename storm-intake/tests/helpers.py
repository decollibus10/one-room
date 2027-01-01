import asyncio
import faulthandler
import http.client
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from storm_intake.server import Intake  # noqa: E402
from storm_intake.store import Store  # noqa: E402

# A stuck test must say where it is stuck, not hang in silence.
faulthandler.dump_traceback_later(60, exit=True)

FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def answers(n=1, **changes):
    """A made-up homeowner. 555-01xx numbers are reserved for fiction."""
    base = {"request_id": f"{n:032x}", "urgency": "soon", "service": "roof", "name": f"Test Person {n}",
            "phone": f"732 555 {n % 10000:04d}", "address": f"{n} Example St, Marlboro", "zip": "07746",
            "details": "", "consent": "yes"}
    return {**base, **changes}


class Running:
    """A real server on a free 127.0.0.1 port, inside this test process."""

    def __init__(self, db, store_options=None, **options):
        self.store = Store(db, **(store_options or {}))
        self.loop = asyncio.new_event_loop()
        self.intake = Intake(self.store, **options)
        self.thread = threading.Thread(target=self.loop.run_forever)
        self.thread.start()
        self.port = asyncio.run_coroutine_threadsafe(
            self.intake.start("127.0.0.1", 0), self.loop).result(10)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        asyncio.run_coroutine_threadsafe(self.intake.stop(grace=0.2), self.loop).result(20)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(20)
        self.loop.close()
        self.store.close()

    def ask(self, method="GET", path="/", body=None, headers=None):
        return ask(self.port, method, path, body, headers)

    def send(self, fields, headers=None):
        return self.ask("POST", "/request", urlencode(fields), {**FORM, **(headers or {})})


def ask(port, method="GET", path="/", body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request(method, path, body, headers or {})
        reply = conn.getresponse()
        reply.text = reply.read().decode("utf-8")
        return reply
    finally:
        conn.close()


def main_part(html):
    return re.search(r"<main>(.*)</main>", html, re.S).group(1)
