# Storm callback list for contractors

December 27, 2026 · Branch `sim-codex-contractor-1227`

**Local prototype only.** A contractor with an assigned list can work through waiting calls, mark callbacks and keep a complete CSV or printed copy. This branch had no storm service or OneRoom HTTP server to extend. Claude’s surge review identified the risk of mixing a public intake with a private app, unbounded workers, slow full-list reloads and duplicate retries. This independent tool leaves the served app alone. It supports [features 1, 2 and 99](./_shared/FEATURES-100.md) through local SQLite storage, no telemetry and portable export.

## Try the synthetic example

From the worktree root with Python 3.12 and its standard library, run

```powershell
python -B storm-contractor/server.py crew-a --import-jsonl storm-contractor/sample.ndjson
python -B storm-contractor/server.py crew-a
```

Open the printed 127.0.0.1 URL on that computer. The OS picks a free ephemeral port. Use **Waiting** to return to the top or refresh for new calls. Tap the number to open the dialer. **Mark called back** records the first UTC timestamp and returns a confirmation. If the response is lost, check **Called back** before dialing again. Retrying the mark preserves the first timestamp. **CSV · all** downloads both queues. **Print · all** opens a plain full list for the browser's Print command. Ctrl+C stops the viewer.

## Handoff format

Import one UTF-8 JSON object per line. See [sample.ndjson](./storm-contractor/sample.ndjson). Supply all fields below and no extras. Use only records authorized for this contractor. The importer checks the destination identifier but cannot verify consent.

| Field | Expected value |
| --- | --- |
| `contractor_id` | Matches the CLI slug, 1–48 lowercase ASCII letters, digits or hyphens, starting with a letter or digit |
| `id` | Stable opaque request ID, 1–64 ASCII letters, digits, underscores or hyphens. Keep personal details out of IDs |
| `received_at` | UTC to seconds, e.g. `2026-12-28T10:15:00Z` |
| `emergency` | JSON boolean assigned upstream |
| `name` | Nonblank text, up to 100 characters |
| `phone` | Up to 32 characters with digits, spaces, parentheses, periods, hyphens and optional leading plus |
| `location` | Nonblank text, up to 200 characters |
| `service` | Nonblank trade or job type, up to 64 characters |
| `notes` | Up to 500 characters, empty string allowed |

The local file is `storm-contractor/data/calls-<slug>.sqlite3`. Each import is atomic. Identical replays count as already present. A changed record with the same ID, a mismatched contractor or malformed input rejects the batch. Only the local application writes `called_at`. CSV omits the contractor slug, renders emergency as 1 or 0 and adds `called_at` (blank while waiting). It quotes fields and prefixes formula-like values, including leading plus signs, with an apostrophe for spreadsheet use. Import phone numbers as text.

## Implementation

All code lives under [storm-contractor](./storm-contractor/).

- `storage.py` uses SQLite WAL, a 250 ms busy timeout, short updates and an ordered index. The queue shows emergencies first, then oldest received time and ID within each priority. Called entries move to a separate queue and follow waiting entries in exports. A cursor fetches 20 calls plus one lookahead. SQLite query plans showed an index search on the first page and a range search on subsequent pages.
- `views.py` renders escaped HTML with inline mobile and print styles. There are no scripts or external assets. Full exports use a temporary file next to the database, so a preparation failure can return an error before HTTP 200. The transfer includes its length.
- `limits.py` uses a sliding 60-second window per process. Defaults are 60 admitted requests per peer IP and 600 total. Rejections return HTTP 429 with a rounded-up `Retry-After` and a short explanation. Rejected attempts do not extend the window. The lock covers only counters. Forwarding headers are ignored. Local tabs share one IP, so the default client limit normally triggers first.
- `server.py` binds one list per process. GET routes are `/`, `/called`, `/callbacks.csv` and `/print`. POST `/called/<id>` requires a matching browser origin and an empty body. Eight worker slots, a 32-connection listen backlog and five-second socket inactivity timeouts bound local work. Full worker slots and SQLite contention return HTTP 503 with a five-second retry. A disconnected client or full network backlog can still prevent HTTP delivery. Data replies use no-store. Logs omit request paths and personal fields.
- `.gitignore` excludes local data and exports. `test_contractor.py` uses synthetic records, temporary databases and short-lived loopback servers.

## Verification

```powershell
python -B -m unittest discover -s storm-contractor -p 'test_*.py' -v
```

**17 passed, 0 failures, 0 errors, 0 skipped** on each of two consecutive final runs with Python 3.12.10 and SQLite 3.49.1 on Windows. An earlier 17-test run had one cleanup error due to an open database handle. Shutdown now waits for worker threads. The intentional error-response tests produce HTTP 4xx and 5xx log lines.

Coverage includes priority, cursor stability, import rollback and replay, callback confirmation and replay, HTML escaping, full print and CSV output, spreadsheet formula handling, rejected origins, both 429 budgets, expiry, worker saturation, locked storage, export failure and unexpected errors.

The 100-GET test uses four threads, 100 synthetic records, a fixed clock and a 12-request client budget. It saw 12 HTTP 200 and 88 HTTP 429 responses with retry instructions. A separate four-thread loopback probe using the sample plus 98 synthetic rows and a real clock also saw 12 HTTP 200 (8,346-byte bodies) and 88 HTTP 429 (44-byte bodies). These checks measure admission behavior only. No real-phone, outage or production capacity test was run. The separate storm simulation's `results.md` was absent when checked.

## Before real use

- Decide whether the product is a contractor's own missed-call list or assigned homeowner requests. Agree on consent, retention, urgency and the intake adapter before handling real records. No sibling-branch integration was tested.
- The responsive viewer requires a trusted local computer. It has no remote access, login, encryption at rest, cross-crew claiming, automated dispatch, payment or messaging. Local processes can access it. Protect the database, temporary files and downloaded copies. Do not expose this server publicly.
- Remote delivery would need authenticated contractor isolation, HTTPS, shared limits across replicas, operational monitoring and a tested backup path. Reconcile the pending simulation findings and test representative traffic and weak mobile connections before making capacity promises. No production or OneRoom ship gate was run.
