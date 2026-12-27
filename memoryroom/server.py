"""HTTP server: invite links, room UI, admin kill switch, and hosted MCP."""

from __future__ import annotations

import json
import os
import secrets
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import errors
from .mcp import handle_rpc
from .store import Store

STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "or_pilot"
SESSION_MAX_AGE = 60 * 60 * 24 * 14


def admin_token() -> str:
    return os.environ.get("ONEROOM_ADMIN_TOKEN", "").strip()


def allowed_origins(handler) -> set[str]:
    host = handler.headers.get("Host", "")
    origins = {f"http://{host}", f"https://{host}"}
    extra = os.environ.get("ONEROOM_ALLOWED_ORIGINS", "")
    for item in extra.split(","):
        item = item.strip()
        if item:
            origins.add(item.rstrip("/"))
    return origins


class PilotServer(ThreadingHTTPServer):
    def __init__(self, addr, store: Store):
        super().__init__(addr, PilotHandler)
        self.store = store


class PilotHandler(BaseHTTPRequestHandler):
    server: PilotServer

    def log_message(self, fmt, *args):
        # Keep invite tokens out of logs.
        path = urlparse(self.path).path
        safe = path
        if path.startswith("/invite/"):
            safe = "/invite/[redacted]"
        print(f"{self.address_string()} {self.command} {safe}")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        self._dispatch()

    def do_POST(self):
        self._dispatch()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path == "/mcp":
            self._json(200, {"ok": True})
            return
        self._fail(errors.PilotError("That address is not available.", 404))

    def _dispatch(self):
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/mcp":
                return self._mcp()
            if path.startswith("/invite/"):
                return self._invite(path.split("/", 2)[-1])
            if path in {"/", "/index.html"}:
                return self._file("index.html", "text/html; charset=utf-8")
            if path in {"/room", "/room.html"}:
                return self._file("room.html", "text/html; charset=utf-8")
            if path in {"/admin", "/admin.html"}:
                return self._file("admin.html", "text/html; charset=utf-8")
            if path in {"/oauth/authorize"}:
                return self._oauth_authorize(parsed)
            if path == "/oauth/token" and self.command == "POST":
                return self._oauth_token()
            if path == "/.well-known/oauth-authorization-server":
                return self._oauth_meta()
            if path == "/.well-known/oauth-protected-resource":
                return self._resource_meta()
            if path.startswith("/static/"):
                return self._static(path[len("/static/") :])
            if path.startswith("/api/"):
                return self._api(path, parsed)
            self._fail(errors.PilotError("That page is not available.", 404))
        except errors.PilotError as exc:
            self._fail(exc)
        except Exception:
            traceback.print_exc()
            self._fail(errors.PilotError(errors.GENERIC, 500))

    def _api(self, path, parsed):
        if path == "/api/health":
            killed = self.server.store.kill_switch_on()
            return self._json(
                200,
                {
                    "ok": True,
                    "room": "Shared Memory",
                    "locked_for_public": True,
                    "pilot_access": not killed,
                    "kill_switch": killed,
                },
            )
        if path == "/api/status":
            return self._status()
        if path == "/api/notes" and self.command == "GET":
            pilot = self._require_pilot()
            query = parse_qs(parsed.query).get("q", [""])[0]
            notes = self.server.store.search(pilot["pilot_id"], query, 50)
            return self._json(200, {"notes": notes, "pilot": pilot["name"]})
        if path == "/api/notes" and self.command == "POST":
            pilot = self._require_pilot()
            body = self._read_json()
            note = self.server.store.add_memory(
                pilot["pilot_id"], body.get("text") or "", body.get("source") or "room"
            )
            return self._json(200, {"note": note, "message": f"Saved {note['id']}."})
        if path == "/api/admin/invites" and self.command == "GET":
            self._require_admin()
            return self._json(200, {"invites": self.server.store.list_invites()})
        if path == "/api/admin/invites" and self.command == "POST":
            self._require_admin()
            body = self._read_json()
            created = self.server.store.create_pilot(
                body.get("name") or "", body.get("label") or "invite"
            )
            host = self.headers.get("Host", "127.0.0.1")
            scheme = "https" if self.headers.get("X-Forwarded-Proto") == "https" else "http"
            created["invite_url"] = f"{scheme}://{host}/invite/{created['token']}"
            created["mcp_url"] = f"{scheme}://{host}/mcp"
            return self._json(200, created)
        if path == "/api/admin/revoke" and self.command == "POST":
            self._require_admin()
            body = self._read_json()
            self.server.store.revoke_token(body.get("token_id") or "")
            return self._json(200, {"ok": True, "message": "Invite revoked. That token no longer opens Shared Memory."})
        if path == "/api/admin/kill" and self.command == "POST":
            self._require_admin()
            body = self._read_json()
            on = bool(body.get("on"))
            self.server.store.set_kill_switch(on)
            message = (
                errors.KILL
                if on
                else "Pilot access is on. Valid invite links can open Shared Memory again."
            )
            return self._json(200, {"ok": True, "kill_switch": on, "message": message})
        if path == "/api/admin/state" and self.command == "GET":
            self._require_admin()
            return self._json(
                200,
                {
                    "kill_switch": self.server.store.kill_switch_on(),
                    "invites": self.server.store.list_invites(),
                },
            )
        raise errors.PilotError("That address is not available.", 404)

    def _status(self):
        killed = self.server.store.kill_switch_on()
        if killed:
            return self._json(
                200,
                {
                    "open": False,
                    "locked": True,
                    "message": errors.KILL,
                    "kill_switch": True,
                },
            )
        try:
            pilot = self._pilot_from_request(required=False)
        except errors.PilotError as exc:
            return self._json(
                200,
                {
                    "open": False,
                    "locked": True,
                    "message": exc.message,
                    "kill_switch": False,
                },
            )
        if not pilot:
            return self._json(
                200,
                {
                    "open": False,
                    "locked": True,
                    "message": errors.LOCKED,
                    "kill_switch": False,
                },
            )
        return self._json(
            200,
            {
                "open": True,
                "locked": False,
                "pilot": pilot["name"],
                "message": f"Shared Memory is open for {pilot['name']}.",
                "kill_switch": False,
            },
        )

    def _invite(self, raw):
        if self.command != "GET":
            raise errors.PilotError("Open the invite link in the browser.", 405)
        try:
            self.server.store.lookup_invite(raw)
        except errors.PilotError as exc:
            self._html_error(exc)
            return
        self.send_response(302)
        self.send_header("Location", "/room")
        self.send_header(
            "Set-Cookie",
            f"{COOKIE}={raw}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_MAX_AGE}",
        )
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _mcp(self):
        origin = self.headers.get("Origin")
        if origin and origin.rstrip("/") not in allowed_origins(self):
            raise errors.PilotError(errors.MCP_ORIGIN, 403)
        if self.command == "GET":
            raise errors.PilotError(errors.MCP_GET, 405)
        if self.command != "POST":
            raise errors.PilotError("Send MCP requests with POST.", 405)
        try:
            pilot = self._pilot_from_request(required=True, mcp=True)
        except errors.PilotError as exc:
            self.send_response(401 if exc.status == 401 else exc.status)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("WWW-Authenticate", 'Bearer realm="Shared Memory"')
            self.end_headers()
            self.wfile.write(
                json.dumps({"error": exc.message, "jsonrpc": "2.0", "id": None}).encode()
            )
            return
        payload = self._read_json(allow_empty=False)
        messages = payload if isinstance(payload, list) else [payload]
        replies = []
        notifications_only = True
        session = self.headers.get("Mcp-Session-Id") or secrets.token_urlsafe(16)
        for message in messages:
            reply, notification = handle_rpc(self.server.store, pilot, message)
            if not notification:
                notifications_only = False
            if reply is not None:
                replies.append(reply)
        if notifications_only and not replies:
            self.send_response(202)
            self._cors()
            self.send_header("Mcp-Session-Id", session)
            self.end_headers()
            return
        body = replies[0] if len(replies) == 1 and not isinstance(payload, list) else replies
        raw = json.dumps(body).encode()
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Mcp-Session-Id", session)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _oauth_meta(self):
        base = self._base()
        return self._json(
            200,
            {
                "issuer": base,
                "authorization_endpoint": f"{base}/oauth/authorize",
                "token_endpoint": f"{base}/oauth/token",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code"],
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"],
            },
        )

    def _resource_meta(self):
        base = self._base()
        return self._json(
            200,
            {
                "resource": f"{base}/mcp",
                "authorization_servers": [base],
                "bearer_methods_supported": ["header"],
            },
        )

    def _oauth_authorize(self, parsed):
        query = parse_qs(parsed.query)
        if self.command == "GET":
            return self._file("authorize.html", "text/html; charset=utf-8")
        body = self._read_form()
        token = (body.get("token") or [""])[0]
        redirect_uri = (body.get("redirect_uri") or query.get("redirect_uri") or [""])[0]
        state = (body.get("state") or query.get("state") or [""])[0]
        challenge = (body.get("code_challenge") or query.get("code_challenge") or [""])[0]
        method = (body.get("code_challenge_method") or query.get("code_challenge_method") or ["S256"])[0]
        if not redirect_uri or not challenge or method != "S256":
            raise errors.PilotError(
                "This connection request is missing required OAuth fields. Start the connector again.",
                400,
            )
        try:
            pilot = self.server.store.lookup_invite(token)
        except errors.PilotError as exc:
            raise errors.PilotError(exc.message, exc.status) from exc
        code = self.server.store.save_oauth_code(pilot["token_id"], redirect_uri, challenge)
        location = redirect_uri + ("&" if "?" in redirect_uri else "?") + f"code={code}"
        if state:
            location += f"&state={state}"
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()

    def _oauth_token(self):
        body = self._read_form()
        grant = (body.get("grant_type") or [""])[0]
        if grant != "authorization_code":
            raise errors.PilotError("This token request is not supported.", 400)
        if self.server.store.kill_switch_on():
            raise errors.PilotError(errors.KILL, 403)
        access = self.server.store.redeem_oauth_code(
            (body.get("code") or [""])[0],
            (body.get("redirect_uri") or [""])[0],
            (body.get("code_verifier") or [""])[0],
        )
        return self._json(
            200,
            {"access_token": access, "token_type": "Bearer", "expires_in": 1209600},
        )

    def _require_admin(self):
        expected = admin_token()
        if not expected:
            raise errors.PilotError(errors.ADMIN_MISSING, 503)
        got = self.headers.get("X-Admin-Token") or ""
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            got = got or auth[7:].strip()
        if (
            not got
            or len(got) != len(expected)
            or not secrets.compare_digest(got, expected)
        ):
            raise errors.PilotError(errors.ADMIN_BAD, 401)

    def _require_pilot(self):
        return self._pilot_from_request(required=True)

    def _pilot_from_request(self, required=False, mcp=False):
        if self.server.store.kill_switch_on():
            raise errors.PilotError(errors.KILL, 403)
        raw = self._bearer() or self._cookie_token()
        if not raw:
            if required:
                raise errors.PilotError(errors.MCP_AUTH if mcp else errors.NEED_INVITE, 401)
            return None
        return self.server.store.lookup_invite(raw)

    def _bearer(self):
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        header = self.headers.get("X-Pilot-Token")
        return header.strip() if header else ""

    def _cookie_token(self):
        raw = self.headers.get("Cookie")
        if not raw:
            return ""
        cookie = SimpleCookie()
        cookie.load(raw)
        morsel = cookie.get(COOKIE)
        return morsel.value if morsel else ""

    def _read_json(self, allow_empty=False):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            if allow_empty:
                return {}
            raise errors.PilotError("The request body was empty.", 400)
        if length > 100_000:
            raise errors.PilotError("That request is too large.", 413)
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise errors.PilotError("The request body was not valid JSON.", 400) from exc

    def _read_form(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        ctype = self.headers.get("Content-Type", "")
        if "application/json" in ctype:
            data = json.loads(raw.decode("utf-8") or "{}")
            return {k: [str(v)] for k, v in data.items()}
        return parse_qs(raw.decode("utf-8"))

    def _static(self, name):
        if "/" in name or name.startswith(".") or not name:
            raise errors.PilotError("That file is not available.", 404)
        path = STATIC / name
        if not path.is_file():
            raise errors.PilotError("That file is not available.", 404)
        types = {
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".svg": "image/svg+xml",
        }
        self._file(name, types.get(path.suffix, "application/octet-stream"))

    def _file(self, name, content_type):
        path = STATIC / name
        if not path.is_file():
            raise errors.PilotError("That page is not available.", 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _fail(self, exc: errors.PilotError):
        accept = self.headers.get("Accept", "")
        if "text/html" in accept and "application/json" not in accept:
            self._html_error(exc)
            return
        self._json(exc.status, {"error": exc.message})

    def _html_error(self, exc: errors.PilotError):
        html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Shared Memory</title>
<link rel="stylesheet" href="/static/app.css"></head>
<body><main class="card"><p class="banner error" role="alert">{_escape(exc.message)}</p>
<p><a href="/">Back to OneRoom</a></p></main></body></html>"""
        data = html.encode()
        self.send_response(exc.status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _cors(self):
        origin = self.headers.get("Origin")
        if origin and origin.rstrip("/") in allowed_origins(self):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version, X-Pilot-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Vary", "Origin")

    def _base(self):
        host = self.headers.get("Host", "127.0.0.1")
        scheme = "https" if self.headers.get("X-Forwarded-Proto") == "https" else "http"
        return f"{scheme}://{host}"


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def serve(host: str, port: int, data_path: str):
    store = Store(data_path)
    httpd = PilotServer((host, port), store)
    print(f"Shared Memory pilot listening on http://{host}:{port}")
    print("Public visitors still see the room locked. Open /admin with the admin token.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        store.close()
        httpd.server_close()
