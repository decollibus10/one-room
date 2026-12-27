"""stdio MCP transport for local Claude and Cursor sessions."""

from __future__ import annotations

import json
import os
import sys

from . import errors
from .mcp import handle_rpc
from .store import Store


def run_stdio(data_path: str):
    token = os.environ.get("ONEROOM_PILOT_TOKEN", "").strip()
    store = Store(data_path)
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": errors.MCP_PARSE}}) + "\n")
                sys.stdout.flush()
                continue
            try:
                pilot = store.lookup_invite(token)
            except errors.PilotError as exc:
                reply = {
                    "jsonrpc": "2.0",
                    "id": message.get("id"),
                    "error": {"code": -32001, "message": exc.message},
                }
                sys.stdout.write(json.dumps(reply) + "\n")
                sys.stdout.flush()
                continue
            reply, notification = handle_rpc(store, pilot, message)
            if notification or reply is None:
                continue
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
    finally:
        store.close()
