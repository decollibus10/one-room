import csv
from collections import Counter
import io
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from limits import RateLimit
from server import Server
from storage import PAGE_SIZE, all_rows, connect, import_rows, mark_called, page


def record(key="a", **changes):
    return dict({
        "contractor_id": "crew-a", "id": key, "received_at": "2026-12-28T12:00:00Z",
        "emergency": False, "name": "Sample Caller", "phone": "201-555-0100",
        "location": "Test Town, NJ", "service": "Tree", "notes": "",
    }, **changes)


class LocalList(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "calls.sqlite3"
        self.load(record())

    def load(self, *rows):
        return import_rows(self.path, "crew-a", map(json.dumps, rows))

    def test_priority_oldest_first_ties_and_called_last(self):
        self.load(record("d", emergency=True), record("c", emergency=True),
                  record("b", emergency=True, received_at="2026-12-28T10:00:00Z"),
                  record("e", received_at="2026-12-28T09:00:00Z"))
        with closing(connect(self.path)) as db:
            mark_called(db, "c")
            self.assertEqual([r["id"] for r in all_rows(db)], ["b", "d", "e", "a", "c"])
            self.assertEqual([r["id"] for r in page(db, True)[0]], ["c"])

    def test_mark_replay_preserves_original_timestamp_and_import_is_idempotent(self):
        stamp = "2026-12-28T13:00:00Z"
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE callbacks SET called_at=?", (stamp,))
        self.assertEqual(self.load(record()), (0, 1))
        with closing(connect(self.path)) as db:
            mark_called(db, "a")
            self.assertEqual([r["called_at"] for r in all_rows(db)], [stamp])

    def test_reject_mixed_contractors_conflicts_and_bad_data_atomically(self):
        for bad in [record("b", contractor_id="crew-b"), record(notes="different"),
                    record("b", emergency="false"), record("b", phone="bad"),
                    record("b", received_at="yesterday"), record("../other")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.load(record("new"), bad)
            with closing(connect(self.path)) as db:
                self.assertEqual([r["id"] for r in all_rows(db)], ["a"])

    def test_cursor_survives_status_change_and_priority_boundary(self):
        self.load(*(record(f"z{i:02}", emergency=True) for i in range(PAGE_SIZE + 1)))
        with closing(connect(self.path)) as db:
            rows, more = page(db, False)
            self.assertTrue(more)
            self.assertEqual(len(rows), PAGE_SIZE)
            mark_called(db, rows[-1]["id"])
            rest, more = page(db, False, rows[-1]["id"])
            self.assertFalse(more)
            self.assertEqual([r["id"] for r in rest], [f"z{PAGE_SIZE:02}", "a"])

    def serve(self, **kwargs):
        server = Server(self.path, "crew-a", **kwargs)
        self.addCleanup(server.server_close)
        self.assertGreater(server.server_port, 10000)
        self.server = server
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def request(self, path="/", method="GET", **headers):
        if method == "POST":
            headers.setdefault("Origin", "http://" + self.server.host)
        with closing(HTTPConnection(*self.server.server_address, timeout=3)) as conn:
            conn.request(method, path, headers=headers)
            with conn.getresponse() as reply:
                body = reply.read()
                self.assertEqual(int(reply.headers["Content-Length"]), len(body))
                self.assertEqual(reply.headers["Cache-Control"], "no-store")
                return reply.status, reply.headers, body.decode()

    def test_mobile_view_and_safe_text(self):
        self.load(record("storm", name="<script>alert(1)</script>", emergency=True))
        self.serve()
        status, _, body = self.request()
        self.assertEqual(status, 200)
        self.assertIn("name=viewport", body)
        self.assertIn('href="tel:2015550100"', body)
        self.assertNotIn("<script", body)
        self.assertLess(body.index("&lt;script&gt;"), body.index("Sample Caller"))
        self.assertIn('action="/called/storm"', body)
        self.assertLess(len(body.encode()), 4096)

    def test_mark_redirect_confirmation_repeat_and_missing(self):
        self.serve()
        self.assertEqual(self.request()[1]["Referrer-Policy"], "same-origin")
        for _ in range(2):
            status, headers, _ = self.request("/called/a", "POST")
            self.assertEqual(status, 303)
            status, _, body = self.request(headers["Location"])
            self.assertEqual(status, 200)
            self.assertIn("#a called back at", body)
            self.assertNotIn("Sample Caller", body)
        called = self.request("/called")[2]
        self.assertIn("Sample Caller", called)
        self.assertNotIn("<form", called)
        self.assertEqual(self.request("/called/missing", "POST")[0], 404)
        self.assertEqual(self.request("/called/a")[0], 404)

    def test_wrong_host_cross_origin_and_invalid_cursor_fail_visibly(self):
        self.serve()
        self.assertEqual(self.request(Host="example.invalid")[0], 403)
        self.assertEqual(self.request("/called/a", "POST", Origin="null")[0], 403)
        self.assertEqual(self.request("/?after=%3Cscript%3E")[0], 400)
        self.assertEqual(self.request("/?after=absent")[0], 404)
        self.assertIn("Sample Caller", self.request()[2])

    def test_csv_quoting_unicode_formula_guard_and_status(self):
        notes = 'Roof, "north"\r\nCafé'
        self.load(record("b", emergency=True, name=" \t=1+1", notes=notes, location="@demo",
                         phone="+12015550100", service="-demo"))
        with closing(connect(self.path)) as db:
            mark_called(db, "a")
        self.serve()
        status, headers, body = self.request("/callbacks.csv")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn('""north""', body)
        rows = list(csv.DictReader(io.StringIO(body, newline="")))
        self.assertEqual([r["id"] for r in rows], ["b", "a"])
        self.assertEqual(rows[0]["notes"], notes)
        for key in ("name", "phone", "location", "service"):
            self.assertTrue(rows[0][key].startswith("'"))
        self.assertEqual(rows[0]["called_at"], "")
        self.assertTrue(rows[1]["called_at"].endswith("Z"))

    def test_print_and_csv_include_all_pages(self):
        self.load(*(record(f"z{i:02}", notes="<b>test</b>") for i in range(PAGE_SIZE)))
        self.serve()
        first = self.request()[2]
        self.assertEqual(first.count("<article"), PAGE_SIZE)
        self.assertIn('?after=z18', first)
        self.assertIn("#z19", self.request("/?after=z18")[2])
        printed = self.request("/print")[2]
        self.assertEqual(printed.count("<article"), PAGE_SIZE + 1)
        self.assertIn("&lt;b&gt;test&lt;/b&gt;", printed)
        self.assertNotIn("<form", printed)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(self.request("/callbacks.csv")[2])))),
                         PAGE_SIZE + 1)

    def test_client_limit_429_and_expiry_across_routes(self):
        now = [0.0]
        self.serve(limiter=RateLimit(per_client=1, total=5, window=10, clock=lambda: now[0]))
        self.assertEqual(self.request()[0], 200)
        now[0] = 2.75
        status, headers, body = self.request("/called/a", "POST", **{"X-Forwarded-For": "192.0.2.1"})
        self.assertEqual(status, 429)
        self.assertEqual(headers["Retry-After"], "8")
        self.assertIn("Try again in 8 seconds", body)
        now[0] = 10
        self.assertIn("Sample Caller", self.request("/callbacks.csv")[2])

    def test_small_http_burst(self):
        self.load(*(record(f"sample-{i}") for i in range(99)))
        self.serve(limiter=RateLimit(per_client=12, total=60, window=60, clock=lambda: 0))
        with redirect_stderr(io.StringIO()) as log, ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(self.request, ["/"] * 100))
        counts = Counter(status for status, _, _ in responses)
        self.assertEqual(counts, {200: 12, 429: 88}, log.getvalue())
        for status, headers, body in responses:
            if status == 200:
                self.assertEqual(body.count("<article"), PAGE_SIZE)
            else:
                self.assertEqual(headers["Retry-After"], "60")

    def test_global_limit_429_across_clients(self):
        limiter = RateLimit(per_client=5, total=2, window=30, clock=lambda: 0)
        self.assertEqual(limiter.retry_after("client-a"), 0)
        self.serve(limiter=limiter)
        self.assertEqual(self.request("/print")[0], 200)
        status, headers, _ = self.request()
        self.assertEqual((status, headers["Retry-After"]), (429, "30"))

    def test_saturated_worker_pool_503_and_recovery(self):
        self.serve(workers=1)
        with self.server.slots:
            status, headers, body = self.request()
            self.assertEqual((status, headers["Retry-After"]), (503, "5"))
            self.assertIn("busy", body)
        self.assertEqual(self.request()[0], 200)

    def test_sqlite_locked_503_then_retry(self):
        self.serve()
        with closing(connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            status, headers, body = self.request("/called/a", "POST")
            self.assertEqual((status, headers["Retry-After"]), (503, "5"))
            self.assertIn("Try again", body)
            db.rollback()
        self.assertIn("Sample Caller", self.request()[2])
        self.assertEqual(self.request("/called/a", "POST")[0], 303)

    def test_unexpected_failure_has_plain_error_without_private_details(self):
        self.serve()
        with patch("server.queue_html", side_effect=RuntimeError("private details")):
            status, _, body = self.request()
        self.assertEqual(status, 500)
        self.assertIn("Refresh", body)
        self.assertNotIn("private details", body)

    def test_export_disk_failure_is_not_partial_success(self):
        self.serve()
        with patch("server.TemporaryFile", side_effect=OSError):
            status, _, body = self.request("/callbacks.csv")
        self.assertEqual(status, 503)
        self.assertIn("disk space", body)


class Limits(unittest.TestCase):
    def test_100_attempts_bounded_under_concurrency_and_cleanup(self):
        now = [0]
        limiter = RateLimit(per_client=4, total=12, window=10, clock=lambda: now[0])
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(limiter.retry_after, range(100)))
        self.assertEqual(results.count(0), 12)
        self.assertEqual(results.count(10), 88)
        self.assertEqual(len(limiter.clients), 12)
        now[0] = 10
        self.assertEqual(limiter.retry_after("new"), 0)
        self.assertEqual(list(limiter.clients), ["new"])


if __name__ == "__main__":
    unittest.main()
