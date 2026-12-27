import gzip
import json
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

from helpers import FORM, ROOT, Running, answers, ask, main_part
from storm_intake.store import read_queue


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "intake.db"

    def run_server(self, **options):
        server = Running(self.db, **options)
        self.addCleanup(server.__exit__)
        return server

    def raw(self, port, data, wait=5):
        with socket.create_connection(("127.0.0.1", port), timeout=wait) as s:
            s.sendall(data)
            got = b""
            while chunk := s.recv(65536):
                got += chunk
            return got.decode("utf-8", "replace")


class Pages(Case):
    def test_form_is_light_self_contained_and_911_comes_first(self):
        reply = self.run_server().ask()
        self.assertEqual(reply.status, 200)
        self.assertLess(reply.text.index('href="tel:911"'), reply.text.index("<form"))
        for word in ("Downed wires", "gas smell", "fire"):
            self.assertIn(word, reply.text)
        self.assertNotRegex(reply.text, r'(src|href)="(https?:)?//')
        self.assertLess(len(reply.text.encode()), 14_000)
        self.assertEqual(reply.headers["Cache-Control"], "no-store")

    def test_every_box_has_a_label(self):
        text = self.run_server().ask().text
        for field in ("name", "phone", "address", "zip", "details"):
            self.assertIn(f'for="{field}"', text)

    def test_each_form_gets_its_own_id(self):
        server = self.run_server()
        ids = {re.search(r'name="request_id" value="([0-9a-f]{32})"', server.ask().text)[1]
               for _ in range(5)}
        self.assertEqual(len(ids), 5)

    def test_gzip(self):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.run_server().port, timeout=10)
        conn.request("GET", "/", headers={"Accept-Encoding": "gzip"})
        body = conn.getresponse().read()
        conn.close()
        self.assertLess(len(body), 5_500)
        self.assertIn(b"tel:911", gzip.decompress(body))

    def test_unknown_page_and_wrong_method_are_visible(self):
        server = self.run_server()
        self.assertEqual(server.ask(path="/nope").status, 404)
        self.assertEqual(server.ask("DELETE", "/request").status, 405)
        self.assertEqual(server.ask(path="/request").headers["Location"], "./")


class Sending(Case):
    def test_plain_form_send_shows_confirmation_after_it_is_stored(self):
        server = self.run_server()
        reply = server.send(answers(urgency="urgent"))
        rows = read_queue(self.db)
        self.assertEqual((reply.status, len(rows)), (200, 1))
        self.assertIn("We got your request", reply.text)
        self.assertIn(rows[0]["ref"], reply.text)
        self.assertIn("(732) 555-0001", reply.text)
        self.assertEqual(reply.headers["X-Storm-Intake"], "saved")

    def test_retry_after_a_lost_reply_is_stored_once(self):
        server = self.run_server()
        body = urlencode(answers())
        s = socket.create_connection(("127.0.0.1", server.port))
        s.sendall((f"POST /request HTTP/1.1\r\nHost: x\r\nContent-Length: {len(body)}\r\n\r\n{body}").encode())
        s.close()  # The phone loses signal before the reply.
        deadline = time.monotonic() + 5
        while not read_queue(self.db) and time.monotonic() < deadline:
            time.sleep(0.02)
        reply = server.send(answers())
        self.assertIn("We already had this one", reply.text)
        self.assertEqual(len(read_queue(self.db)), 1)

    def test_danger_confirmation_repeats_911(self):
        reply = self.run_server().send(answers(urgency="danger"))
        self.assertIn("call 911 now", main_part(reply.text))

    def test_mistakes_are_explained_and_answers_come_back_safely(self):
        server = self.run_server()
        reply = server.send(answers(name='<script>alert("x")</script>', phone="123"))
        self.assertEqual(reply.status, 422)
        self.assertIn("Enter a 10-digit phone number", reply.text)
        self.assertNotIn('<script>alert("x")', reply.text)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)", reply.text)
        self.assertIn(f'value="{1:032x}"', reply.text)  # Same ID, so the fixed form is one request.
        self.assertEqual(read_queue(self.db), [])

    def test_unreadable_requests_get_a_page(self):
        port = self.run_server().port
        cases = {
            "413": b"POST /request HTTP/1.1\r\nContent-Length: 40000\r\n\r\n" + b"x" * 40000,
            "411": b"POST /request HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
            "431": b"GET / HTTP/1.1\r\nX: " + b"x" * 40000 + b"\r\n\r\n",
            "400": b"hello\r\n\r\n",
        }
        for status, data in cases.items():
            with self.subTest(status):
                text = self.raw(port, data)
                self.assertTrue(text.startswith(f"HTTP/1.1 {status} "), text[:80])
                self.assertIn("NOT SENT", text)
        bad = ask(port, "POST", "/request", b"\xff\xfe", FORM)
        self.assertEqual(bad.status, 400)
        self.assertIn("NOT SENT", bad.text)

    def test_one_connection_can_be_reused(self):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.run_server().port, timeout=10)
        for n in range(1, 6):
            conn.request("POST", "/request", urlencode(answers(n)), FORM)
            self.assertEqual(conn.getresponse().read().count(b"We got your request"), 2)
        conn.close()
        self.assertEqual(len(read_queue(self.db)), 5)


class Overload(Case):
    def hold_disk(self):
        other = sqlite3.connect(self.db, isolation_level=None, check_same_thread=False)
        other.execute("BEGIN IMMEDIATE")
        self.addCleanup(other.close)
        return other

    def test_full_line_gives_503_with_answers_kept_then_recovers(self):
        server = self.run_server(store_options={"max_waiting": 2, "batch": 1})
        disk = self.hold_disk()
        replies = {}
        threads = [threading.Thread(target=lambda n=n: replies.update({n: server.send(answers(n))}))
                   for n in range(1, 13)]
        for t in threads:
            t.start()
        deadline = time.monotonic() + 4
        while len(replies) < 9 and time.monotonic() < deadline:
            time.sleep(0.02)
        disk.execute("ROLLBACK")
        for t in threads:
            t.join(20)
        busy = {n: r for n, r in replies.items() if r.status == 503}
        saved = {n: r for n, r in replies.items() if r.status == 200}
        self.assertEqual((len(busy) + len(saved), len(busy) >= 9), (12, True))
        for n, reply in busy.items():
            self.assertTrue(5 <= int(reply.headers["Retry-After"]) <= 20)
            self.assertIn("Too many people are sending", reply.text)
            self.assertIn(f"Test Person {n}", reply.text)
            self.assertIn(f"{n:032x}", reply.text)
        self.assertEqual(len(read_queue(self.db)), len(saved))
        for n in busy:
            self.assertEqual(server.send(answers(n)).status, 200)
        self.assertEqual(len(read_queue(self.db)), 12)

    def test_page_script_gets_a_tiny_busy_reply(self):
        server = self.run_server(store_options={"busy_ms": 50})
        self.hold_disk()
        reply = server.send(answers(), {"X-Storm-Page": "1"})
        self.assertEqual((reply.status, reply.text), (503, ""))
        self.assertEqual(reply.headers["X-Storm-Intake"], "failed")

    def test_disk_failure_is_visible_and_health_turns_red(self):
        server = self.run_server(store_options={"busy_ms": 50})
        self.assertEqual(server.ask(path="/healthz").status, 200)
        disk = self.hold_disk()
        reply = server.send(answers())
        self.assertEqual(reply.status, 503)
        self.assertIn("NOT SENT", reply.text)
        self.assertIn("could not save it", reply.text)
        self.assertEqual(server.ask(path="/healthz").status, 503)
        disk.execute("ROLLBACK")
        self.assertEqual(server.send(answers()).status, 200)
        health = server.ask(path="/healthz")
        self.assertEqual((health.status, json.loads(health.text)["counts"]["save_failed"]), (200, 1))

    def test_slow_disk_says_not_sure_and_retry_is_safe(self):
        server = self.run_server(save_wait=0.3)
        disk = self.hold_disk()
        reply = server.send(answers())
        self.assertEqual(reply.status, 503)
        self.assertIn("NOT SURE", reply.text)
        self.assertNotIn("NOT SENT", main_part(reply.text))
        disk.execute("ROLLBACK")
        self.assertEqual(server.send(answers()).status, 200)
        self.assertEqual(len(read_queue(self.db)), 1)

    def test_too_many_connections_gets_a_page(self):
        server = self.run_server(max_connections=3)
        idle = [socket.create_connection(("127.0.0.1", server.port)) for _ in range(3)]
        time.sleep(0.2)
        text = self.raw(server.port, b"GET / HTTP/1.1\r\n\r\n")
        self.assertTrue(text.startswith("HTTP/1.1 503 "))
        self.assertIn("Retry-After: 20", text)
        self.assertIn("tel:911", text)
        for s in idle:
            s.close()
        time.sleep(0.2)
        self.assertEqual(server.ask().status, 200)

    def test_too_slow_request_gets_a_page(self):
        server = self.run_server(first_wait=0.3, body_wait=0.3)
        for data in (b"GET / HT", b"POST /request HTTP/1.1\r\nContent-Length: 50\r\n\r\nname="):
            text = self.raw(server.port, data)
            self.assertTrue(text.startswith("HTTP/1.1 408 "), text[:60])


class Process(Case):
    """The real command, as its own process."""

    def start(self, *extra):
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "intake.py"), "serve", "--port", "0", "--db", str(self.db), *extra],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.kill)
        return proc, int(re.search(r"127\.0\.0\.1:(\d+)", proc.stdout.readline())[1])

    def test_confirmed_requests_survive_a_hard_kill(self):
        proc, port = self.start()
        refs = {}
        for n in range(1, 26):
            reply = ask(port, "POST", "/request",
                        urlencode(answers(n, urgency="danger" if n == 25 else "soon")), FORM)
            refs[n] = reply.headers["X-Storm-Ref"]
        proc.kill()
        proc.wait(10)
        _, port = self.start()
        again = ask(port, "POST", "/request", urlencode(answers(7)), FORM)
        self.assertEqual(again.headers["X-Storm-Ref"], refs[7])
        self.assertIn("already had this one", again.text)
        rows = read_queue(self.db)
        self.assertEqual({r["ref"] for r in rows}, set(refs.values()))
        self.assertEqual(rows[0]["ref"], refs[25])

    def test_list_command_and_visible_errors(self):
        def run(*args):
            return subprocess.run([sys.executable, str(ROOT / "intake.py"), *args],
                                  capture_output=True, text=True, encoding="utf-8", timeout=30)
        missing = run("list", "--db", str(self.db))
        self.assertEqual(missing.returncode, 1)
        self.assertIn("ERROR", missing.stderr)
        self.assertNotEqual(run("serve", "--port", "8768", "--db", str(self.db)).returncode, 0)
        _, port = self.start()
        ask(port, "POST", "/request", urlencode(answers(name="Zoë Ñúñez")), FORM)
        self.assertIn("Zoë Ñúñez", run("list", "--db", str(self.db)).stdout)
        row = json.loads(run("list", "--json", "--db", str(self.db)).stdout)
        self.assertEqual((row["name"], row["phone"]), ("Zoë Ñúñez", "7325550001"))
        taken = run("serve", "--port", str(port), "--db", str(self.db))
        self.assertEqual(taken.returncode, 1)
        self.assertIn("ERROR", taken.stderr)


if __name__ == "__main__":
    unittest.main()
