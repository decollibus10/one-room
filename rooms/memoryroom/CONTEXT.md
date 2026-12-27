# rooms/memoryroom/CONTEXT.md — Shared Memory pilot contract

## Job
Let a few invited pilot users open Shared Memory and connect AI tools, while the room stays locked for the public.

## Inputs
- Working: `memoryroom/` (server, store, MCP, UI), `tests/test_memoryroom.py`
- Reference: `_shared/rules.md`. This pilot is an explicit exception to "no OneRoom server holds user data": invited pilots need a hosted store so outside tools can read notes. Owner data is never loaded. Public visitors still keep tracker data in the browser only.

## Process
1. Run `python -m memoryroom serve` with `ONEROOM_ADMIN_TOKEN` set.
2. Create an invite per pilot. Send that invite link only to that person.
3. The pilot opens the room and connects Claude, Cursor, or ChatGPT with the same token.
4. To stop the pilot, turn the kill switch on. That re-locks the room and disables every pilot token.

## Outputs
- Per-pilot notes in the SQLite file named by `ONEROOM_DATA_DIR`
- Invite links, MCP URL `/mcp`, admin page `/admin`

## Check
`python -m unittest tests.test_memoryroom` passes: public stays locked, a bad or revoked token is refused with a visible error, pilot A cannot read pilot B, and the kill switch disables every token.
