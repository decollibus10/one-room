"""Run the homeowner intake on this PC, or print the call list. See README.md."""
import argparse
import asyncio
import json
import signal
import sys
from pathlib import Path

from storm_intake.form import RANK_TO_URGENCY, SERVICES, URGENCY, show_phone
from storm_intake.server import Intake
from storm_intake.store import Store, read_queue

DEFAULT_DB = Path(__file__).parent / "data" / "intake.db"
TAKEN_PORTS = {8768, 8792}  # Other services on this PC.


async def _serve(args):
    store = Store(args.db, max_waiting=args.max_waiting)
    try:
        intake = Intake(store, max_connections=args.max_connections)
        port = await intake.start("127.0.0.1", args.port)
        print(f"Intake is open at http://127.0.0.1:{port}/  (this PC only)\n"
              f"Requests are saved in {store.path}\nPress Ctrl+C to stop.", flush=True)
        stop = asyncio.Event()
        try:
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
        except NotImplementedError:
            pass  # Windows. Ctrl+C still stops it cleanly.
        try:
            await stop.wait()
        finally:
            await intake.stop()
    finally:
        store.close()  # Saves everyone already in line.


def _list(args):
    rows = read_queue(args.db, args.limit)
    if args.json:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
        return
    print(f"{len(rows)} request(s). Danger first, then urgent, then the rest. Oldest first in each.")
    for n, row in enumerate(rows, 1):
        label = URGENCY[RANK_TO_URGENCY[row["urgency"]]][1]
        print(f"\n{n}. {label.upper()} | {SERVICES[row['service']]} | {row['ref']}\n"
              f"   {row['name']}, {show_phone(row['phone'])}\n   {row['address']} {row['zip']}")
        if row["details"]:
            print("   " + row["details"].replace("\n", "\n   "))
        if row["other_requests_same_phone"]:
            print(f"   Note: {row['other_requests_same_phone']} other request(s) from this phone.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="open the form on this PC")
    serve.add_argument("--port", type=int, default=48127, help="0 picks a free port")
    serve.add_argument("--max-connections", type=int, default=1000)
    serve.add_argument("--max-waiting", type=int, default=2000)
    show = commands.add_parser("list", help="print the call list (contains personal details)")
    show.add_argument("--json", action="store_true", help="one JSON object per line")
    show.add_argument("--limit", type=int)
    for command in (serve, show):
        command.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        if args.command == "list":
            _list(args)
            return 0
        if args.port in TAKEN_PORTS:
            parser.error(f"port {args.port} belongs to another service on this PC")
        asyncio.run(_serve(args))
        return 0
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
