# Deploy notes (do not deploy from this PR)

Christian approves deploys. This change is not published.

## What a deploy would need

1. **Host the pilot server** on a machine that can run Python 3.12 and keep a SQLite file.
   - Small VPS, Fly.io, Railway, or similar.
   - Bind with `--host 0.0.0.0` behind HTTPS.
2. **Put it on the 1room.dev origin** so the live site CSP (`connect-src 'self'`) can call it.
   - Reverse-proxy `/invite/`, `/room`, `/admin`, `/mcp`, `/oauth/`, `/api/`, `/static/`, and `/.well-known/` to the pilot server.
   - Or serve the whole pilot UI from a subdomain and add that origin to CSP. Same-origin proxy is the smaller change.
3. **Wire the live lock handler** in the 1room.dev source (not in this repo):
   - Keep sending the public to home with "Shared Memory is locked. It is not ready for the public yet."
   - If `/api/status` says the invite cookie is open, allow `#r/memoryroom` to open `/room`.
   - See [overlay.md](overlay.md).
4. **Persistent disk** for `ONEROOM_DATA_DIR`. Losing the disk loses pilot notes.
5. **HTTPS** required for hosted Claude / ChatGPT connectors.

## Environment variables

| Name | Required | Purpose |
|---|---|---|
| `ONEROOM_ADMIN_TOKEN` | yes | Owner admin page and invite create/revoke |
| `ONEROOM_DATA_DIR` | yes in production | SQLite path on persistent disk |
| `ONEROOM_HOST` | no | Default `127.0.0.1`; use `0.0.0.0` behind a proxy |
| `ONEROOM_PORT` | no | Default `8765` |
| `ONEROOM_PILOT_KILL` | no | Set `1` to force the kill switch even if the admin page is unreachable |
| `ONEROOM_ALLOWED_ORIGINS` | no | Extra browser origins allowed to call `/mcp` |

Do not put invite tokens in git, logs, or public pages. The server redacts invite paths in its request log.

## Costs

- Local run: $0
- Small always-on host: typically about $4–$7 per month for a tiny VPS, or a free tier if the host still offers one with a persistent disk
- Domain: already 1room.dev if proxied there
- No paid model is required. The pilot stores notes; it does not call a model.

## Rollback

One switch: admin page **Lock room and disable all invites**, or `python -m memoryroom kill on`, or `ONEROOM_PILOT_KILL=1`.
That re-locks Shared Memory and disables every pilot token.

## Still needed after this PR

- Christian's deploy approval
- The live 1room.dev source (not in this repository) to apply the lock-handler change
- HTTPS hosting and the env vars above
- A real Claude / Cursor / ChatGPT connection check on the hosted URL
