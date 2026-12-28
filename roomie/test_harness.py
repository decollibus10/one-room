# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import harness as h

DEMO = Path(__file__).with_name("demo.json").read_bytes()
ROW = json.loads(DEMO)[0]
TASK = h.Task.parse(ROW)
ALLOW = "--allow=numbers.sort"
GRANTS = frozenset({h.CAP})


def cli(*args, data=DEMO):
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        code = h.main(list(args), io.BytesIO(data))
    return code, output.getvalue()


class Proof(unittest.TestCase):
    def setUp(self):
        self.engine = h.Harness()

    def test_cli(self):
        command = [sys.executable, "-I", str(Path(h.__file__)), "run", ALLOW]
        result = subprocess.run(command, input=DEMO, capture_output=True, check=True)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(result.stdout.decode().splitlines(), [
            '{"version":"0.1.0-rc1","status":"success","tool":"local.sort",'
            '"verification":"pass","receipts":[{"result":[-1,2,7,7],"attempts":1,'
            '"replay":false},{"result":[-1,2,7,7],"attempts":1,"replay":true}]}'])

    def test_replay_and_permission(self):
        with patch.object(h, "local_sort", wraps=h.local_sort) as tool:
            receipt, replay = self.engine.execute(TASK, GRANTS)
            self.assertFalse(replay)
            self.assertEqual(self.engine.execute(TASK, GRANTS), (receipt, True))
            with self.assertRaisesRegex(h.Rejected, "permission_denied"):
                self.engine.execute(TASK, frozenset())
            with self.assertRaisesRegex(h.Rejected, "key_conflict"):
                self.engine.execute(h.Task.parse(dict(ROW, values=[0])), GRANTS)
            tool.assert_called_once_with(TASK.values)

    def test_denials(self):
        with patch.object(h, "local_sort") as tool:
            for fields, args, expected in [
                ({}, [], "permission_denied"),
                ({"route": "paid"}, [ALLOW], "route_denied"),
                ({"route": "free-api"}, [ALLOW], "route_denied"),
                ({"capability": "shell"}, [ALLOW], "unknown_capability")]:
                code, out = cli("run", *args, data=json.dumps([dict(ROW, **fields)]).encode())
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(out)["status"], expected)
            tool.assert_not_called()

    def test_contract(self):
        for fields in [{"values": [True]}, {"values": [1.1]}, {"values": []},
                       {"values": [0]*129}, {"allow": True}, {"key": "../x"},
                       {"values": [1000001]}, {"route": None}]:
            with self.assertRaises(h.Rejected):
                h.Task.parse(dict(ROW, **fields))
        for bad in [b'[]', b'{}', b'[{"key":"a","key":"b"}]', b'X'*65537, b'\xff']:
            self.assertEqual(cli("run", ALLOW, data=bad)[0], 1)

    def test_retry(self):
        with patch.object(h, "local_sort", side_effect=[TimeoutError, (-1, 2, 7, 7)]) as tool:
            receipt, _ = self.engine.execute(TASK, GRANTS)
            self.assertEqual(receipt.attempts, 2)
            self.assertEqual(tool.call_count, 2)

    def test_retry_limit(self):
        for error, count in [(TimeoutError, 2), (RuntimeError, 1)]:
            with patch.object(h, "local_sort", side_effect=error) as tool:
                with self.assertRaises(h.Rejected):
                    self.engine.execute(TASK, GRANTS)
                self.assertEqual(tool.call_count, count)
                self.assertFalse(self.engine.completed)

    def test_verify(self):
        for wrong in [(7, -1, 7, 2), (-1, 2, 7), (-1, 2, 7, 8)]:
            with patch.object(h, "local_sort", return_value=wrong):
                with self.assertRaisesRegex(h.Rejected, "verification_failed"):
                    self.engine.execute(TASK, GRANTS)
                self.assertFalse(self.engine.completed)

    def test_feedback(self):
        private = json.dumps([dict(ROW, key="secret-key", values=[987654])]).encode()
        self.assertEqual(cli("feedback", ALLOW, "--worked=receipt", data=private),
                         (0, "## Offline harness feedback\n- version: 0.1.0-rc1\n"
                          "- status: success\n- tool: local.sort\n- verification: pass\n"
                          "- What worked: receipt\n- What didn't: unspecified\n"))
        for payload in [b'private@example.invalid', b'[{"prompt":"secret-key"}]']:
            code, draft = cli("feedback", data=payload)
            self.assertEqual(code, 1)
            self.assertNotIn("private", draft)
            self.assertNotIn("secret", draft)

    def test_reject_feedback_fields(self):
        for bad in ["--worked=token", "--failed=retry\n@someone", "--post",
                    "--file=/private/path", "--worked=setup"]:
            self.assertEqual(cli("feedback", "--worked=setup", bad), (2, "invalid_options\n"))

    def test_offline_no_submit(self):
        with (patch("socket.socket") as net, patch("socket.getaddrinfo") as dns,
              patch("webbrowser.open") as browser, patch("subprocess.Popen") as process,
              patch("os.system") as shell):
            for mode in ("run", "feedback"):
                self.assertEqual(cli(mode, ALLOW)[0], 0)
                self.assertEqual(cli(mode)[0], 1)
            for mock in (net, dns, browser, process, shell):
                mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
