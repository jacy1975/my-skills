"""Local wall-time rules for the LINE desktop operator. No scheduler or network."""
from __future__ import annotations
from calendar import monthrange
from datetime import date, datetime as DT, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc
DAY = timedelta(days=1)


def require(test, error):
    if not test:
        raise ValueError(error)


def exact(obj, must, may=()):
    require(isinstance(obj, dict), "expected a JSON object")
    extra = set(obj) - set(must) - set(may)
    missing = set(must) - set(obj)
    require(not extra, "unexpected field(s): " + ", ".join(sorted(extra)))
    require(not missing, "missing field(s): " + ", ".join(sorted(missing)))


def integer(n, lo=1, hi=2147483647):
    require(type(n) is int and lo <= n <= hi, f"expected an integer in {lo}..{hi}")
    return n


def clock(v):
    require(isinstance(v, str) and re.fullmatch(r"[0-9]{2}:[0-9]{2}(:[0-9]{2})?", v),
            "time must be HH:mm or HH:mm:ss")
    return time.fromisoformat(v)


def day(v):
    require(isinstance(v, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v),
            "date must be YYYY-MM-DD")
    return date.fromisoformat(v)


def zone(v):
    require(isinstance(v, str) and v, "specify IANA tz, for example Asia/Taipei")
    try:
        return ZoneInfo(v)
    except ZoneInfoNotFoundError:
        raise ValueError("unrecognized IANA tz or missing tzdata") from None


def local_epoch(d, t, tz):
    wall = DT.combine(d, t)
    candidates = set()
    for fold in (0, 1):
        x = int(wall.replace(tzinfo=tz, fold=fold).timestamp())
        if DT.fromtimestamp(x, tz).replace(tzinfo=None) == wall:
            candidates.add(x)
    require(len(candidates) == 1, "ambiguous or nonexistent wall time: " + str(wall))
    return candidates.pop()


def at(v, tz, anchor):
    require(isinstance(v, str), "expected local date and time")
    if " " in v:
        ds, ts = v.split(" ", 1)
        d = day(ds)
    else:
        d, ts = DT.fromtimestamp(anchor, tz).date(), v
    return local_epoch(d, clock(ts), tz)


def iso(epoch, name="UTC"):
    return None if epoch is None else DT.fromtimestamp(epoch, zone(name)).isoformat()


def sequence(values, convert):
    require(type(values) is list and values, "expected a nonempty list")
    return set(map(convert, values))


def dated_slots(rule):
    """All entries in a fixed list need full dates, including the first one."""
    tz = zone(rule["tz"])

    def dated(v):
        require(isinstance(v, str) and " " in v, "each dated slot needs a date and time")
        ds, ts = v.split(" ", 1)
        return local_epoch(day(ds), clock(ts), tz)

    return sorted(sequence(rule["dates"], dated))


def validate(rule):
    exact(rule, ("mode", "tz"), ("at", "dates", "seconds", "times", "weekdays", "days",
                                   "start", "through", "count", "window"))
    mode = rule["mode"]
    fields = {"now": (), "after": ("seconds",), "at": ("at",),
              "dates": ("dates",), "interval": ("at", "seconds"), "daily": ("times",),
              "weekly": ("times", "weekdays"), "monthly": ("times", "days")}
    require(isinstance(mode, str) and mode in fields, "unsupported schedule mode")
    may = ["window"]
    if mode in ("daily", "weekly", "monthly", "interval"):
        may += ["through", "count"]
    if mode in ("daily", "weekly", "monthly"):
        may += ["start"]
    exact(rule, ("mode", "tz", *fields[mode]), may)
    zone(rule["tz"])
    for f in ("seconds", "count", "window"):
        if f in rule:
            integer(rule[f])
    for f in ("start", "through"):
        if f in rule:
            day(rule[f])
    if "start" in rule and "through" in rule:
        require(rule["start"] <= rule["through"], "end is before start")
    if mode == "dates":
        return dated_slots(rule)
    if "times" in rule:
        sequence(rule["times"], clock)
    if "weekdays" in rule:
        sequence(rule["weekdays"], lambda x: integer(x, 1, 7))
    if "days" in rule:
        sequence(rule["days"], lambda x: x if x == "last" else integer(x, 1, 31))


def next_due(rule, anchor, prior=None, completed=0):
    """Return a unique UTC second. Calendar recurrences keep wall time across DST."""
    dates = validate(rule)
    mode, tz = rule["mode"], zone(rule["tz"])
    if mode == "dates":
        return next((x for x in dates if prior is None or x > prior), None)
    if "count" in rule and completed >= rule["count"]:
        return None
    if mode in ("now", "after", "at", "interval"):
        if prior is not None:
            if mode != "interval":
                return None
            result = prior + rule["seconds"]
        elif mode in ("now", "after"):
            result = anchor + rule.get("seconds", 0)
        else:
            result = at(rule["at"], tz, anchor)
            tolerance = 60 if rule["at"].count(":") == 1 else 1
            require(result + tolerance > anchor, "time already passed; supply an explicit future date")
        if "through" in rule and DT.fromtimestamp(result, tz).date() > day(rule["through"]):
            return None
        return result
    # A user-specified start pins *all* slots, including missed ones. Never
    # substitute new dates for occurrences in a finite authorized schedule.
    # An unanchored rule may start in the current minute (HH:mm precision).
    pinned = prior is None and "start" in rule
    start = anchor if prior is None else prior + 1
    d = day(rule["start"]) if pinned else DT.fromtimestamp(start, tz).date()
    minute_times = {clock(v) for v in rule["times"] if v.count(":") == 1}
    lower_wall = DT.fromtimestamp(start, tz).replace(tzinfo=None)
    end = day(rule["through"]) if "through" in rule else date.max
    times = sorted(sequence(rule["times"], clock))
    while d <= end:
        chosen = mode == "daily"
        if mode == "weekly":
            chosen = d.isoweekday() in rule["weekdays"]
        if mode == "monthly":
            days = rule["days"]
            chosen = d.day in days or ("last" in days and d.day == monthrange(d.year, d.month)[1])
        if chosen:
            for t in times:
                wall = DT.combine(d, t)
                live_minute = (prior is None and not pinned and t in minute_times and
                               wall == lower_wall.replace(second=0, microsecond=0))
                if not pinned and not live_minute and wall < lower_wall:
                    continue
                x = local_epoch(d, t, tz)
                if pinned or live_minute or x >= start:
                    return x
        if d == date.max:
            break
        d += DAY
    return None


def preview(rule, anchor, limit=5):
    due, out = None, []
    for i in range(integer(limit, 1, 1000)):
        due = next_due(rule, anchor, due, i)
        if due is None:
            break
        out.append(iso(due, rule["tz"]))
    require(out, "no occurrence in this date range")
    return out
