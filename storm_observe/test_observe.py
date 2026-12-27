import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from storm_observe import Observer, RUNS, load
from storm_observe.sample import running


class LocalCase(unittest.TestCase):
    def setUp(self):
        RUNS.mkdir(exist_ok=True)
        folder = TemporaryDirectory(dir=RUNS)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.log = self.root / "events.jsonl"

    def events(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]


class ObserverTests(LocalCase):
    def test_health_probes_directory_and_queue(self):
        status = Observer(self.log, self.root, lambda: 7).health()
        self.assertTrue(status["ok"] and status["process_up"] and status["storage_writable"])
        self.assertEqual(status["queue_depth"], 7)
        self.assertEqual(status["error_counts"], {})
        self.assertEqual(list(self.root.iterdir()), [self.log])

    def test_probe_failures_are_independent_and_visible(self):
        def broken():
            raise RuntimeError("private-fixture")
        status = Observer(self.log, self.root / "absent", broken).health()
        self.assertFalse(status["ok"])
        self.assertFalse(status["storage_writable"])
        self.assertEqual(status["queue_depth"], "unknown")
        self.assertEqual(status["errors"], ["storage_probe_failed", "queue_probe_failed"])
        self.assertEqual(status["errors"], self.events()[0]["errors"])
        self.assertNotIn("private-fixture", self.log.read_text() + str(status))

    def test_missing_and_invalid_queue_are_never_zero(self):
        for probe in (None, lambda: -1, lambda: True, lambda: None):
            result = Observer(self.log, self.root, probe).health()
            self.assertFalse(result["ok"])
            self.assertEqual(result["queue_depth"], "unknown")

    def test_log_failure_falls_back_and_preserves_exception(self):
        obs = Observer(self.root / "absent" / "log", self.root, lambda: 0)
        with redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(RuntimeError), obs.request("delivery"):
                raise RuntimeError("private-fixture")
            status = obs.health()
        self.assertFalse(status["ok"])
        self.assertEqual(status["error_counts"], {"handler_exception": 1, "log_write_failed": 2})
        first = json.loads(err.getvalue().splitlines()[0])
        self.assertEqual(first["errors"], ["handler_exception", "log_write_failed"])
        self.assertNotIn("private-fixture", err.getvalue())

    def test_requests_record_failure_without_raw_data(self):
        obs = Observer(self.log, self.root, lambda: 0)
        with self.assertRaises(RuntimeError), obs.request("/private-fixture"):
            raise RuntimeError("private-fixture")
        with obs.request("intake") as req:
            req.status = 429
        with obs.request("delivery"):
            pass
        health = obs.health()
        failure, rejected, missing, _ = self.events()
        self.assertNotIn("private-fixture", self.log.read_text())
        self.assertEqual(failure["operation"], "unknown")
        self.assertEqual(failure["errors"], ["handler_exception"])
        self.assertEqual(rejected["status"], 429)
        self.assertGreaterEqual(rejected["duration_ms"], 0)
        self.assertEqual(missing["status"], "unknown")
        self.assertEqual(health["requests"], 3)
        self.assertEqual(health["error_counts"],
                         {"handler_exception": 1, "http_429": 1, "status_unknown": 1})


class LoadTests(LocalCase):
    def test_nearest_rank(self):
        samples = list(range(1, 21))
        self.assertEqual([load.percentile(samples, p) for p in (50, 90, 95, 99)], [10, 18, 19, 20])
        self.assertEqual(load.percentile([3], 99), 3)
        self.assertEqual(load.percentile([], 95), "unknown")

    def test_rejects_unsafe_urls_before_connection(self):
        bad = [
            "https://127.0.0.1:55555", "http://localhost:55555", "http://127.0.0.1:8768",
            "http://127.0.0.1:8792", "http://127.0.0.1:65536", "http://127.0.0.1:55555//host",
            "http://127.0.0.1:55555@elsewhere.invalid/", "http://127.0.0.1.example:55555",
            "http://192.0.2.1:55555", "http://[::1]:55555", "http://127.0.0.1:55555/\r\n",
            "http://user@127.0.0.1:55555/", "http://127.0.0.1:55555/?private-fixture",
        ]
        with patch.object(load.http.client, "HTTPConnection") as connection:
            for url in bad:
                with self.subTest(url=url), self.assertRaises(load.InputError):
                    load.run(url)
            connection.assert_not_called()

    def test_bounds(self):
        for kwargs in ({"requests": 0}, {"requests": 10001}, {"concurrency": 17},
                       {"timeout": float("nan")}, {"timeout": 0}, {"template": b"bad"}):
            with self.assertRaises(load.InputError):
                load.run("http://127.0.0.1:55555", **kwargs)

    def test_redirect_is_counted_without_following(self):
        with patch.object(load.http.client, "HTTPConnection") as connection:
            reply = connection.return_value.getresponse.return_value.__enter__.return_value
            reply.status, reply.length = 302, 0
            reply.read.return_value = b""
            result = load.run("http://127.0.0.1:55555/", requests=1)
            connection.assert_called_once_with("127.0.0.1", 55555, timeout=3.0)
            connection.return_value.request.assert_called_once_with("GET", "/")
            self.assertEqual(result["errors"], {"http_302": 1})

    def test_transport_and_partial_responses(self):
        with patch.object(load.http.client, "HTTPConnection") as connection:
            reply = connection.return_value.getresponse.return_value.__enter__.return_value
            reply.status, reply.length = 200, 50
            reply.read.side_effect = [b"short", TimeoutError("private-fixture")]
            result = load.run("http://127.0.0.1:55555/", requests=2, concurrency=1)
            self.assertEqual(result["status_counts"], {"200": 2})
            self.assertEqual(result["errors"], {"incomplete_response": 1, "timeout": 1})
            self.assertEqual(result["succeeded"], 0)
            self.assertNotIn("private-fixture", str(result))

    def test_refused_connection_has_unknown_status(self):
        with patch.object(load.http.client, "HTTPConnection") as connection:
            connection.return_value.request.side_effect = ConnectionRefusedError("private-fixture")
            result = load.run("http://127.0.0.1:55555/", requests=1)
            self.assertEqual(result["status_counts"], {"unknown": 1})
            self.assertEqual(result["errors"], {"connection_refused": 1})
            self.assertNotIn("private-fixture", str(result))

    def test_post_substitutes_only_in_request(self):
        with patch.object(load, "attempt", return_value=(201, None, 1.5)) as send:
            result = load.run("http://127.0.0.1:55555/private-fixture", requests=2,
                              concurrency=1, template=b'{"id":"private-fixture-{{i}}"}')
            self.assertEqual([call.args[3] for call in send.call_args_list],
                             [b'{"id":"private-fixture-1"}', b'{"id":"private-fixture-2"}'])
            self.assertNotIn("private-fixture", str(result))

    def test_cli_writes_errors_without_overwriting(self):
        output = self.root / "result.json"
        with running(self.log) as base, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            args = ["load", base + "/fail", "-n", "3", "-c", "2", "--output", str(output)]
            with patch.object(sys, "argv", args):
                self.assertEqual(load.main(), 1)
                self.assertEqual(load.main(), 2)
        result = json.loads(output.read_text())
        self.assertEqual(result["failed"], 3)
        self.assertEqual(result["errors"], {"http_503": 3})
        self.assertEqual(result["status_counts"], {"503": 3})
        self.assertEqual(len(self.events()), 3)

    def test_concurrent_success_and_unknown_health(self):
        with running(self.log) as base:
            result = load.run(base + "/ok", requests=8, concurrency=3)
            health = load.run(base + "/health", requests=1)
        self.assertEqual(result["status_counts"], {"200": 8})
        self.assertEqual(result["failed"], 0)
        self.assertGreater(result["requests_per_second"], 0)
        self.assertEqual(health["errors"], {"http_503": 1})
        events = self.events()
        self.assertEqual(sum(event.get("status") == 200 for event in events), 8)
        self.assertEqual([e["errors"] for e in events if e["event"] == "health"],
                         [["queue_unconfigured"]])
