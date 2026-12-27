"""Loopback-only contractor viewer. Run with --help for import and serving options."""

import argparse
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryFile
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

from limits import RateLimit
from storage import ID, connect, import_rows, mark_called
from views import export, queue_html


DATA = Path(__file__).resolve().parent / "data"
BUSY = b"The call list is busy. Try again in 5 seconds. Refresh to check any unsaved changes.\n"
BUSY_RESPONSE = (
    b"HTTP/1.0 503 Service Unavailable\r\nContent-Type: text/plain; charset=utf-8\r\n"
    b"Cache-Control: no-store\r\nConnection: close\r\nRetry-After: 5\r\n"
    + f"Content-Length: {len(BUSY)}\r\n\r\n".encode() + BUSY
)


class Server(ThreadingHTTPServer):
    # Wait for database and temporary file handles to close on shutdown.
    daemon_threads = False
    request_queue_size = 32
    allow_reuse_address = False

    def __init__(self, database, contractor, *, limiter=None, workers=8):
        self.database = database
        self.contractor = contractor
        self.limiter = limiter or RateLimit()
        self.slots = BoundedSemaphore(workers)
        # The OS chooses a free ephemeral loopback port.
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def process_request(self, request, address):
        # Acquire before creating the thread, even for slow or incomplete headers.
        if not self.slots.acquire(blocking=False):
            self.reject(request)
            return
        try:
            request.settimeout(5)
            super().process_request(request, address)
        except (OSError, RuntimeError):
            self.slots.release()
            self.reject(request)

    def reject(self, request):
        try:
            request.settimeout(0.1)
            request.sendall(BUSY_RESPONSE)
        except OSError:
            print("Could not deliver the busy response.", file=sys.stderr)
        finally:
            self.shutdown_request(request)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        print("Request failed. Connection closed before completion.", file=sys.stderr)


class Handler(BaseHTTPRequestHandler):
    server_version = "Callbacks"
    sys_version = ""

    def log_request(self, code="-", size="-"):
        # Avoid logging names, IDs, URLs or query strings.
        if isinstance(code, int) and code >= 400:
            print(f"Request returned HTTP {code}", file=sys.stderr)

    def log_message(self, format, *args):
        print("HTTP protocol or connection error.", file=sys.stderr)

    def headers_for(self, status, mime, length, *, retry=None, location=None, download=False):
        self.response_started = True
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        # Same-origin forms need a non-null Origin on POST.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if retry:
            self.send_header("Retry-After", str(retry))
        if location:
            self.send_header("Location", location)
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="callbacks.csv"')
        self.end_headers()

    def reply(self, status, body, mime="text/plain", **options):
        data = body.encode() if isinstance(body, str) else body
        self.headers_for(status, mime, len(data), **options)
        self.wfile.write(data)

    def do_GET(self):
        self.response_started = False
        try:
            self.dispatch()
        except Exception as error:
            print(f"Request failed ({type(error).__name__}).", file=sys.stderr)
            if not self.response_started:
                self.reply(500, "Could not finish the request. Refresh and check the list before retrying.")
            # On a broken transfer, closing early makes the Content-Length mismatch visible.
            self.close_connection = True

    do_POST = do_GET

    def dispatch(self):
        wait = self.server.limiter.retry_after(self.client_address[0])
        if wait:
            return self.reply(429, f"Too many requests. Try again in {wait} seconds.\n", retry=wait)
        origin = "http://" + self.server.host
        if (self.headers.get_all("Host") != [self.server.host]
                or self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none")
                or self.headers.get("Origin", origin) != origin):
            return self.reply(403, "Open the list from its local address.")
        if self.command == "POST" and self.headers.get_all("Origin") != [origin]:
            return self.reply(403, "Mark calls from the local list page.")
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length", "0") != "0":
            return self.reply(400, "This action takes no request body.")
        try:
            url = urlsplit(self.path)
            if url.scheme or url.netloc or url.fragment:
                raise ValueError
            query = parse_qs(url.query, strict_parsing=True, keep_blank_values=True, max_num_fields=1)
            if not set(query) <= {"after", "confirmed"}:
                raise ValueError
            for values in query.values():
                if not ID.fullmatch(values[0]):
                    raise ValueError
        except ValueError:
            return self.reply(400, "Invalid address. Reopen the local call list.")

        try:
            with closing(connect(self.server.database)) as db:
                if self.command == "POST":
                    match = re.fullmatch(r"/called/([A-Za-z0-9_-]{1,64})", url.path)
                    if not match or query:
                        return self.reply(404, "Unknown callback action.")
                    mark_called(db, match[1])
                    return self.reply(303, "Called back.", location=f"/?confirmed={match[1]}")
                if url.path in ("/", "/called"):
                    params = {key: values[0] for key, values in query.items()}
                    html = queue_html(db, self.server.contractor, url.path == "/called",
                                      params.get("after"), params.get("confirmed"))
                    return self.reply(200, html, "text/html")
                if url.path in ("/callbacks.csv", "/print") and not query:
                    return self.send_export(db, url.path == "/print")
                return self.reply(404, "Page not found. Reopen the local call list.")
        except LookupError:
            self.reply(404, "Call not found. Refresh the list and check its status.")
        except sqlite3.OperationalError as error:
            if getattr(error, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                return self.reply(503, BUSY, retry=5)
            self.reply(503, "Cannot access the call list. Check local storage and retry.", retry=5)
        except sqlite3.DatabaseError:
            self.reply(500, "The call list could not be read. Check the local database.")

    def send_export(self, db, printing):
        # Finish the SQLite snapshot before sending 200 or waiting on a slow receiver.
        try:
            output = TemporaryFile(mode="w+", dir=self.server.database.parent,
                                   encoding="utf-8", newline="")
        except OSError:
            return self.reply(503, "Cannot prepare the export. Check local disk space and retry.", retry=5)
        with output:
            try:
                export(db, self.server.contractor, output, printing)
                output.flush()
                length = output.buffer.tell()
                output.seek(0)
            except OSError:
                return self.reply(503, "Export failed. Check local disk space and retry.", retry=5)
            self.headers_for(200, "text/html" if printing else "text/csv", length, download=not printing)
            shutil.copyfileobj(output.buffer, self.wfile, length=65536)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contractor", help="lowercase contractor slug, e.g. crew-a")
    parser.add_argument("--import-jsonl", type=Path, help="import a local batch and exit")
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", args.contractor):
        parser.error("Use 1-48 lowercase ASCII letters, numbers or hyphens, starting with a letter or digit.")
    path = DATA / f"calls-{args.contractor}.sqlite3"
    try:
        if args.import_jsonl:
            DATA.mkdir(exist_ok=True)
            with args.import_jsonl.open(encoding="utf-8-sig") as lines:
                added, repeated = import_rows(path, args.contractor, lines)
            print(f"Imported {added}. Already present: {repeated}.")
            return
        if not path.is_file():
            parser.error("No list for this contractor. Import a JSONL file first.")
        with closing(connect(path)) as db:
            if not db.execute("SELECT 1 FROM callbacks LIMIT 1").fetchone():
                parser.error("List is empty. Check the import.")
        with Server(path, args.contractor) as server:
            print(f"Open http://{server.host}/ on this computer. Ctrl+C stops this viewer.", flush=True)
            server.serve_forever()
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        print("Viewer stopped.")


if __name__ == "__main__":
    main()
