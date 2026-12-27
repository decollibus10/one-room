"""Command line for the Shared Memory pilot."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .demo import seed_demo
from .server import serve
from .stdio import run_stdio
from .store import Store


def data_path(args) -> str:
    return args.data or os.environ.get("ONEROOM_DATA_DIR") or str(Path("data") / "memoryroom.sqlite")


def main(argv=None):
    parser = argparse.ArgumentParser(description="OneRoom Shared Memory pilot")
    parser.add_argument("--data", help="SQLite path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    serve_p = sub.add_parser("serve", help="Run the room UI and MCP server")
    serve_p.add_argument("--host", default=os.environ.get("ONEROOM_HOST", "127.0.0.1"))
    serve_p.add_argument("--port", type=int, default=int(os.environ.get("ONEROOM_PORT", "8765")))

    sub.add_parser("mcp-stdio", help="Run a local stdio MCP server for one pilot token")

    invite = sub.add_parser("invite", help="Create a pilot invite")
    invite.add_argument("name")

    revoke = sub.add_parser("revoke", help="Revoke an invite by token id")
    revoke.add_argument("token_id")

    sub.add_parser("list", help="List invites")

    kill = sub.add_parser("kill", help="Turn the kill switch on or off")
    kill.add_argument("state", choices=["on", "off"])

    sub.add_parser("demo", help="Seed the fictional Harbor Bakery sample project")

    args = parser.parse_args(argv)
    path = data_path(args)

    if args.cmd == "serve":
        if not os.environ.get("ONEROOM_ADMIN_TOKEN"):
            print("Set ONEROOM_ADMIN_TOKEN before serving. Admin stays closed without it.", file=sys.stderr)
            return 2
        serve(args.host, args.port, path)
        return 0

    store = Store(path)
    try:
        if args.cmd == "mcp-stdio":
            store.close()
            run_stdio(path)
            return 0
        if args.cmd == "invite":
            created = store.create_pilot(args.name)
            print(json.dumps(created, indent=2))
            print("Invite link: /invite/" + created["token"])
            return 0
        if args.cmd == "revoke":
            store.revoke_token(args.token_id)
            print("Invite revoked. That token no longer opens Shared Memory.")
            return 0
        if args.cmd == "list":
            print(json.dumps(store.list_invites(), indent=2))
            return 0
        if args.cmd == "kill":
            store.set_kill_switch(args.state == "on")
            print("Kill switch is " + args.state + ".")
            return 0
        if args.cmd == "demo":
            created = seed_demo(store)
            print(json.dumps({k: created[k] for k in created if k != "token"}, indent=2))
            print("Demo invite token:", created["token"])
            print("Demo invite link: /invite/" + created["token"])
            return 0
    finally:
        if args.cmd != "mcp-stdio":
            store.close()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
