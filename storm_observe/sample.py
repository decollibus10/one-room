"""Disposable HTTP target. Run from the repository root with -m storm_observe.sample."""

import json
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

from . import Observer, RUNS


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Replace the built-in raw request-line access log with Observer events.
        pass

    def log_error(self, *args):
        print('{"event":"sample_connection_error"}', file=sys.stderr, flush=True)

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, *args):
        with self.server.observer.request("sample") as request:
            request.status = int(code)
            self.reply(code, {"error": "invalid_request"})

    def do_GET(self):
        observer = self.server.observer
        with observer.request("health" if self.path == "/health" else "sample") as request:
            if self.path == "/health":
                data = observer.health()
                request.status = 200 if data["ok"] else 503
            elif self.path == "/ok":
                request.status, data = 200, {"ok": True}
            elif self.path == "/fail":
                request.status, data = 503, {"error": "simulated_failure"}
            else:
                request.status, data = 404, {"error": "missing_route"}
            self.reply(request.status, data)


class Server(ThreadingHTTPServer):
    daemon_threads = False
    request_queue_size = 32

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        return connection, address

    def handle_error(self, request, client_address):
        print('{"event":"sample_handler_failed"}', file=sys.stderr, flush=True)


def sample(log_path):
    # The sample has no business queue. Its readiness correctly stays unknown.
    server = Server(("127.0.0.1", 0), Handler)
    server.observer = Observer(log_path, log_path.parent)
    return server


@contextmanager
def running(log_path):
    with sample(log_path) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    RUNS.mkdir(exist_ok=True)
    log = RUNS / f"sample-{uuid4().hex}.jsonl"
    with sample(log) as server:
        print(f"http://127.0.0.1:{server.server_port}/ok  log: storm_observe/runs/{log.name}",
              flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Sample stopped.")
