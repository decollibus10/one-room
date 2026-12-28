# OneRoom

This repository documents the OneRoom project and includes [Roomie](roomie/README.md), a standalone offline agent harness. The runnable example uses synthetic data. It does not launch or connect to the OneRoom app.

## Try Roomie

From the repository root with Python 3.10+ run

```sh
python3 -I roomie/harness.py run --allow=numbers.sort < roomie/demo.json
```

Look for `"verification":"pass"` and two results of `[-1,2,7,7]`. The second task reuses the first receipt. No installation, keys or network needed.

## What works here

| Status | Evidence and boundaries |
| --- | --- |
| **Working** | The local mock sorts integers. Tests check grants, denials, verification, duplicate keys, replay and opt-in feedback drafts. |
| **Experimental** | An injected timeout exercises one retry offline. No real service was tested. |
| **WIP** | App and model integration, persistent receipts and external actions are absent from this harness. OneRoom features described elsewhere are outside its verification scope. |

Run `(cd roomie && python3 -B -m unittest -v test_harness)` to reproduce the 10 tests. See the [toolkit guide](roomie/README.md) for exact output and the task contract. Feedback is off by default. The optional command prints a local draft for manual review and never posts.

## Project materials

The [project overview](CONTEXT.md) and [repository map](AGENTS.md) describe the wider project. Planning documents and historical milestones do not establish what a fresh checkout can run.

## License scope

Only the standalone toolkit under [roomie/](roomie/) is licensed under [Apache License 2.0](roomie/LICENSE). No license is granted here for the existing OneRoom documentation or other repository files, private code or unpublished research.
