"""Token gating, isolation, kill switch, MCP, and visible errors."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from memoryroom.demo import seed_demo
from memoryroom.server import PilotHandler, PilotServer
from memoryroom.store import Store


class Client:
    def __init__(self, base):
        self.base = base
        self.cookie = ""

    def request(self, path, method="GET", body=None, headers=None, cookie=True):
        data = None
        hdrs = dict(headers or {})
        if body is not None and not isinstance(body, (bytes, bytearray)):
            data = json.dumps(body).encode()
            hdrs.setdefault("Content-Type", "application/json")
        elif isinstance(body, (bytes, bytearray)):
            data = body
        if cookie and self.cookie:
            hdrs["Cookie"] = self.cookie
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read()
                set_cookie = resp.headers.get("Set-Cookie")
                if set_cookie and "or_pilot=" in set_cookie:
                    self.cookie = set_cookie.split(";", 1)[0]
                payload = json.loads(raw.decode()) if raw and "json" in (resp.headers.get("Content-Type") or "") else raw
                return resp.status, payload, resp.headers
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                payload = json.loads(raw.decode())
            except Exception:
                payload = raw.decode()
            return exc.code, payload, exc.headers


class SearchTests(unittest.TestCase):
    """Ranking cases. All notes are invented."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "search.sqlite")
        self.mine = self.store.create_pilot("Mine")["pilot_id"]
        self.other = self.store.create_pilot("Other")["pilot_id"]
        for text in (
            "The ladder is kept in the garage behind the mower.",
            "Deposits for catering orders are due two weeks ahead.",
            "We bake sourdough on Tuesdays and rye on Fridays.",
            "The garage door code changes every quarter.",
            "Printer toner is reordered when one cartridge is left.",
        ):
            self.store.add_memory(self.mine, text, "test")
        self.store.add_memory(self.other, "Other pilot's ladder is in the blue shed.", "test")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def texts(self, query, **kwargs):
        return [hit["text"] for hit in self.store.search(self.mine, query, **kwargs)]

    def test_a_question_finds_the_note(self):
        self.assertIn("ladder", self.texts("Where did I put the ladder?")[0])

    def test_word_endings_and_word_starts_match(self):
        self.assertIn("Deposits", self.texts("when is the catering deposit due")[0])
        self.assertIn("sourdough", self.texts("baking day")[0])
        self.assertIn("cartridge", self.texts("cartr")[0])

    def test_text_inside_a_word_still_matches(self):
        self.assertIn("sourdough", self.texts("urdou")[0])

    def test_nothing_related_returns_nothing(self):
        self.assertEqual(self.texts("What is the wifi password?"), [])

    def test_common_words_alone_do_not_match(self):
        self.assertEqual(self.texts("what should we do about it"), [])

    def test_other_pilot_is_never_returned(self):
        for query in ("blue shed", "ladder", "Other pilot's ladder", ""):
            self.assertFalse([t for t in self.texts(query) if "shed" in t], query)

    def test_empty_query_lists_newest_first_and_limit_holds(self):
        self.assertIn("toner", self.texts("")[0])
        self.assertEqual(len(self.texts("", limit=2)), 2)
        self.assertEqual(len(self.texts("garage", limit=1)), 1)


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["ONEROOM_ADMIN_TOKEN"] = "test-admin-token"
        os.environ.pop("ONEROOM_PILOT_KILL", None)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store = Store(Path(cls.tmp.name) / "test.sqlite")
        cls.httpd = PilotServer(("127.0.0.1", 0), cls.store)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.store.close()
        cls.tmp.cleanup()

    def setUp(self):
        self.store.set_kill_switch(False)
        os.environ.pop("ONEROOM_PILOT_KILL", None)
        self.client = Client(self.base)

    def admin(self):
        return {"X-Admin-Token": "test-admin-token"}

    def create_pilot(self, name):
        status, payload, _ = self.client.request(
            "/api/admin/invites", "POST", {"name": name}, self.admin()
        )
        self.assertEqual(status, 200, payload)
        return payload

    def test_public_status_stays_locked(self):
        status, payload, _ = self.client.request("/api/status")
        self.assertEqual(status, 200)
        self.assertFalse(payload["open"])
        self.assertEqual(
            payload["message"],
            "Shared Memory is locked. It is not ready for the public yet.",
        )

    def test_invite_opens_only_that_pilot(self):
        created = self.create_pilot("Alex")
        guest = Client(self.base)
        status, payload, _ = guest.request("/api/notes")
        self.assertEqual(status, 401)
        self.assertIn("invite", payload["error"].lower())

        invited = Client(self.base)
        status, _, headers = invited.request("/invite/" + created["token"])
        self.assertIn(status, (200, 302))
        # urllib follows redirects; cookie should still be stored if handler saw Set-Cookie.
        # Re-open with Authorization to be sure.
        status, payload, _ = invited.request(
            "/api/status", headers={"Authorization": "Bearer " + created["token"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["open"])
        self.assertEqual(payload["pilot"], "Alex")

    def test_invalid_and_revoked_tokens_show_errors(self):
        status, payload, _ = self.client.request(
            "/api/notes", headers={"Authorization": "Bearer not-a-real-token"}
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "This invite is not valid. Ask for a new invite link.")

        created = self.create_pilot("Riley")
        status, payload, _ = self.client.request(
            "/api/admin/revoke",
            "POST",
            {"token_id": created["token_id"]},
            self.admin(),
        )
        self.assertEqual(status, 200, payload)
        status, payload, _ = self.client.request(
            "/api/notes", headers={"Authorization": "Bearer " + created["token"]}
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "This invite was revoked. Shared Memory is locked.")

    def test_pilot_a_cannot_read_pilot_b(self):
        a = self.create_pilot("Pilot A")
        b = self.create_pilot("Pilot B")
        status, payload, _ = self.client.request(
            "/api/notes",
            "POST",
            {"text": "Alpha secret mango plan", "source": "test-a"},
            {"Authorization": "Bearer " + a["token"]},
        )
        self.assertEqual(status, 200, payload)
        status, payload, _ = self.client.request(
            "/api/notes",
            "POST",
            {"text": "Bravo secret papaya plan", "source": "test-b"},
            {"Authorization": "Bearer " + b["token"]},
        )
        self.assertEqual(status, 200, payload)

        status, payload, _ = self.client.request(
            "/api/notes?q=secret",
            headers={"Authorization": "Bearer " + a["token"]},
        )
        texts = [n["text"] for n in payload["notes"]]
        self.assertTrue(any("mango" in t for t in texts))
        self.assertFalse(any("papaya" in t for t in texts))

        status, payload, _ = self.client.request(
            "/api/notes?q=secret",
            headers={"Authorization": "Bearer " + b["token"]},
        )
        texts = [n["text"] for n in payload["notes"]]
        self.assertTrue(any("papaya" in t for t in texts))
        self.assertFalse(any("mango" in t for t in texts))

    def test_mcp_search_and_propose_are_scoped(self):
        a = self.create_pilot("MCP A")
        b = self.create_pilot("MCP B")
        self._mcp(a["token"], "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}})
        status, payload = self._mcp_call(a["token"], "memory_propose", {"text": "Saved once from tool A: kiln code 17", "source": "tool-a"})
        self.assertEqual(status, 200, payload)
        self.assertFalse(payload["result"]["isError"])

        status, payload = self._mcp_call(b["token"], "memory_search", {"query": "kiln"})
        self.assertEqual(status, 200, payload)
        self.assertIn("No notes matched", payload["result"]["content"][0]["text"])

        status, payload = self._mcp_call(a["token"], "memory_search", {"query": "kiln"})
        self.assertIn("kiln code 17", payload["result"]["content"][0]["text"])

        status, payload, _ = self.client.request(
            "/mcp",
            "POST",
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        self.assertEqual(status, 401)
        self.assertIn("token", payload["error"].lower())

    def test_kill_switch_relocks_and_disables_tokens(self):
        created = self.create_pilot("Casey")
        status, payload, _ = self.client.request(
            "/api/admin/kill", "POST", {"on": True}, self.admin()
        )
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["kill_switch"])

        status, payload, _ = self.client.request("/api/status")
        self.assertFalse(payload["open"])
        self.assertEqual(payload["message"], "Shared Memory is locked. Pilot access is turned off.")

        status, payload, _ = self.client.request(
            "/api/notes", headers={"Authorization": "Bearer " + created["token"]}
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "Shared Memory is locked. Pilot access is turned off.")

        status, payload, _ = self.client.request(
            "/mcp",
            "POST",
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            {"Authorization": "Bearer " + created["token"], "Accept": "application/json"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "Shared Memory is locked. Pilot access is turned off.")

        status, payload, _ = self.client.request(
            "/api/admin/kill", "POST", {"on": False}, self.admin()
        )
        self.assertEqual(status, 200)
        status, payload, _ = self.client.request(
            "/api/status", headers={"Authorization": "Bearer " + created["token"]}
        )
        self.assertTrue(payload["open"])

    def test_empty_note_shows_error(self):
        created = self.create_pilot("Empty")
        status, payload, _ = self.client.request(
            "/api/notes",
            "POST",
            {"text": "   "},
            {"Authorization": "Bearer " + created["token"]},
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "Write a note between 1 and 2000 characters.")

    def test_admin_rejects_bad_token_visibly(self):
        status, payload, _ = self.client.request(
            "/api/admin/state", headers={"X-Admin-Token": "wrong"}
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "The admin token is wrong. Shared Memory admin stays closed.")

    def test_demo_seed_has_no_private_data_and_is_searchable(self):
        created = seed_demo(self.store)
        hits = self.store.search(created["pilot_id"], "honey rye")
        self.assertTrue(hits)
        self.assertIn("honey rye", hits[0]["text"])
        other = self.create_pilot("Other")
        other_hits = self.store.search(other["pilot_id"], "honey rye")
        self.assertEqual(other_hits, [])

    def _mcp(self, token, method, params):
        return self.client.request(
            "/mcp",
            "POST",
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            {
                "Authorization": "Bearer " + token,
                "Accept": "application/json, text/event-stream",
            },
        )

    def _mcp_call(self, token, name, arguments):
        status, payload, _ = self.client.request(
            "/mcp",
            "POST",
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            {
                "Authorization": "Bearer " + token,
                "Accept": "application/json, text/event-stream",
            },
        )
        return status, payload


if __name__ == "__main__":
    unittest.main()
