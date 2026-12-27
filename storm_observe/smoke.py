"""Run the real CLI against a temporary sample and verify client and server agree."""

import json
import subprocess
import sys
from collections import Counter
from uuid import uuid4

from . import RUNS
from .sample import running


def main():
    RUNS.mkdir(exist_ok=True)
    prefix = f"smoke-{uuid4().hex[:10]}"
    log = RUNS / f"{prefix}.jsonl"
    expected = Counter()
    print(f"Artifacts under storm_observe/runs/{prefix}*", flush=True)
    with running(log) as base:
        for route, n, status, exit_code in (("ok", 24, 200, 0), ("fail", 3, 503, 1)):
            output = RUNS / f"{prefix}-{route}.json"
            command = [sys.executable, "-B", "-m", "storm_observe.load",
                       f"{base}/{route}", "-n", str(n), "-c", "3", "--output", str(output)]
            process = subprocess.run(command)
            if process.returncode != exit_code:
                raise SystemExit(f"{route} returned unexpected exit {process.returncode}")
            result = json.loads(output.read_text(encoding="utf-8"))
            errors = {} if status == 200 else {"http_503": n}
            if result["status_counts"] != {str(status): n} or result["errors"] != errors:
                raise SystemExit(f"{route} did not return the expected HTTP results")
            expected[status] += n

    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    if Counter(event["status"] for event in events) != expected:
        raise SystemExit("Server log disagrees with client results")
    if any(e["errors"] != ([] if e["status"] == 200 else ["http_503"]) for e in events):
        raise SystemExit("Server log disagrees with expected errors")
    print("Verified 24 OK and 3 intentional failures. Sample stopped.")


if __name__ == "__main__":
    main()
