"""CLI for the foreground LINE skill. It never contacts LINE or installs a task."""
import argparse
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import time
sys.dont_write_bytecode = True
from manifest import normalize, parse, clean_id, versions, batches, actions, revision
from timing import preview, exact
from ledger import Ledger


def indexes(s):
    vals = [int(v) for v in s.split(",")]
    if not all(n > 0 for n in vals) or len(set(vals)) != len(vals):
        raise argparse.ArgumentTypeError("use distinct 1-based numbers")
    return vals


def read(path):
    return parse((sys.stdin.buffer.read() if path == "-" else Path(path).read_bytes()).decode("utf-8-sig"))


def arguments():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db", help="local SQLite ledger; use default for real jobs")
    sub = cli.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="active, paused or unresolved jobs in this ledger")
    for action in ("preview", "begin", "check", "reserve", "confirm", "result", "status",
                   "history", "recover", "pause", "resume", "skip", "cancel", "advance"):
        p = sub.add_parser(action)
        if action in ("preview", "begin", "check", "reserve", "confirm"):
            p.add_argument("plan", help="UTF-8 JSON file or - for stdin")
        else:
            p.add_argument("id")
        if action == "preview":
            p.add_argument("--limit", type=int, default=5)
        if action in ("reserve", "confirm", "result", "skip", "advance"):
            p.add_argument("--slot", type=int, required=True)
        if action in ("reserve", "result", "skip"):
            p.add_argument("--targets", type=indexes, required=action == "reserve")
            p.add_argument("--items", type=indexes, required=action == "reserve")
        if action == "reserve":
            p.add_argument("--observed", required=True, help="UTF-8 observed {targets,items} or target array, or -")
            p.add_argument("--seen-ms", type=int, required=True, help="epoch ms of the actual UI observation")
        if action in ("confirm","result"):
            p.add_argument("token")
        if action == "result":
            p.add_argument("outcome", choices=["verified", "unknown", "not_sent"])
            p.add_argument("--evidence", help="brief verification detail; only its digest is stored")
    return cli.parse_args()


def run(args):
    name = args.cmd
    paired = name == "reserve" and args.plan == "-" and args.observed == "-"
    if hasattr(args, "plan"):
        data = read(args.plan)
        if paired:
            exact(data, ["plan", "observed"])
        plan = normalize(data["plan"] if paired else data)
        key = plan["id"]
    elif name != "list":
        key = clean_id(args.id)
    if name == "preview":
        anchor = math.ceil(time.time()) if plan["schedule"]["mode"] == "after" else int(time.time())
        slots = preview(plan["schedule"], anchor, args.limit)
        steps = actions(plan)
        files = versions(plan)
        shares = batches(len(plan["targets"])) if any(x["method"] == "share" for x in steps) else []
        return dict(id=key, preview_only=True, times=slots, targets=len(plan["targets"]),
                    share_batches=shares, items=len(plan["items"]), steps_per_slot=len(steps),
                    actions=steps, files=files, preview_revision=revision(plan, files))
    loc = args.db or str(Path(os.environ["LOCALAPPDATA"]) / "LineChatSend" / "receipts.sqlite3")
    db = Ledger(loc)
    try:
        if name == "list":
            return db.tasks()
        if name == "begin":
            return db.begin(plan)
        if name == "check":
            return db.precheck(plan)
        if name == "reserve":
            return db.reserve(plan, args.slot, args.targets, args.items,
                              data["observed"] if paired else read(args.observed), args.seen_ms / 1000)
        if name == "confirm":
            return db.authorize_once(plan,args.slot,args.token)
        if name == "result":
            return db.outcome(key, args.slot, args.token, args.outcome, args.targets, args.items,
                              args.evidence)
        if name in ("status", "history"):
            return db.status(key, history=name == "history")
        if name == "recover":
            return db.recover(key)
        return db.control(key, name, getattr(args, "slot", None),
                          getattr(args, "targets", None), getattr(args, "items", None))
    finally:
        db.close()


if __name__ == "__main__":
    try:
        print(json.dumps(run(arguments()), ensure_ascii=True, separators=(",", ":")))
    except (ValueError, OSError, RuntimeError, OverflowError, KeyError, sqlite3.Error) as e:
        print(json.dumps({"blocked": True, "reason": str(e)}, ensure_ascii=True))
        sys.exit(2)
