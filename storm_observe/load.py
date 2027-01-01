"""A bounded, direct-to-loopback HTTP load client. No proxy, redirects or retries."""

import argparse
import http.client
import json
import math
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from . import RUNS, UNKNOWN, utc_now


class InputError(ValueError):
    pass


def target(url):
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})(/(?!/)[!-~]*)?", url)
    if not match or any(char in url for char in "?#\\"):
        raise InputError("Expected http://127.0.0.1:PORT/path without query or fragment")
    port = int(match[1])
    if not 1024 <= port <= 65535 or port in (8768, 8792):
        raise InputError("Use a test port from 1024 to 65535 excluding 8768 and 8792")
    return port, match[2] or "/"


def percentile(ordered, p):
    """Nearest rank on ascending samples, p in (0, 100]."""
    if not ordered:
        return UNKNOWN
    return ordered[math.ceil(p * len(ordered) / 100) - 1]


def attempt(port, path, timeout, body):
    start = perf_counter()
    status = error = None
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        if body is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, body, {"Content-Type": "application/json"})
        with conn.getresponse() as response:
            status = response.status
            # Drain a bounded reply. A partial response must not count as success.
            expected = response.length
            size = len(response.read(1_048_577))
            if size > 1_048_576:
                error = "response_too_large"
            elif expected is not None and size < expected:
                error = "incomplete_response"
            elif not 200 <= status < 300:
                error = f"http_{status}"
    except TimeoutError:
        error = "timeout"
    except ConnectionRefusedError:
        error = "connection_refused"
    except (http.client.HTTPException, ValueError):
        error = "protocol_error"
    except OSError as exc:
        code = getattr(exc, "winerror", None) or exc.errno
        error = f"network_error_{code}" if type(code) is int else "network_error"
    finally:
        conn.close()
    return status, error, (perf_counter() - start) * 1000


def validate(requests, concurrency, timeout, template):
    if not 1 <= requests <= 10_000 or not 1 <= concurrency <= 16 or not 0 < timeout <= 30:
        raise InputError("Use 1-10000 requests, 1-16 workers and timeout (0, 30] seconds")
    if template is not None:
        try:
            if len(template) > 65536 or not isinstance(json.loads(template), dict):
                raise ValueError
        except (ValueError, RecursionError):
            raise InputError("POST needs one synthetic JSON object up to 64 KiB on stdin") from None


def run(url, requests=20, concurrency=4, timeout=3.0, template=None):
    port, path = target(url)
    validate(requests, concurrency, timeout, template)

    def send(i):
        body = None if template is None else template.replace(b"{{i}}", str(i).encode())
        return attempt(port, path, timeout, body)

    started = utc_now()
    start = perf_counter()
    workers = min(concurrency, requests)
    statuses, errors, times = Counter(), Counter(), []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for status, error, latency in pool.map(send, range(1, requests + 1)):
            statuses[str(status) if status is not None else UNKNOWN] += 1
            if error:
                errors[error] += 1
            times.append(latency)
    elapsed = perf_counter() - start
    times.sort()
    failed = sum(errors.values())
    return {
        "started_utc": started, "port": port, "method": "GET" if template is None else "POST",
        "requests": requests, "concurrency": workers, "timeout_s": timeout,
        "succeeded": requests - failed, "failed": failed, "status_counts": dict(statuses),
        "errors": dict(errors), "elapsed_s": round(elapsed, 6),
        "requests_per_second": round(requests / elapsed, 3) if elapsed else UNKNOWN,
        "latency_ms": {f"p{p}": round(percentile(times, p), 3) for p in (50, 90, 95, 99)},
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse otherwise echoes arbitrary input, including rejected URLs.
        self.exit(2, "Invalid arguments. Use --help for options.\n")


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("url", help="http://127.0.0.1:PORT/path on a disposable fixture")
    parser.add_argument("-n", "--requests", type=int, default=20)
    parser.add_argument("-c", "--concurrency", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=3, help="socket timeout in seconds")
    parser.add_argument("--post", action="store_true",
                        help="read a synthetic JSON object from stdin, replacing {{i}} with attempt number")
    parser.add_argument("--output", type=Path, help="new JSON file (default under storm_observe/runs)")
    args = parser.parse_args()
    try:
        target(args.url)
        template = sys.stdin.buffer.read(65537) if args.post else None
        validate(args.requests, args.concurrency, args.timeout, template)
        output = args.output
        if output is None:
            RUNS.mkdir(exist_ok=True)
            output = RUNS / f"load-{uuid4().hex}.json"
        with output.open("x", encoding="utf-8") as dest:
            result = run(args.url, args.requests, args.concurrency, args.timeout, template)
            json.dump(result, dest, indent=2)
            dest.write("\n")
    except InputError as exc:
        print(exc, file=sys.stderr)
        return 2
    except FileExistsError:
        print("Output already exists. Choose a new file.", file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print("Load test I/O failed. Check stdin and the output directory.", file=sys.stderr)
        return 2
    if args.output is None:
        print(f"Saved storm_observe/runs/{output.name}")
    print(json.dumps(result))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
