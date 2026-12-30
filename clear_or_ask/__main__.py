"""python -m clear_or_ask <command>"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import ai, reader


def where_is_the_key() -> tuple[str, str | None]:
    """Through the program that holds the key, or with GEMINI_API_KEY."""
    from .key_holder import ADDRESS, is_open
    if is_open():
        return ADDRESS, None
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("There is no key. Run python -m clear_or_ask key in another window, or set GEMINI_API_KEY.")
    return ai.GOOGLE, key


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="clear_or_ask", description="Which supplier invoices can pass without anybody looking at them?")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("make", help="create the 200 invoices, the ERP and the solutions")
    commands.add_parser("key", help="ask for the Gemini key in a window and keep it in memory")
    read = commands.add_parser("read", help="read invoices with Gemini")
    read.add_argument("group", choices=["tune", "measure"])
    read.add_argument("--only", nargs="*", help="some invoices of the group")
    triage = commands.add_parser("triage", help="put invoices that were read into the queue")
    triage.add_argument("invoices", nargs="*")
    commands.add_parser("threshold", help="choose the threshold with the 60 invoices, before opening the other 140")
    commands.add_parser("measure", help="the published numbers; no key needed")
    commands.add_parser("site", help="write the data of the demo page and the numbers of the README")
    commands.add_parser("timing", help="prepare the 40 invoices to time, or save the times when they are done")
    serve = commands.add_parser("serve", help="open the review screen on this computer")
    serve.add_argument("--port", type=int, default=8770)
    serve.add_argument("--state", default=None, help="where the queue is kept")
    args = parser.parse_args(argv)

    if args.command == "make":
        from .make import make
        print(f"{len(make())} invoices written to data/invoices")
    elif args.command == "key":
        from .key_holder import main as hold
        return hold()
    elif args.command == "read":
        names = [name for name in reader.groups()[args.group] if not args.only or name in args.only]
        try:
            problems = reader.read(names, *where_is_the_key())
        except reader.NotYet as error:
            print(error, file=sys.stderr)
            return 1
        for problem in problems:
            print(f"Stopped. {problem}\nRun it again later: it continues where it stopped.", file=sys.stderr)
        return 1 if problems else 0
    elif args.command == "threshold":
        from .measure import fix_threshold, name_of
        if reader.THRESHOLD.exists() and any(name in reader.load(reader.RUNS / f"{ai.READER}.jsonl") for name in reader.groups()["measure"]):
            print("The 140 were already read with this threshold. It stays as it is.", file=sys.stderr)
            return 1
        fixed = fix_threshold()
        print(f"Threshold {name_of(fixed['threshold'])}, without AI {name_of(fixed['patterns'])}. Saved in threshold.json")
    elif args.command == "measure":
        from .measure import report, results
        print(report(results()))
    elif args.command == "site":
        from .site import write_site
        write_site()
        print("Written: docs/data and the numbers in README.md")
    elif args.command == "timing":
        from .desk import Desk
        from .measure import export_times, timing_list
        from .server import TIMING
        desk, wanted = Desk(), timing_list()
        for item in wanted:
            desk.receive(item["invoice"])
        TIMING.write_text(json.dumps(wanted) + "\n", encoding="utf-8", newline="\n")
        done = export_times(desk.history())
        desk.close()
        print(f"{done} of {len(wanted)} timed." + (" Saved in runs/times.json" if done == len(wanted) else " Open the review screen and choose Timing."))
    elif args.command == "serve":
        from .desk import STATE
        from .server import serve
        server = serve(args.port, args.state or STATE)
        print(f"The review screen is at http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.server_close()
            server.desk.close()
    elif args.command == "triage":
        from .desk import Desk
        desk = Desk()
        for name in args.invoices or sorted(reader.load(reader.RUNS / f"{ai.READER}.jsonl")):
            case = desk.receive(name)
            print(f"{name}  {case['status']:<7} {' '.join(case['reasons'])}")
        desk.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
