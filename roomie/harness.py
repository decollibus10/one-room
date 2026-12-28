# SPDX-License-Identifier: Apache-2.0
"""Offline, single-batch harness for synthetic tasks. Python 3.10+."""
from collections import Counter
from dataclasses import dataclass
import json
import re
import sys

VERSION = "0.1.0-rc1"
CAP = "numbers.sort"
TOOLS = {CAP: "local.sort"}
TOPICS = {"setup", "permission", "sorting", "receipt", "retry", "replay"}


class Rejected(Exception):
    """Only constant reason codes may be passed here."""


@dataclass(frozen=True)
class Task:
    key: str
    capability: str
    route: str
    values: tuple[int, ...]

    def __post_init__(self):
        if (type(self.key) is not str or not re.fullmatch("[a-z0-9-]{1,32}", self.key)
                or type(self.capability) is not str or type(self.route) is not str
                or type(self.values) is not tuple or not 1 <= len(self.values) <= 128
                or any(type(x) is not int or abs(x) > 1000000 for x in self.values)):
            raise Rejected("invalid_task")

    @classmethod
    def parse(cls, obj):
        if (type(obj) is not dict or set(obj) != {"key", "capability", "route", "values"}
                or type(obj["values"]) is not list):
            raise Rejected("invalid_task")
        return cls(obj["key"], obj["capability"], obj["route"], tuple(obj["values"]))


def local_sort(values):
    return tuple(sorted(values))


def valid(values, result):
    return (type(result) is tuple and all(type(x) is int for x in result)
            and Counter(values) == Counter(result)
            and all(a <= b for a, b in zip(result, result[1:])))


@dataclass(frozen=True)
class Receipt:
    tool: str
    result: tuple[int, ...]
    attempts: int


class Harness:
    def __init__(self):
        self.completed: dict[str, tuple[Task, Receipt]] = {}

    def execute(self, task: Task, grants: frozenset[str]) -> tuple[Receipt, bool]:
        if task.route != "local":
            raise Rejected("route_denied")
        if task.capability not in TOOLS:
            raise Rejected("unknown_capability")
        if type(grants) is not frozenset or task.capability not in grants:
            raise Rejected("permission_denied")
        if task.key in self.completed:
            previous, receipt = self.completed[task.key]
            if previous != task:
                raise Rejected("key_conflict")
            return receipt, True
        for attempt in (1, 2):
            try:
                result = local_sort(task.values)
                break
            except TimeoutError:
                if attempt == 2:
                    raise Rejected("timeout") from None
            except Exception:
                raise Rejected("tool_failed") from None
        if not valid(task.values, result):
            raise Rejected("verification_failed")
        receipt = Receipt(TOOLS[task.capability], result, attempt)
        self.completed[task.key] = (task, receipt)
        return receipt, False


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def options(args):
    if not args or args[0] not in ("run", "feedback"):
        raise Rejected("invalid_options")
    allowed = {"--allow": {CAP}}
    if args[0] == "feedback":
        allowed.update({"--worked": TOPICS, "--failed": TOPICS})
    opts = {}
    for arg in args[1:]:
        name, _, value = arg.partition("=")
        if name in opts or value not in allowed.get(name, ()):
            raise Rejected("invalid_options")
        opts[name] = value
    return opts


def main(args, source):
    output = []
    try:
        opts = options(args)
        rows = json.loads(read_batch(source),
                          object_pairs_hook=unique)
        if type(rows) is not list or not 1 <= len(rows) <= 64:
            raise Rejected("invalid_batch")
        tasks = [Task.parse(row) for row in rows]
        grants = frozenset([CAP]) if "--allow" in opts else frozenset()
        engine = Harness()
        for task in tasks:
            receipt, replay = engine.execute(task, grants)
            output.append(dict(result=receipt.result, attempts=receipt.attempts,
                               replay=replay))
        status, check = "success", "pass"
    except (ValueError, RecursionError, OSError):
        status, check = "invalid_batch", "not_run"
    except Rejected as exc:
        status = str(exc)
        check = "fail" if status == "verification_failed" else "not_completed"

    if status == "invalid_options":
        print("invalid_options", file=sys.stderr)
        return 2
    ok = status == "success"
    tool = TOOLS[CAP] if ok or output or status in ("timeout", "tool_failed", "verification_failed") else "none"
    preview = dict(version=VERSION, status=status, tool=tool, verification=check)
    if args[0] == "feedback":
        print("## Offline harness feedback")
        for label, value in preview.items():
            print(f"- {label}: {value}")
        print("- What worked:", opts.get("--worked", "unspecified"))
        print("- What didn't:", opts.get("--failed", "unspecified"))
    else:
        print(json.dumps(dict(**preview, receipts=output if ok else []),
                         separators=(",", ":")))
    return 0 if ok else 1


def read_batch(source):
    data = source.read(65537)
    if len(data) > 65536:
        raise ValueError
    return data


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer))
