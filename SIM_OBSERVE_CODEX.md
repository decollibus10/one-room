# Storm observability and load checks | 2026-12-27

**Scope.** A local Python standard-library observer and HTTP test client. The
review found no storm service in this branch. No intake, contractor delivery,
payment, messaging or live app is connected here. The separate simulation's
`results.md` was absent at the last check. Capacity at 100x is unknown.

## Reproduce from the repo root

```powershell
python -B -m unittest discover -s storm_observe -v
python -B -m storm_observe.smoke
```

Python 3.12.10 on Windows. Final test run **14 passed, 0 failed, 0 errors**
in 0.484 s. [Tests](storm_observe/test_observe.py) cover failed probes, log
fallback, redaction, concurrency, input restrictions, nearest ranks, synthetic
IDs, connection errors, partial replies, redirects and exclusive output files.

[Smoke](storm_observe/smoke.py) starts the [sample](storm_observe/sample.py)
on a free loopback port, runs the CLI twice, checks the exit codes and JSON,
stops the sample and compares every status and failure label with its JSONL log.
Both checks passed on port 53477 with three workers. Local artifacts share the
prefix `storm_observe/runs/smoke-016ba5401e` and are ignored by Git.

| Route | Success / failed | Status counts | p50 / p90 / p95 / p99 (ms) | Attempts/s | Exit |
| --- | --- | --- | --- | --- | --- |
| /ok | 24 / 0 | 200 x 24 | 31.938 / 96.142 / 111.770 / 112.869 | 60.730 | 0 |
| /fail | 0 / 3 | 503 x 3, intentional | 32.845 / 58.929 / 58.929 / 58.929 | 30.082 | 1 |

An earlier manual check on port 64172 got 24 successes, then 3 network errors
with unknown status and no matching server records. That check failed. The cause
is unknown. Six subsequent diagnostic requests reached the sample. The client
now includes the OS error number when available. These small runs verify the
measurement path only.

## Use the client in the simulation

Run `python -B -m storm_observe.sample` in one terminal. Copy its printed
`/ok` URL into the command below, replacing the example port. Stop that sample
with Ctrl+C when finished. For another fixture, use its own high loopback port
and route. Confirm it is disposable and has no real delivery or payment hooks.

```powershell
python -B -m storm_observe.load http://127.0.0.1:53477/ok -n 20 -c 4 --timeout 3
```

[Client](storm_observe/load.py) defaults to those counts. It accepts 1-10000
attempts, 1-16 workers and a positive socket timeout up to 30 seconds. Each
worker makes one request at a time with a new connection. Only literal
`http://127.0.0.1:PORT/path` is allowed. Use an explicit port from 1024 to 65535
excluding 8768 and 8792. No DNS hostnames, credentials, query, fragment,
proxies, redirects or retries. The socket timeout applies per blocking operation.

For **synthetic POST** to a future isolated intake fixture, adapt the example
path and fields to its actual contract. The sample itself accepts GET only.
Pipe one JSON object up to 64 KiB. The client replaces `{{i}}` with 1 through
N. Change the prefix between runs or use a constant ID to test duplicates.

```powershell
'{"request_id":"trial-A-{{i}}"}' | python -B -m storm_observe.load http://127.0.0.1:53477/example --post -n 5 -c 2
```

Each run prints JSON and creates a unique file under `storm_observe/runs/`.
Use `--output storm_observe/runs/trial-A.json` to choose a new file in an
existing directory. Exit 0 means all 2xx, 1 means one or more failed attempts,
2 means input or file error. Count each attempt once. A status can be 200
and still fail on a short, timed out or oversized body (1 MiB limit).
Missing status is `unknown`. Throughput includes failures and worker startup.
Nearest-rank percentiles include all attempts through body read or failure.
These are closed-loop measurements. Check persisted record counts separately
to establish that a successful response actually saved one record.

## Instrument a handler

Share one [Observer](storm_observe/__init__.py) per process. Pass existing local
directories and a quick, nonblocking queue depth callback. For example, inside
a handler with a response object that exposes an integer status code,

```python
from storm_observe import Observer

# At process startup
observer = Observer(log_dir / "requests.jsonl", storage_dir, pending.qsize)

# Inside the handler
with observer.request("intake") as event:
    response = handle_intake()
    event.status = response.status_code

# In a local health handler
report = observer.health()
```

Only fixed operation labels (`intake`, `delivery`, `health`, `sample`),
UTC timestamps, numeric metrics, statuses and fixed error codes reach the log.
Other labels become `unknown`. No URLs, payloads, headers or exception messages
are logged. Exceptions propagate to the caller. A failed append emits a
sanitized record to stderr and increments `log_write_failed`.

Health includes process liveness, a temporary write in the chosen directory,
queue depth, current errors, request count and cumulative error counts by
category. Counts reset on restart. A missing or failing queue probe reports
`unknown` and prevents readiness. The queue-less sample deliberately returns
503 on `/health`. Directory writability cannot prove a database commit will
succeed. An external supervisor would need to detect a stopped process.

## Remaining work

Connect the real queue and storage probes when an isolated intake exists.
Define baseline arrival rate and latency/error limits before interpreting
100x. Test concurrent saves, replayed IDs, slow connections, queue growth and
delivery backlog with synthetic fixtures. Review log retention and disk usage
before any sustained run. Nothing here changes the served release.
