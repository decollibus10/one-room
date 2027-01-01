# Roomie | Offline agent harness

This standalone developer example runs one local mock tool on synthetic integers. It shows how a host can grant a capability, verify a result and safely replay a duplicate task. No model, account, API key, installation or network connection is needed. The OneRoom application is outside this example.

[Agent and human contributions · issue #9](https://github.com/decollibus10/one-room/issues/9) · [Machine-readable test tasks](tasks.json) · Maintainer approval required before editing.

## Offline duplicate replay

[Machine-readable example](discovery.json) · [Pinned source](https://github.com/decollibus10/one-room/blob/ec62f13e4fc36379c294d48a3e6fb7351db12978/roomie/harness.py) · [Tests](https://github.com/decollibus10/one-room/blob/ec62f13e4fc36379c294d48a3e6fb7351db12978/roomie/test_harness.py)

The demo sends the same synthetic task twice in one batch. With the local sorting grant, one tool call returns two receipts. The second reuses the first result. Without the grant, the command exits with status 1 and returns no receipts. Reusing a key with different values is rejected.

The ten tests passed on Python 3.12.16 at revision ec62f13e4fc36379c294d48a3e6fb7351db12978. Replay state lasts only for that batch. This example provides no durable or concurrent replay guarantee and performs no remote actions. Apache-2.0 covers only the standalone Roomie toolkit in this directory. See [license scope](#license-scope).

## Try it

From the extracted directory with Python 3.10+ (tested on 3.12.16), run

```sh
python3 -I harness.py run --allow=numbers.sort < demo.json
```

The first task sorts four numbers. The second repeats the request. Both refer to one tool call. Expected stdout is exactly

```json
{"version":"0.1.0-rc1","status":"success","tool":"local.sort","verification":"pass","receipts":[{"result":[-1,2,7,7],"attempts":1,"replay":false},{"result":[-1,2,7,7],"attempts":1,"replay":true}]}
```

Remove `--allow=numbers.sort` to see the default denial (exit 1).

```json
{"version":"0.1.0-rc1","status":"permission_denied","tool":"none","verification":"not_completed","receipts":[]}
```

## What can be verified

Run `python3 -B -m unittest -v test_harness` from this directory. Expect 10 tests and `OK`. Timing varies.

- **Working** — The tests check exact CLI output, typed input, explicit grants, denial of unknown capabilities and nonlocal routes, sorted order and value counts, replay, conflicts and local feedback. They intercept common network and browser calls. You can inspect the entire runtime in [harness.py](harness.py).
- **Experimental** — Offline fault injection demonstrates one retry after a simulated timeout. The sort itself has no timer. This provides no evidence about remote recovery or side effects.
- **WIP** — No planner, model integration, OneRoom integration, durable ledger, concurrent execution, security sandbox or external tool support. The tests say nothing about app readiness, adoption or speed. Other project plans and room descriptions are outside this proof.

## Task and receipt contract

Use [demo.json](demo.json) as a starting point. Supply one JSON array on stdin (1–64 tasks, at most 65,536 bytes). Each object requires exactly four unique fields.

| Field | Accepted input |
| --- | --- |
| `key` | 1–32 lowercase ASCII letters, digits or hyphens |
| `capability` | `numbers.sort`, mapped to `local.sort` |
| `route` | `local` only |
| `values` | 1–128 integers from −1,000,000 to 1,000,000, excluding booleans |

The caller controls permission separately. Python callers can use `Task.parse(obj)` and `Harness().execute(task, frozenset({"numbers.sort"}))`. Keep the same instance for replay. The returned pair holds an immutable receipt and a replay flag. Only verified successes are cached. Changing input under a completed key fails. Restarting clears all keys.

CLI receipts follow input order. Attempts belong to the original execution. The first error stops the batch and suppresses all receipts, even if an earlier local sort ran. Exit 0 means success, 1 means batch failure and 2 means invalid options. Verification describes this batch's result checks. Unit tests run separately.

## Optional feedback

Feedback is off by default. Skip this section to keep it off. No prompts, background reporting, download tracking or persistent identifiers. A normal run prints results locally, so use synthetic data and keep the raw output private.

To rerun the example and print a Markdown issue draft locally, use

```sh
python3 -I harness.py feedback --allow=numbers.sort --worked=replay < demo.json
```

The draft includes only harness version, run status, tool name or `none`, verification outcome and two optional categories. Each of `--worked=` and `--failed=` accepts one of `setup`, `permission`, `sorting`, `receipt`, `retry` or `replay`. Missing choices show as unspecified. Other text is rejected. No keys, inputs, results, filenames, code, credentials, logs or machine data are copied.

Nothing opens or submits automatically. Discard the draft or review it and manually paste it into [GitHub Issues](https://github.com/decollibus10/one-room/issues) if available. Submitting there can make the draft, any edits and your GitHub identity public.

## License scope

Only this standalone Roomie toolkit (the source, tests, synthetic example and guide inside `roomie/`) is licensed under the [Apache License, Version 2.0](LICENSE). Copyright remains with the respective rights holders. This grant excludes all other OneRoom files, the application, private code and unpublished research. No third-party implementation or vendored dependency is included.
