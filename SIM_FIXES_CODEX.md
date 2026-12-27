# Storm call-back surge review · December 27, 2026

## What is available

Open [the intake form](rooms/storm/index.html) from disk in a dedicated browser profile
on a trusted device. An operator can save a caller's trade, US phone and ZIP with
permission, review the oldest pending request and remove it after handling the call.
It works without a network once the file is on the device. **No contractor is notified.**

## Findings

The requested storm simulation results file was absent at the last pre-commit check.
There is no measured 100× capacity result here.

Neither the starting tree nor the reviewed PR base (`9ca563a`) contains a storm list,
contractor signup, homeowner intake endpoint, contractor delivery worker or storm tests.
The running release was outside scope. Its implementation and capacity remain unknown.

| Area | Evidence and decision |
|---|---|
| Database and locking | No storm database to tune. The separate invite-only memory pilot on the PR base serializes SQLite access with a lock. Its storage exception does not cover call-back records. |
| Sessions and rate limits | No storm session or HTTP handler to throttle. The form runs from disk only. There is no place here to return 429 or Retry-After. |
| Email, payment and queues | No storm sender, checkout or shared queue found. No external calls added. |
| Assets and caching | No storm assets or cache policy found. The new page is under 8 KiB with inline styles and script, no third-party runtime and no server dependency. |
| Failure points | Loss of connectivity no longer prevents manual intake with the file available. The device and browser profile remain single points of failure. |

## Changes

- [rooms/storm/index.html](rooms/storm/index.html) queues one IndexedDB record per
  save. A unique key on normalized phone, ZIP and trade prevents repeated taps or
  concurrent retries from adding duplicates while a request is pending. Separate
  services remain distinct. The page acknowledges only completed transactions,
  preserves edits made during a save and reports storage failures in plain language.
  Review reads one record at a time.
- [rooms/storm/CONTEXT.md](rooms/storm/CONTEXT.md) documents usage and privacy.
  [rooms/CONTEXT.md](rooms/CONTEXT.md) links the room.
- [rooms/storm/test.cjs](rooms/storm/test.cjs) exercises the embedded script and page budget.
- This report records scope and verification.

## Verification

Ran against the proposed tree in an isolated Git directory under this worktree.
The original linked index refused writes. The PR base excludes unrelated local history.

| Command | Passed | Failed | Skipped |
|---|---:|---:|---:|
| `node --test rooms/storm/test.cjs` | 6 | 0 | 0 |
| `python -B -m unittest tests.test_memoryroom` | 9 | 0 | 0 |

The Node run used `NODE_OPTIONS="--preserve-symlinks --preserve-symlinks-main"` for
the Windows workspace junction and the [test-only dependency](rooms/storm/CONTEXT.md#check).
It uses a minimal DOM and fake-indexeddb. It covers concurrent duplicate saves, FIFO
reopen, edits in flight, invalid input, storage failure, hosted-page refusal and page size.
The Python tests use a temporary database and ephemeral loopback port.

An earlier headless Edge attempt had one static check pass and one browser startup
error. Retries did not complete. Real browser storage and UI behavior remain unverified.

## Remaining work

Browser data can be cleared or evicted. The queue has no backup, profile isolation
within a browser profile, automatic handoff or cross-device synchronization. Use a
dedicated profile and remove handled entries. Confirm storage and reopening with
synthetic data on the target device before using the form. Obtain the actual service
source and simulation results before changing hosted intake, caching, rate limits
or delivery. No release, deployment or real customer traffic was used.
