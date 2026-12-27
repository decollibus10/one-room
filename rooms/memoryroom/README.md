# Shared Memory pilot

Invite-only access to OneRoom Shared Memory. The public still sees the room locked.

This repository did not contain the live 1room.dev site source, `locked.js` / `public.js`, or the private Shared Memory tools. This folder is the smallest hosted pilot that can be run locally and later placed behind 1room.dev after Christian approves a deploy.

## What a visitor sees

- Without an invite, Shared Memory stays locked: "Shared Memory is locked. It is not ready for the public yet."
- An invite link opens the room for that one pilot.
- Each pilot's notes are separate. There is no owner memory in this store.
- Failures show a sentence on the page or in the JSON `error` field. Nothing fails silently.

## Run locally

```bash
export ONEROOM_ADMIN_TOKEN='choose-a-long-owner-token'
python -m memoryroom demo
python -m memoryroom serve
```

Then:

1. Open http://127.0.0.1:8765/ — Shared Memory is locked.
2. Open http://127.0.0.1:8765/admin and paste the admin token.
3. Create an invite, or use the demo invite printed by `python -m memoryroom demo`.
4. Open the invite link. Search for `honey rye`.
5. Connect a tool using [CONNECT.md](CONNECT.md).

Demo path: save a note in the room (or with `memory_propose` from one tool), then search for it from a second tool or a new session. The Harbor Bakery notes are fictional sample data.

## Owner commands

```bash
python -m memoryroom invite "Pilot name"
python -m memoryroom list
python -m memoryroom revoke t-xxxxxxxx
python -m memoryroom kill on
python -m memoryroom kill off
python -m unittest tests.test_memoryroom
```

`python -m memoryroom kill on` is the rollback switch. It re-locks the room and disables every pilot token, including MCP.

## Check

`python -m unittest tests.test_memoryroom`
