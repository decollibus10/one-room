"""Small HTTP server for the intake.

One event loop holds every connection, so a slow phone costs a little memory
and not a thread. Every limit has a page that says what happened.
"""
import asyncio
import gzip
import json
import random
import sys
import time

from . import pages
from .form import BadForm, parse, validate
from .store import Busy, SaveFailed

MAX_HEAD = 16 * 1024
MAX_BODY = 32 * 1024
REASONS = {200: "OK", 204: "No Content", 303: "See Other", 400: "Bad Request", 404: "Not Found",
           405: "Method Not Allowed", 408: "Request Timeout", 411: "Length Required",
           413: "Content Too Large", 422: "Unprocessable Content",
           431: "Request Header Fields Too Large", 500: "Internal Server Error",
           503: "Service Unavailable"}
AGAIN = "Tap Send again. It is stored once, even if you send it twice."


class Reject(Exception):
    """A request we cannot read. Answered with a page, then the connection closes."""

    def __init__(self, status, text):
        self.status, self.text = status, text


def _response(status, body=b"", headers=(), keep=False, squeeze=False, head_only=False,
              kind="text/html; charset=utf-8"):
    lines = [f"HTTP/1.1 {status} {REASONS[status]}"]
    if body and squeeze:
        body = gzip.compress(body, 5)
        lines.append("Content-Encoding: gzip")
    if status != 204:
        lines += [f"Content-Type: {kind}", f"Content-Length: {len(body)}"]
    lines += ["Cache-Control: no-store", "Vary: Accept-Encoding",
              f"Content-Security-Policy: {pages.CSP}", "X-Content-Type-Options: nosniff",
              "Referrer-Policy: no-referrer", f"Connection: {'keep-alive' if keep else 'close'}"]
    lines += [f"{k}: {v}" for k, v in headers]
    head = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
    return head if head_only else head + body


class Intake:
    def __init__(self, store, max_connections=1000, save_wait=12.0, first_wait=30.0,
                 idle_wait=15.0, body_wait=60.0):
        self.store = store
        self.max_connections = max_connections
        self.save_wait = save_wait
        self.first_wait = first_wait
        self.idle_wait = idle_wait
        self.body_wait = body_wait
        self.open = 0
        self.started = time.monotonic()
        self.counts = dict.fromkeys(
            ("saved_new", "saved_duplicate", "saved_updated", "needs_fix", "busy",
             "save_failed", "save_unsure", "too_many_connections", "dropped", "unreadable",
             "server_error"), 0)
        self._tasks = set()
        self._server = None
        self._full = _response(503, pages.message_page(
            "Too many people right now",
            "NOT SENT. Go back, wait about 20 seconds, then tap Send again. "
            "It is stored once, even if you send it twice."),
            [("Retry-After", "20"), ("X-Storm-Intake", "busy")])

    async def start(self, host, port):
        self._server = await asyncio.start_server(
            self._connection, host, port, limit=MAX_HEAD, backlog=1024)
        return self._server.sockets[0].getsockname()[1]

    async def stop(self, grace=10):
        """Stop taking people, finish the ones already here."""
        self._server.close()
        if self._tasks:
            _, late = await asyncio.wait(self._tasks, timeout=grace)
            for task in late:
                task.cancel()
            await asyncio.gather(*late, return_exceptions=True)

    def _failed(self, what, detail):
        # Never log what a homeowner typed.
        self.counts[what] += 1
        if self.counts[what] > 5 and self.counts[what] % 100:
            return  # In a flood, print every 100th. /healthz has the full count.
        print(f"intake: {what} (#{self.counts[what]}): {detail}", file=sys.stderr, flush=True)

    async def _connection(self, reader, writer):
        task = asyncio.current_task()
        self._tasks.add(task)
        self.open += 1
        try:
            if self.open > self.max_connections * 2:
                self._failed("dropped", "connection closed with no page, far past the limit")
                writer.transport.abort()
            elif self.open > self.max_connections:
                self._failed("too_many_connections", f"{self.open} open")
                await self._send(writer, self._full)
                await self._linger(reader, writer)
            else:
                await self._requests(reader, writer)
        except (ConnectionError, TimeoutError, asyncio.IncompleteReadError):
            pass  # The phone went away. A save in progress still finishes, and a retry is safe.
        finally:
            self.open -= 1
            self._tasks.discard(task)
            writer.close()

    async def _send(self, writer, data):
        writer.write(data)
        async with asyncio.timeout(self.body_wait):
            await writer.drain()

    async def _linger(self, reader, writer):
        """Let the other side read our page before the connection drops."""
        writer.write_eof()
        async with asyncio.timeout(2):
            while await reader.read(65536):
                pass

    async def _requests(self, reader, writer):
        wait = self.first_wait
        while True:
            try:
                request = await self._read(reader, writer, wait)
                if request is None:
                    return
                reply, keep = await self._answer(*request)
            except Reject as bad:
                self._failed("unreadable", f"answered {bad.status}")
                title = "We could not read that"
                await self._send(writer, _response(
                    bad.status, pages.message_page(title, bad.text), [("X-Storm-Intake", "unreadable")]))
                await self._linger(reader, writer)
                return
            await self._send(writer, reply)
            if not keep or not self._server.is_serving():
                return
            wait = self.idle_wait

    async def _read(self, reader, writer, wait):
        try:
            async with asyncio.timeout(wait):
                head = await reader.readuntil(b"\r\n\r\n")
        except (asyncio.IncompleteReadError, TimeoutError) as exc:
            if isinstance(exc, TimeoutError) and reader._buffer:
                raise Reject(408, "NOT SENT. The signal was too slow. Go back and tap Send again.")
            return None
        except asyncio.LimitOverrunError:
            raise Reject(431, "NOT SENT. Your browser sent too much extra data.") from None
        first, *rest = head.decode("latin-1").split("\r\n")
        parts = first.split(" ")
        if len(parts) != 3 or not parts[2].startswith("HTTP/1."):
            raise Reject(400, "NOT SENT. Go back to the form and try again.")
        headers = {}
        for line in filter(None, rest):
            name, colon, value = line.partition(":")
            name, value = name.lower(), value.strip()
            if not colon or name != name.strip() or (
                    name == "content-length" and headers.get(name, value) != value):
                raise Reject(400, "NOT SENT. Go back to the form and try again.")
            headers[name] = value
        if "transfer-encoding" in headers:
            raise Reject(411, "NOT SENT. Go back to the form and try again.")
        length = headers.get("content-length", "0")
        if not (length.isascii() and length.isdigit()):
            raise Reject(400, "NOT SENT. Go back to the form and try again.")
        if len(length) > 9 or int(length) > MAX_BODY:
            raise Reject(413, "NOT SENT. That was too long. Go back, shorten it, and tap Send again.")
        if headers.get("expect", "").lower() == "100-continue":
            writer.write(b"HTTP/1.1 100 Continue\r\n\r\n")
        try:
            async with asyncio.timeout(self.body_wait):
                body = await reader.readexactly(int(length))
        except TimeoutError:
            raise Reject(408, "NOT SENT. The signal was too slow. Go back and tap Send again.") from None
        old = parts[2] == "HTTP/1.0"
        keep = not old and headers.get("connection", "").lower() != "close"
        return parts[0], parts[1].partition("?")[0], headers, body, keep

    async def _answer(self, method, path, headers, body, keep):
        opts = {"keep": keep, "squeeze": "gzip" in headers.get("accept-encoding", ""),
                "head_only": method == "HEAD"}
        try:
            status, page, extra = await self._route(method, path, headers, body)
            if path == "/healthz":
                opts["kind"] = "application/json"
        except Exception as exc:
            self._failed("server_error", type(exc).__name__)
            status, extra = 500, [("X-Storm-Intake", "failed"), ("Retry-After", "10")]
            page = pages.message_page("Something broke on our side",
                                      "We could not confirm your request. Go back. " + AGAIN)
        return _response(status, page, extra, **opts), keep

    async def _route(self, method, path, headers, body):
        allowed = {"/": "GET, HEAD", "/request": "GET, HEAD, POST", "/healthz": "GET, HEAD",
                   "/favicon.ico": "GET, HEAD"}.get(path)
        if allowed is None:
            return 404, pages.message_page("Page not found", "There is nothing at this address."), []
        if method not in allowed.split(", "):
            return 405, pages.message_page("That did not work", "NOT SENT. Use the form to send a request."), [
                ("Allow", allowed)]
        if path == "/":
            return 200, pages.form_page(), []
        if path == "/healthz":
            return self._health()
        if path == "/favicon.ico":
            return 204, b"", []
        if method != "POST":
            return 303, b"", [("Location", "./")]
        return await self._save(headers, body)

    def _health(self):
        ok = self.store.alive and self.store.last_write != "failed"
        facts = {"ok": ok, "writer_running": self.store.alive, "last_write": self.store.last_write,
                 "waiting_to_save": self.store.waiting, "waiting_limit": self.store.max_waiting,
                 "open_connections": self.open, "connection_limit": self.max_connections,
                 "up_seconds": int(time.monotonic() - self.started), "counts": self.counts}
        return (200 if ok else 503), json.dumps(facts).encode(), []

    async def _save(self, headers, body):
        # Our page script keeps the answers itself, so under load it gets a tiny reply.
        scripted = headers.get("x-storm-page") == "1"
        try:
            values = parse(body)
        except BadForm:
            self._failed("unreadable", "form body")
            return 400, pages.message_page(
                "We could not read that", "NOT SENT. Go back to the form and try again."), [
                ("X-Storm-Intake", "unreadable")]
        record, errors = validate(values)
        if errors:
            self.counts["needs_fix"] += 1
            return 422, pages.form_page(values, errors), [("X-Storm-Intake", "fix")]

        def problem(state, headline, text, seconds):
            page = b"" if scripted else pages.form_page(values, problem=(headline, text))
            return 503, page, [("X-Storm-Intake", state), ("Retry-After", str(seconds))]

        try:
            waiting = asyncio.wrap_future(self.store.submit(record))
            done, _ = await asyncio.wait([waiting], timeout=self.save_wait)
            if not done:
                waiting.add_done_callback(lambda f: f.cancelled() or f.exception())
                self._failed("save_unsure", f"no answer from the disk in {self.save_wait} s")
                return problem("unsure", "WE ARE NOT SURE IT WAS SAVED.",
                               "Your answers are still here. Wait 10 seconds. " + AGAIN, 10)
            result = waiting.result()
        except Busy:
            self.counts["busy"] += 1
            # Spread the retries out so they do not all land at once.
            seconds = random.randint(5, 20)
            return problem("busy", "NOT SENT.",
                           f"Too many people are sending right now. Your answers are still "
                           f"here. Wait {seconds} seconds. {AGAIN}", seconds)
        except SaveFailed:
            self.counts["save_failed"] += 1
            return problem("failed", "NOT SENT.",
                           "Our system could not save it. Your answers are still here. "
                           "Wait 10 seconds. " + AGAIN, 10)
        self.counts["saved_" + result["outcome"]] += 1
        return 200, pages.saved_page(record, result), [
            ("X-Storm-Intake", "saved"), ("X-Storm-Ref", result["ref"])]
