"""Check a LINE delivery manifest and local file versions. No desktop calls."""
import hashlib
import json
from pathlib import Path
import re
import unicodedata as ud
from timing import exact, require, validate, day, clock


def parse(data):
    def clean(pairs):
        out = {}
        for label, val in pairs:
            require(label not in out, "duplicate JSON key")
            out[label] = val
        return out
    return json.loads(data, object_pairs_hook=clean,
                      parse_constant=lambda _: require(False, "invalid JSON number"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf8")).hexdigest()


def clean_id(key):
    require(isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{6,80}", key),
            "use a stable opaque job id with 6-80 letters, digits, hyphens or underscores")
    return key


def label_key(x):
    """Conservative comparison only. Never replace the user's display name or text."""
    plain = "".join(c for c in ud.normalize("NFKC", x).casefold()
                    if ud.category(c) != "Cf" and not 0xFE00 <= ord(c) <= 0xFE0F)
    return " ".join(plain.split())


def visible(x, multiline=False):
    require(type(x) is str and x.strip() and label_key(x), "missing or invisible text")
    require(all((ch in "\n\r\t" and multiline) or ud.category(ch) not in ("Cc", "Cs") for ch in x),
            "control character in name or content")
    if not multiline:
        require(x == x.strip() and not any(c in x for c in "\u2028\u2029\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"),
                "use an exact visible name without padding or bidi overrides")
    return x


def recipient(obj):
    require(type(obj) is dict, "each target is an object")
    if obj.get("kind") == "keep":
        exact(obj, ["kind"])
        return ("keep", "")
    exact(obj, ["kind", "name"], ["hint"])
    require(obj["kind"] in ("friend", "group", "chat"), "unknown destination kind")
    name = visible(obj["name"])
    if "hint" in obj:
        visible(obj["hint"])
    return obj["kind"], ud.normalize("NFC", name)


def targets(rows):
    require(type(rows) is list and rows, "no destination")
    result, used, names = [], {}, {}
    for row in rows:
        key = recipient(row)
        if key in used:
            require(used[key] == row, "same display name with inconsistent identity: clarify")
            continue
        if key[0] != "keep":
            alias = label_key(key[1])
            require(alias not in names, "similar names: resolve identities before splitting into distinct jobs")
            names[alias] = True
        used[key] = row
        result.append(row)
    if ("keep", "") in used:
        for alias in names:
            require(alias.replace(" ", "") not in
                    ("keep筆記", "keep笔记", "keep備忘錄", "keep备忘录", "keepmemo"),
                    "possible duplicate or imitation of built-in Keep; check identity separately")
    return result


def version(name):
    visible(name)
    p = Path(name)
    require(p.is_absolute() and p.is_file(), "missing or non-absolute file")
    require(not any(c in name for c in '"<>|?*') and not name.startswith(("\\\\.\\", "\\\\?\\")),
            "use a normal drive or UNC file path")
    require(":" not in name[len(p.drive):], "alternate file stream not accepted")
    before = p.stat()
    require(before.st_size > 0, "empty file")
    with p.open("rb") as stream:
        h = hashlib.file_digest(stream, "sha256").hexdigest()
    after = p.stat()
    require((before.st_size, before.st_mtime_ns, before.st_ino) ==
            (after.st_size, after.st_mtime_ns, after.st_ino), "file changed during validation")
    return {"bytes": after.st_size, "sha256": h}


def part(row):
    require(type(row) is dict and len(row) == 1, "each item must contain just text, file or share")
    key, value = next(iter(row.items()))
    if key == "text":
        visible(value, True)
    elif key == "file":
        visible(value)
        require(Path(value).is_absolute(), "file path must be absolute")
    elif key == "share":
        exact(value, ["source", "type", "match", "when"], ["hint"])
        recipient(value["source"])
        require(value["type"] in ("text", "file", "photo", "video"), "unsupported share type")
        visible(value["match"], value["type"] == "text")
        d, t = visible(value["when"]).split(" ", 1)
        day(d)
        clock(t)
        if "hint" in value:
            visible(value["hint"])
    else:
        raise ValueError("unknown item")
    return key


def normalize(data):
    exact(data, ["id", "schedule", "targets", "items"], ["preview_revision"])
    if "preview_revision" in data:
        v = data["preview_revision"]
        require(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v), "invalid preview revision")
    clean_id(data["id"])
    validate(data["schedule"])
    dest = targets(data["targets"])
    items = data["items"]
    require(type(items) is list and items, "no items")
    seen, files = set(), set()
    for item in items:
        kind = part(item)
        fp = digest(item)
        require(fp not in seen, "duplicate item: remove or clarify")
        seen.add(fp)
        if kind == "file":
            filename = label_key(Path(item[kind]).name)
            require(filename not in files, "same filename in two items; clarify versions")
            files.add(filename)
    return dict(data, targets=dest)


def revision(plan, files):
    """Stable comparison of normalized inputs, including the bytes of every local file."""
    content = {k: v for k, v in plan.items() if k != "preview_revision"}
    return digest({"plan": content, "files": files})


def versions(plan):
    files = {str(i): version(v["file"]) for i, v in enumerate(plan["items"], 1) if "file" in v}
    if "preview_revision" in plan:
        require(revision(plan, files) == plan["preview_revision"],
                "job or files changed since preview; verify the intended version before starting")
    return files


def batches(total, limit=10):
    return [list(range(i, min(total + 1, i + limit))) for i in range(1, total + 1, limit)]


def actions(plan, rows=None, blocked=()):
    """Index-only suggestions. They never replace the UI, consent or time checks."""
    items = plan["items"]
    dests = range(1, len(plan["targets"]) + 1)
    allowed = None if rows is None else {(r["dest"], r["item"]) for r in rows
                                         if r["state"] == "pending"}

    def eligible(d, i):
        return i not in blocked and (allowed is None or (d, i) in allowed)

    def add_direct(first, stop):
        if first >= stop:
            return
        for d in dests:
            folder = None
            for i in range(first, stop):
                if not eligible(d, i):
                    folder = None
                    continue
                obj = items[i-1]
                place = Path(obj["file"]).parent if "file" in obj else None
                if place is not None and place == folder:
                    out[-1]["items"].append(i)
                else:
                    out.append(dict(method="file" if place is not None else "text",
                                    targets=[d], items=[i]))
                folder = place

    out, start = [], 1
    for i, obj in enumerate(items, 1):
        if "share" in obj:
            add_direct(start, i)
            ids = [d for d in dests if eligible(d, i)]
            for n in range(0, len(ids), 10):
                out.append(dict(method="share", targets=ids[n:n+10], items=[i]))
            start = i + 1
    add_direct(start, len(items)+1)
    return out


def verify_selection(plan, item_ids, target_ids, observed):
    """Check the human-read action and exact ordered target identifiers, never authorize."""
    require(item_ids and target_ids, "empty selection")
    require(all(type(x) is int and 1 <= x <= len(plan["targets"]) for x in target_ids)
            and len(set(target_ids)) == len(target_ids), "invalid or repeated destination")
    require(all(type(x) is int and 1 <= x <= len(plan["items"]) for x in item_ids)
            and len(set(item_ids)) == len(item_ids), "invalid or repeated item")
    subset = [plan["items"][i - 1] for i in item_ids]
    if isinstance(observed, dict):
        exact(observed, ["targets", "items"])
        require(observed["items"] == subset, "observed text, file or source message differs")
        observed = observed["targets"]
    require(type(observed) is list and len(observed) == len(target_ids), "check every selected chat")
    require([plan["targets"][i - 1] for i in target_ids] == observed,
            "observed target and requested target differ")
    kinds = [part(v) for v in subset]
    if kinds == ["share"]:
        require(len(target_ids) <= 10, "split the native share into batches of at most ten")
    elif kinds == ["text"] or set(kinds) == {"file"}:
        require(len(target_ids) == 1, "direct submission must be to one chat")
        if kinds[0] == "file":
            require(len({Path(v["file"]).parent for v in subset}) == 1,
                    "choose files from one directory per dialog")
    else:
        raise ValueError("do not mix native shares, text and file actions")
    return kinds[0]
