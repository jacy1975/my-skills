"""Crash-conservative receipt ledger. All methods are local and never send anything."""
from contextlib import contextmanager
import json
import math
from pathlib import Path
import secrets
import sqlite3
import time
from manifest import digest, verify_selection, versions, version, actions
from timing import iso, next_due, require

FINAL = {"verified", "unknown", "missed", "cancelled", "skipped"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, rule TEXT NOT NULL, hashes TEXT NOT NULL,
 nt INT NOT NULL, ni INT NOT NULL, anchor INT NOT NULL, seq INT NOT NULL,
 due INT, deadline INT, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS deliveries(
 id TEXT NOT NULL, seq INT NOT NULL, dest INT NOT NULL, item INT NOT NULL,
 state TEXT NOT NULL, token TEXT, stamp INT NOT NULL, PRIMARY KEY(id,seq,dest,item));
CREATE TABLE IF NOT EXISTS events(
 id TEXT NOT NULL, seq INT NOT NULL, due INT, stamp INT NOT NULL,
 action TEXT NOT NULL, dest INT, item INT, receipt TEXT);
CREATE TABLE IF NOT EXISTS leases(
 token TEXT PRIMARY KEY, id TEXT NOT NULL, seq INT NOT NULL, expires REAL NOT NULL,
 expected INT NOT NULL, consumed INT NOT NULL DEFAULT 0);
"""


def cutoff(rule, anchor, due, seq, *, completed_at=None):
    """Default start within 60 s. Each verified action can allow the next 60 s.

    A fixed window is always for the whole slot. A later occurrence always wins.
    Callers must never advance an already-expired deadline.
    """
    if due is None:
        return None
    length = rule.get("window", None if rule["mode"] == "now" else 60)
    if length is None:
        return None
    end = due + length
    if completed_at is not None and "window" not in rule:
        end = max(end, int(completed_at) + 60)
    if rule["mode"] in ("dates", "interval", "daily", "weekly", "monthly"):
        try:
            nxt = next_due(rule, anchor, due, seq)
        except ValueError:
            nxt = None  # Hold affected future slot when advancing, not the current one.
        if nxt is not None:
            end = min(end, nxt)
    if "through" in rule and iso(end - 1, rule["tz"])[:10] > rule["through"]:
        # Do not assume midnight exists, or that the last local day lasts 24 h.
        lo, hi = due, end
        while lo + 1 < hi:
            middle = (lo + hi) // 2
            if iso(middle, rule["tz"])[:10] <= rule["through"]:
                lo = middle
            else:
                hi = middle
        end = hi
    return end


def phase(j, now):
    if j["state"] != "active":
        return j["state"]
    if now < j["due"]:
        return "early"
    if j["deadline"] is not None and now >= j["deadline"]:
        return "expired"
    return "ready"


class Ledger:
    def __init__(self, path, now=time.time):
        self.now = now
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    @contextmanager
    def write(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def get(self, key):
        j = self.db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
        require(j is not None, "unknown job")
        return dict(j)

    def match(self, plan):
        j = self.get(plan["id"])
        require(j["fingerprint"] == digest(plan), "manifest changed for existing id; pause and reconcile")
        return j

    def log(self, j, action, dest=None, item=None, receipt=None):
        self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                        (j["id"], j["seq"], j["due"], int(self.now()), action, dest, item, receipt))

    def install_slot(self, j):
        self.db.executemany("INSERT INTO deliveries VALUES(?,?,?,?,?,?,?)",
                            ((j["id"], j["seq"], d, i, "pending", None, int(self.now()))
                             for d in range(1, j["nt"] + 1) for i in range(1, j["ni"] + 1)))
        self.log(j, "planned")

    def begin(self, plan):
        rule, key = plan["schedule"], plan["id"]
        now = math.ceil(self.now()) if rule["mode"] == "after" else int(self.now())
        hashes = versions(plan)
        with self.write():
            if self.db.execute("SELECT 1 FROM jobs WHERE id=?", (key,)).fetchone():
                j = self.match(plan)
                require(json.loads(j["hashes"]) == hashes, "file changed since planning")
            else:
                due = next_due(rule, now)
                require(due is not None, "no matching future slot")
                end = cutoff(rule, now, due, 1)
                self.db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                (key, digest(plan), json.dumps(rule), json.dumps(hashes),
                                 len(plan["targets"]), len(plan["items"]), now, 1, due, end, "active"))
                self.install_slot(self.get(key))
        return self.status(key)

    def tasks(self):
        keys = self.db.execute("SELECT id FROM jobs WHERE state IN ('active','paused') "
                               "OR id IN (SELECT id FROM deliveries WHERE state IN ('unknown','in_flight')) "
                               "ORDER BY due,id").fetchall()
        return [{k: v for k, v in self.status(row[0]).items() if k not in ('rows','now')}
                for row in keys]

    def status(self, key, history=False):
        j = self.get(key)
        now = int(self.now())
        tz = json.loads(j["rule"])["tz"]
        mode = phase(j, now)
        result = dict(id=key, slot=j["seq"], phase=mode, tz=tz, now=iso(now, tz),
                      due=iso(j["due"], tz), due_utc=iso(j["due"]), until_exclusive=iso(j["deadline"], tz),
                      wait_seconds=max(0, j["due"] - now) if mode == "early" else 0)
        result["rows"] = [dict(r) for r in self.db.execute(
            "SELECT dest,item,state,stamp FROM deliveries WHERE id=? AND seq=? ORDER BY dest,item",
            (key, j["seq"]))]
        result["counts"] = {r[0]: r[1] for r in self.db.execute(
            "SELECT state,COUNT(*) FROM deliveries WHERE id=? GROUP BY state", (key,))}
        if history:
            result["history"] = [dict(r) for r in self.db.execute(
                "SELECT seq,due,stamp,action,dest,item,receipt FROM events WHERE id=? ORDER BY rowid", (key,))]
        return result

    def precheck(self, plan):
        j = self.match(plan)
        hashes = json.loads(j["hashes"])
        blocked = []
        for i, h in hashes.items():
            try:
                if version(plan["items"][int(i)-1]["file"]) != h:
                    blocked.append(int(i))
            except (ValueError, OSError):
                blocked.append(int(i))
        result = self.status(j["id"])
        result["blocked_files"] = blocked
        safe = result["phase"] == "ready" and not result["counts"].get("in_flight")
        result["actions"] = actions(plan, result["rows"], blocked) if safe else []
        return result

    def reserve(self, plan, seq, targets, items, observed, seen):
        method = verify_selection(plan, items, targets, observed)
        key = plan["id"]
        j = self.match(plan)
        if method == "file":
            hashes = json.loads(j["hashes"])
            for i in items:
                require(version(plan["items"][i - 1]["file"]) == hashes[str(i)], "changed attachment")
        token = secrets.token_hex(12)
        with self.write():
            j = self.match(plan)
            now = self.now()
            require(j["seq"] == seq and phase(j, now) == "ready", "wrong slot or outside active time")
            require(type(seen) in (float, int) and 0 <= now - seen <= 30 and seen >= j["due"],
                    "reobserve after due time and within 30 seconds of this action")
            require(not self.db.execute("SELECT 1 FROM deliveries WHERE id=? AND seq=? AND state='in_flight'",
                                        (key, seq)).fetchone(), "check outstanding submission first")
            require(not self.db.execute(
                "SELECT 1 FROM leases JOIN deliveries USING(token) WHERE deliveries.state='in_flight' "
                "AND leases.expires>?", (now,)).fetchone(), "another desktop action is in progress")
            for d in targets:
                for i in items:
                    ok = self.db.execute("UPDATE deliveries SET state='in_flight', token=?, stamp=? "
                                         "WHERE id=? AND seq=? AND dest=? AND item=? AND state='pending'",
                                         (token, int(now), key, seq, d, i)).rowcount
                    require(ok == 1, "not pending; do not submit")
                    self.log(j, "in_flight", d, i)
            expires = min(seen + 30, j["deadline"] if j["deadline"] is not None else seen + 30)
            require(expires > self.now(), "selection expired; observe again")
            self.db.execute("INSERT INTO leases(token,id,seq,expires,expected) VALUES(?,?,?,?,?)",
                            (token, key, seq, expires, len(targets)*len(items)))
        return dict(id=key, slot=seq, method=method, targets=targets, items=items,
                    token=token, valid_before_epoch_ms=int(expires * 1000))

    def authorize_once(self, plan, seq, token):
        """Consume one fresh ledger ticket. User consent and UI checks remain separate."""
        with self.write():
            j = self.match(plan)
            key = plan["id"]
            lease = self.db.execute("SELECT * FROM leases WHERE id=? AND seq=? AND token=?",
                                    (key, seq, token)).fetchone()
            require(lease is not None and not lease["consumed"], "invalidated or used ticket")
            require(j["seq"] == seq and phase(j, self.now()) == "ready", "job not active for this time")
            cells = self.db.execute("SELECT dest,item FROM deliveries WHERE id=? AND seq=? "
                                    "AND token=? AND state='in_flight'", (key,seq,token)).fetchall()
            require(lease["expected"] == len(cells), "incomplete selection")
            hashes = json.loads(j["hashes"])
            for item in set(str(c["item"]) for c in cells):
                if item in hashes:
                    require(version(plan["items"][int(item)-1]["file"]) == hashes[item],
                            "file changed after selection")
            require(self.now() < lease["expires"], "ticket expired; do not submit")
            self.db.execute("UPDATE leases SET consumed=1 WHERE token=?", (token,))
            self.log(j,"checked")
            return dict(id=key,slot=seq,checked=True,valid_before_epoch_ms=int(lease["expires"]*1000),
                        rows=[dict(c) for c in cells])

    def outcome(self, key, seq, token, result, targets=None, items=None, evidence=None):
        require(result in {"verified", "unknown", "not_sent"}, "unsupported outcome")
        if result != "unknown":
            require(type(evidence) is str and evidence.strip(), "read the chat and provide outcome evidence")
        with self.write():
            j = self.get(key)
            require(seq == j["seq"], "wrong slot")
            if result == "verified":
                lease = self.db.execute("SELECT consumed FROM leases WHERE id=? AND seq=? AND token=?",
                                        (key, seq, token)).fetchone()
                require(lease is not None and lease["consumed"] == 1,
                        "ticket was not confirmed; cannot report a verified submission")
            rows = self.db.execute("SELECT * FROM deliveries WHERE id=? AND seq=? AND token=?",
                                   (key, seq, token)).fetchall()
            selected = [r for r in rows if (targets is None or r["dest"] in targets)
                        and (items is None or r["item"] in items)]
            require(selected, "no matching receipt entries")
            if targets is not None:
                require(set(targets) == {r["dest"] for r in selected}, "mismatched targets")
            if items is not None:
                require(set(items) == {r["item"] for r in selected}, "mismatched items")
            for r in selected:
                require(r["state"] in ("in_flight", "unknown"), "already resolved")
                state = result
                if result == "not_sent":
                    state = "cancelled" if j["state"] == "cancelled" else "pending"
                self.db.execute("UPDATE deliveries SET state=?,stamp=? WHERE id=? AND seq=? AND dest=? AND item=?",
                                (state, int(self.now()), key, seq, r["dest"], r["item"]))
                self.log(j, result, r["dest"], r["item"], digest(evidence) if evidence else None)
            # One action can create many receipts. Only its first positive receipt
            # can renew a live default slot. A retry or a pause never buys time.
            now = self.now()
            if (result == "verified" and j["deadline"] is not None and phase(j, now) == "ready"
                    and not any(row["state"] == "verified" for row in rows)
                    and self.db.execute("SELECT 1 FROM deliveries WHERE id=? AND seq=? "
                                        "AND state='pending' LIMIT 1", (key, seq)).fetchone()):
                rule = json.loads(j["rule"])
                if "window" not in rule:
                    limit = cutoff(rule, j["anchor"], j["due"], seq, completed_at=now)
                    if limit > j["deadline"]:
                        self.db.execute("UPDATE jobs SET deadline=? WHERE id=?", (limit, key))
        return self.status(key)

    def recover(self, key):
        j = self.get(key)
        result = self.status(key)
        result["check_only"] = [dict(r) for r in self.db.execute(
            "SELECT dest,item,state,token FROM deliveries WHERE id=? AND seq=? AND state IN ('in_flight','unknown')",
            (key, j["seq"]))]
        return result

    def mark_pending(self, j, state, targets=None, items=None):
        rows = self.db.execute("SELECT dest,item FROM deliveries WHERE id=? AND seq=? AND state='pending'",
                               (j["id"], j["seq"])).fetchall()
        chosen = [r for r in rows if (targets is None or r["dest"] in targets)
                  and (items is None or r["item"] in items)]
        if targets is not None or items is not None:
            require(chosen, "no matching pending rows")
            if targets is not None:
                require(set(targets) == {r["dest"] for r in chosen}, "check pending targets")
            if items is not None:
                require(set(items) == {r["item"] for r in chosen}, "check pending items")
        for r in chosen:
            self.db.execute("UPDATE deliveries SET state=?,stamp=? WHERE id=? AND seq=? AND dest=? AND item=?",
                            (state, int(self.now()), j["id"], j["seq"], r["dest"], r["item"]))
            self.log(j, state, r["dest"], r["item"])

    def control(self, key, cmd, seq=None, targets=None, items=None):
        with self.write():
            j = self.get(key)
            require(j["state"] in ("active", "paused"), "job closed")
            if cmd in ("pause", "resume", "cancel"):
                state = {"pause": "paused", "resume": "active", "cancel": "cancelled"}[cmd]
                require(j["state"] != state, "unchanged state")
                if cmd == "cancel":
                    self.mark_pending(j, "cancelled")
                if cmd in ("pause", "cancel"):
                    self.db.execute("UPDATE leases SET consumed=2 WHERE id=? AND consumed=0", (key,))
                self.db.execute("UPDATE jobs SET state=? WHERE id=?", (state, key))
                self.log(j, cmd)
            elif cmd == "skip":
                require(j["seq"] == seq and (targets or items), "specify current slot and the rows to skip")
                self.mark_pending(j, "skipped", targets, items)
            elif cmd == "advance":
                require(j["seq"] == seq and j["state"] == "active", "slot changed or inactive")
                if phase(j, self.now()) == "expired":
                    self.mark_pending(j, "missed")
                remaining = [r[0] for r in self.db.execute(
                    "SELECT state FROM deliveries WHERE id=? AND seq=?", (key, seq))]
                require(all(x in FINAL for x in remaining), "pending or in-flight rows still exist")
                require("unknown" not in remaining,
                        "reconcile uncertain submissions before advancing this job")
                rule = json.loads(j["rule"])
                due = next_due(rule, j["anchor"], j["due"], seq)
                self.log(j, "closed")
                if due is None:
                    self.db.execute("UPDATE jobs SET state='closed' WHERE id=?", (key,))
                else:
                    end = cutoff(rule, j["anchor"], due, seq + 1)
                    self.db.execute("UPDATE jobs SET seq=?,due=?,deadline=? WHERE id=?",
                                    (seq + 1, due, end, key))
                    self.install_slot(self.get(key))
            else:
                raise ValueError("unsupported operation")
        return self.status(key)
