"""Local, process-scoped diagnostics for Python request handlers."""

import json
import sys
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import perf_counter


UNKNOWN = "unknown"
RUNS = Path(__file__).resolve().parent / "runs"


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass
class Request:
    status: int | None = None


class Observer:
    """Share one instance per process. Only fixed labels reach the JSONL sink."""

    def __init__(self, log_path, storage_dir, queue_depth=None):
        self.log_path = Path(log_path)
        self.storage_dir = Path(storage_dir)
        self.queue_depth = queue_depth
        self._lock = Lock()
        self._errors = Counter()
        self._requests = 0

    def _emit(self, event, errors, **fields):
        # Serialize only the append and counters, never the handler or probes.
        with self._lock:
            if event == "request":
                self._requests += 1
            self._errors.update(errors)
            record = dict(time=utc_now(), event=event, errors=errors, **fields)
            try:
                with self.log_path.open("a", encoding="utf-8") as output:
                    output.write(json.dumps(record) + "\n")
            except (OSError, ValueError):
                self._errors["log_write_failed"] += 1
                record["errors"] = [*errors, "log_write_failed"]
                print(json.dumps(record), file=sys.stderr, flush=True)
            return record["errors"], self._requests, dict(self._errors)

    @contextmanager
    def request(self, operation):
        """Set the actual response status inside the block. Exceptions propagate."""
        labels = ("health", "intake", "delivery", "sample")
        label = operation if type(operation) is str and operation in labels else UNKNOWN
        request = Request()
        start = perf_counter()
        errors = []
        try:
            yield request
        except BaseException:
            errors.append("handler_exception")
            raise
        finally:
            status = int(request.status) if isinstance(request.status, HTTPStatus) else request.status
            if type(status) is not int or not 100 <= status <= 599:
                status = UNKNOWN
                if not errors:
                    errors.append("status_unknown")
            elif status >= 400:
                errors.append(f"http_{status}")
            self._emit("request", errors, operation=label, status=status,
                       duration_ms=round((perf_counter() - start) * 1000, 3))

    def health(self):
        """Probe the configured directory without modifying existing data."""
        errors = []
        try:
            with NamedTemporaryFile(dir=self.storage_dir) as probe:
                probe.write(b"ok")
                probe.flush()
            writable = True
        except (OSError, ValueError):
            writable = False
            errors.append("storage_probe_failed")

        depth = UNKNOWN
        if self.queue_depth is None:
            errors.append("queue_unconfigured")
        else:
            try:
                value = self.queue_depth()
                if type(value) is not int or value < 0:
                    raise ValueError
                depth = value
            except Exception:
                errors.append("queue_probe_failed")

        fields = dict(process_up=True, storage_writable=writable, queue_depth=depth)
        issues, count, totals = self._emit("health", errors, **fields)
        return dict(**fields, ok=not issues, errors=issues,
                    requests=count, error_counts=totals)
