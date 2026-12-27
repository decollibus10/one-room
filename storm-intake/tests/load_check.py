"""Small load check. Starts its own server on a free port and stops only that one.

Run: python tests/load_check.py
Uses made-up people and a temporary database. At most 400 connections, reused.
"""
import asyncio
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

from helpers import ROOT, answers
from storm_intake.store import read_queue

URGENCY = ("soon", "soon", "soon", "urgent", "danger")


def request_bytes(n):
    body = urlencode(answers(n, urgency=URGENCY[n % 5], phone=f"732 {200 + n // 10000} {n % 10000:04d}"))
    return (f"POST /request HTTP/1.1\r\nHost: test\r\nX-Storm-Page: 1\r\nAccept-Encoding: gzip\r\n"
            f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\n\r\n{body}").encode()


async def reply(reader):
    head = (await reader.readuntil(b"\r\n\r\n")).decode()
    await reader.readexactly(int(re.search(r"Content-Length: (\d+)", head)[1]))
    ref = re.search(r"X-Storm-Ref: (\S+)", head)
    return int(head[9:12]), ref and ref[1]


class Run:
    def __init__(self, port):
        self.port, self.times, self.codes, self.refs, self.errors = port, [], {}, {}, []

    async def people(self, todo, repeat_every=0):
        """One reused connection sending for many people, one after another."""
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            while todo:
                n = todo.pop()
                sends = 2 if repeat_every and n % repeat_every == 0 else 1
                while sends:
                    began = time.perf_counter()
                    writer.write(request_bytes(n))
                    status, ref = await asyncio.wait_for(reply(reader), 60)
                    self.times.append(time.perf_counter() - began)
                    self.codes[status] = self.codes.get(status, 0) + 1
                    if status == 200:
                        if self.refs.setdefault(n, ref) != ref:
                            self.errors.append(f"person {n} got two codes")
                        sends -= 1
                    elif status == 503:
                        # Real phones wait 5 to 20 seconds. Shortened to keep this check quick.
                        await asyncio.sleep(random.uniform(0.05, 0.3))
                    else:
                        self.errors.append(f"unexpected status {status}")
                        sends -= 1
        except Exception as exc:
            self.errors.append(f"{type(exc).__name__}: {exc}")
        finally:
            writer.close()

    async def slow_phone(self, n, seconds):
        """Sends its request in ten pieces."""
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
            data = request_bytes(n)
            step = len(data) // 10 + 1
            for i in range(0, len(data), step):
                writer.write(data[i:i + step])
                await writer.drain()
                await asyncio.sleep(seconds / 10)
            status, ref = await asyncio.wait_for(reply(reader), 60)
            self.codes[status] = self.codes.get(status, 0) + 1
            if status == 200:
                self.refs[n] = ref
            else:
                self.errors.append(f"slow phone got {status}")
            writer.close()
        except Exception as exc:
            self.errors.append(f"slow phone {type(exc).__name__}: {exc}")


def memory(pid):
    if sys.platform != "win32":
        return "unknown"
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    found = re.search(r'"([\d,.]+ K)"', out)
    return found[1] if found else "unknown"


def phase(name, work, *options):
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "load.db"
        proc = subprocess.Popen([sys.executable, str(ROOT / "intake.py"), "serve", "--port", "0", "--db", str(db),
                                 *options], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            run = Run(int(re.search(r"127\.0\.0\.1:(\d+)", proc.stdout.readline())[1]))
            began = time.perf_counter()
            expected = asyncio.run(work(run))
            took = time.perf_counter() - began
            used = memory(proc.pid)
        finally:
            proc.kill()
            proc.wait(10)
            proc.stdout.close()
        rows = read_queue(db)
    times = sorted(run.times)
    at = lambda p: f"{times[min(len(times) - 1, int(len(times) * p))] * 1000:.0f} ms"  # noqa: E731
    order = [(r["urgency"], r["seq"]) for r in rows]
    checks = {
        "everyone confirmed": len(run.refs) == expected,
        "stored exactly once each": sorted(r["ref"] for r in rows) == sorted(run.refs.values()),
        "danger first, then oldest": order == sorted(order),
        "no unexpected errors": not run.errors,
    }
    print(f"\n{name}\n  people {expected}, answers {run.codes}, {len(times) / took:.0f} timed requests per second, "
          f"{took:.1f} s\n  time to answer: middle {at(.5)}, 95% {at(.95)}, 99% {at(.99)}, worst {at(1)}\n"
          f"  server memory at the end: {used}")
    for check, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {check}")
    for error in run.errors[:5]:
        print("   ", error)
    return run, all(checks.values())


async def crowd(run):
    todo = list(range(1, 3001))
    await asyncio.gather(*(run.people(todo, repeat_every=4) for _ in range(100)))
    return 3000


async def flood(run):
    todo = list(range(1, 1001))
    await asyncio.gather(*(run.people(todo) for _ in range(200)))
    return 1000


async def slow(run):
    todo = list(range(1001, 2001))
    phones = [asyncio.create_task(run.slow_phone(n, 6)) for n in range(1, 301)]
    await asyncio.sleep(1)
    await asyncio.gather(*(run.people(todo) for _ in range(20)))
    await asyncio.gather(*phones)
    return 1300


if __name__ == "__main__":
    import faulthandler
    faulthandler.cancel_dump_traceback_later()
    faulthandler.dump_traceback_later(150, exit=True)
    _, a = phase("Crowd: 100 connections, every 4th person sends twice", crowd)
    flooded, b = phase("Flood: 200 connections, waiting line cut to 10", flood, "--max-waiting", "10")
    if 503 not in flooded.codes:
        print("  FAIL  the flood never filled the line, so overload was not tested")
        b = False
    _, c = phase("Weak signal: 300 slow phones, plus 1000 normal requests", slow)
    print("\nALL PASS" if a and b and c else "\nFAILED")
    sys.exit(0 if a and b and c else 1)
