"""Minimal MCP JSON-RPC handler for memory_search and memory_propose."""

from __future__ import annotations

from . import errors

PROTOCOL = "2025-03-26"
SERVER_INFO = {"name": "oneroom-shared-memory", "version": "0.1.0"}

TOOLS = [
    {
        "name": "memory_search",
        "description": "Search notes saved in this pilot's Shared Memory. Results never include another pilot's notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "A question or a few words. Best matches come first. Leave empty to list recent notes.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum notes to return, from 1 to 50.",
                },
            },
        },
    },
    {
        "name": "memory_propose",
        "description": "Save a note to this pilot's Shared Memory so a later tool or session can find it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The note to save."},
                "source": {
                    "type": "string",
                    "description": "Where this note came from, such as the tool name.",
                },
            },
            "required": ["text"],
        },
    },
]


def rpc_error(id_, code, message):
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def rpc_result(id_, result):
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def tool_text(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def handle_rpc(store, pilot, message):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return rpc_error(None, -32600, errors.MCP_PARSE), False
    method = message.get("method")
    id_ = message.get("id")
    params = message.get("params") or {}
    is_notification = "id" not in message

    if method == "notifications/initialized" or (
        isinstance(method, str) and method.startswith("notifications/")
    ):
        return None, True

    if is_notification:
        return None, True

    if method == "initialize":
        return (
            rpc_result(
                id_,
                {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER_INFO,
                    "instructions": (
                        "Use memory_search to find notes and memory_propose to save a note. "
                        "This connection only sees the invited pilot's notes."
                    ),
                },
            ),
            False,
        )

    if method == "ping":
        return rpc_result(id_, {}), False

    if method == "tools/list":
        return rpc_result(id_, {"tools": TOOLS}), False

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "memory_search":
                hits = store.search(
                    pilot["pilot_id"], args.get("query") or "", args.get("limit") or 20
                )
                if not hits:
                    text = "No notes matched in this pilot's Shared Memory."
                else:
                    lines = [
                        f"{hit['id']}: {hit['text']} (source: {hit['source']})"
                        for hit in hits
                    ]
                    text = "\n".join(lines)
                return rpc_result(id_, tool_text(text)), False
            if name == "memory_propose":
                note = store.add_memory(
                    pilot["pilot_id"],
                    args.get("text") or "",
                    args.get("source") or "mcp",
                )
                return (
                    rpc_result(
                        id_,
                        tool_text(
                            f"Saved {note['id']} to this pilot's Shared Memory."
                        ),
                    ),
                    False,
                )
            return rpc_result(id_, tool_text(errors.UNKNOWN_TOOL, True)), False
        except errors.PilotError as exc:
            return rpc_result(id_, tool_text(exc.message, True)), False

    return rpc_error(id_, -32601, f"Unknown method {method}."), False
