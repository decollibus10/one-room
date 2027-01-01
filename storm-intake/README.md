# Storm call-back intake

A small web form where a homeowner asks for a call back after storm damage. Requests go into one SQLite file, with danger to people at the top.

It runs on this PC only. It is not connected to OneRoom, its login, or any public site. It sends no email or text and takes no payment.

## Run it

Needs Python 3.12. Nothing to install.

```
cd storm-intake
python intake.py serve
```

Open http://127.0.0.1:48127/. Press Ctrl+C to stop. Requests are saved in `storm-intake/data/intake.db`, which git ignores.

| Option | Default | Meaning |
|---|---|---|
| `--port` | 48127 | `0` picks a free port. 8768 and 8792 are refused because other services use them |
| `--db` | `data/intake.db` | Where requests are saved |
| `--max-connections` | 1000 | Past this, people get a "too many people" page |
| `--max-waiting` | 2000 | Requests waiting for the disk. Past this, people get their answers back and a time to retry |

## See the call list

This prints names, phone numbers and addresses.

```
python intake.py list
python intake.py list --json
```

`--json` prints one object per line, in calling order. This is the hand-off format for the contractor side:

| Field | Meaning |
|---|---|
| `request_id` + `phone` | Together, the unique key. If you copy rows elsewhere, update on this key |
| `seq` | Arrival order. An edit does not change it |
| `ref` | The code the homeowner sees, like `DCT2-5P4R` |
| `urgency` | 1 danger to people, 2 urgent damage, 3 safe for now |
| `service` | `tree`, `roof`, `plumbing`, `hvac` or `other` |
| `phone` | Ten digits |
| `name`, `address`, `zip`, `details` | As typed. `zip` and `details` can be empty |
| `consent_version` | Which consent wording they agreed to |
| `received_at_ms`, `updated_at_ms` | UTC time in milliseconds |
| `other_requests_same_phone` | More than 0 means a possible repeat. Check before calling twice |

There is no "called back" mark here. That belongs to the contractor side.

## Status check

`/healthz` returns JSON: whether the last save worked, how many requests are waiting, and counts of every kind of failure. It answers 503 after a failed save. It has no homeowner details, but it should not be public.

## Tests

```
python -m unittest discover -s tests
python tests/load_check.py
node tests/browser_check.mjs <path to Chrome>
```

Each one uses made-up people, a temporary database and a free port, and stops only what it started. The browser check needs Node 22 or newer.
