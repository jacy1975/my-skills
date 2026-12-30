"""Prepare TWD price lines and compare them to a Traditional Chinese verbatim SRT."""
import argparse
import datetime as dt
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

HAN = "零一二三四五六七八九"
STAMP = r"(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def label(value, field):
    need(isinstance(value, str) and value.strip() and "\n" not in value, f"請填寫單行 {field}")
    return value.strip()


def number(n):
    """Taiwan Mandarin integers with the correct zero between groups."""
    need(type(n) is int and 0 <= n < 100_000_000, f"不支援的數字 {n!r}")
    if not n:
        return "零"

    def group(k, leading):
        out = ""
        gap = False
        for div, unit in ((1000, "千"), (100, "百"), (10, "十"), (1, "")):
            d, k = divmod(k, div)
            if d == 0:
                gap = bool(out)
                continue
            if gap:
                out += "零"
            if not (leading and not out and div == 10 and d == 1):
                out += HAN[d]
            out += unit
            gap = False
        return out

    big, small = divmod(n, 10000)
    return ((group(big, True) + "萬" if big else "")
            + ("零" if big and 0 < small < 1000 else "")
            + group(small, not big))


def depart(text):
    text = label(text, "date")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        d = dt.date.fromisoformat(text)
    else:
        need(re.fullmatch(r"\d{2}/\d{2}", text), f"date 須用 YYYY-MM-DD 或 MM/DD，收到 {text}")
        # A leap-year calendar validates month/day only. Do not assign a sales year.
        d = dt.date(2000, int(text[:2]), int(text[-2:]))
    return f"{d.month:02d}/{d.day:02d}", number(d.month) + "月" + number(d.day) + "號"


def norm(text):
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[\s|丨*、，,。.!！?？:：—「」『』()]", "", text)


def spoken(title):
    text = re.sub(r"\s*[|丨*｜＊]\s*", "，", title)
    return re.sub(r"(?<!\d)([1-9]\d{0,2})(日|天|晚)", lambda m: number(int(m[1])) + m[2], text)


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def compile_cards(doc):
    need(isinstance(doc, dict) and doc.get("currency") == "NT$", "僅處理明訂 NT$ 的整數團費")
    cards = doc.get("cards")
    need(isinstance(cards, list) and cards, "缺少 cards")
    fps = doc.get("fps")
    timed = any(isinstance(c, dict) and "frames" in c for c in cards)
    need(not timed or positive(fps), "指定 frames 時須提供正確 fps")
    need("duration" not in doc or positive(doc["duration"]), "duration 須為正秒數")
    result, ids, end = [], set(), 0
    for i, card in enumerate(cards, 1):
        need(isinstance(card, dict), f"第 {i} 張價卡格式錯誤")
        key = label(card.get("id"), "id")
        need(key not in ids, f"重複價卡 {key}，同團多日請合併到 rows")
        ids.add(key)
        title = label(card.get("name"), "name")
        read = label(card.get("spoken_name", spoken(title)), "spoken_name")
        need(norm(read) and norm(read) == norm(spoken(title)), f"{key} 口播名稱與完整團名不符")
        item = {"id": key, "name": title, "read": read, "rows": []}
        if timed:
            f = card.get("frames")
            need(isinstance(f, list) and len(f) == 2 and all(type(t) is int for t in f)
                 and end <= f[0] < f[1], f"{key} 價卡缺少畫格、順序顛倒或時間重疊")
            end = f[1]
            need("duration" not in doc or end <= doc["duration"] * fps + 1e-6, f"{key} 價卡超出片長")
            item["seconds"] = [f[0] / fps, f[1] / fps]
        rows = card.get("rows")
        need(isinstance(rows, list) and rows, f"{key} 沒有報價")
        seen = set()
        for row in rows:
            need(isinstance(row, dict), f"{key} 報價格式錯誤")
            try:
                md, say_date = depart(row.get("date"))
            except ValueError as exc:
                raise ValueError(f"{key} 出發日無效 {row.get('date')!r}，請核對年月日及格式") from exc
            date = row["date"].strip()
            need(md not in seen, f"{key} 有重複月日 {md}。不同年份、艙等或票別請另作明確區分")
            seen.add(md)
            price, suffix = row.get("price"), row.get("suffix")
            need(type(price) is int and 0 < price < 100_000_000, f"{key} {date} 團費須為正整數")
            need(suffix in ("", "起"), f"{key} {date} 每筆須明確指定 suffix 為「起」或空字串")
            words = say_date + "，" + number(price) + "元" + suffix
            display = md + "　NT$" + f"{price:,}{suffix}"
            item["rows"].append({"date": date, "display": display, "read": words})
        item["line"] = "，".join([read] + [r["read"] for r in item["rows"]]) + "。"
        result.append(item)
    return result


def srt(path):
    def seconds(t):
        h, m, s, ms = map(int, t)
        return h * 3600 + m * 60 + s + ms / 1000

    blocks = re.split(r"\n[ \t]*\n+", path.read_text("utf-8-sig").strip())
    result = []
    for idx, block in enumerate(blocks, 1):
        lines = block.splitlines()
        if lines and lines[0].strip().isdecimal():
            lines.pop(0)
        need(len(lines) >= 2, f"SRT 第 {idx} 段不完整")
        stamp = re.fullmatch(STAMP + r"\s*-->\s*" + STAMP, lines[0].strip())
        need(stamp, f"SRT 第 {idx} 段時間格式錯誤")
        a, b = seconds(stamp.groups()[:4]), seconds(stamp.groups()[4:])
        need(a < b and (not result or a >= result[-1][1]), f"SRT 第 {idx} 段倒序或重疊")
        result.append((a, b, norm("".join(lines[1:]))))
    return result


def verify(items, doc, cues):
    if "duration" in doc:
        need(cues[-1][1] <= doc["duration"] + .001, "字幕超出片長")
    cursor = 0
    transcript = "".join(t for a, b, t in cues)
    # Untimed catalogues still need full cues. Never match 元 as a prefix of 元起.
    boundaries = {0}
    total = 0
    for _, _, text in cues:
        total += len(text)
        boundaries.add(total)
    for index, card in enumerate(items):
        expected, key = norm(card["line"]), card["id"]
        if "seconds" in card:
            start, end = card["seconds"]
            tol = .5 / doc["fps"] + .001
            relevant = [(a, b, t) for a, b, t in cues if start <= (a+b)/2 < end]
            need(relevant, f"{key} 價卡期間找不到字幕")
            need(relevant[0][0] >= start - tol and relevant[-1][1] <= end + tol, f"{key} 報價字幕跨出價卡")
            actual = "".join(t for a, b, t in relevant)
            need(actual == expected, f"{key} 逐字稿不符\n應為 {expected}\n實為 {actual}")
        else:
            pos = transcript.find(expected, cursor)
            need(pos != -1, f"{key} 未依序找到完整口播 {expected}")
            need(pos in boundaries or pos == cursor, f"{key} 團名之前還有其他文字，請核對完整名稱與分句")
            cursor = pos + len(expected)
            following = index + 1 < len(items) and transcript.startswith(norm(items[index + 1]["line"]), cursor)
            if not following:
                need(not transcript.startswith("起", cursor), f"{key} 售價後多了「起」，請核對定價與起價")
                need(cursor in boundaries, f"{key} 報價後仍有其他文字，請獨立分句核對")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("catalog", type=Path)
    ap.add_argument("--srt", type=Path, help="核對繁中逐字稿，不代替回聽錄音")
    ap.add_argument("--json", action="store_true", help="以 JSON 輸出")
    args = ap.parse_args()
    doc = json.loads(args.catalog.read_text("utf-8-sig"))
    cards = compile_cards(doc)
    if args.srt:
        verify(cards, doc, srt(args.srt))
    meta = {k: str(doc[k]) for k in ("usage", "departure", "note") if k in doc}
    report = {**meta, "cards": cards, "count": len(cards),
              "fares": sum(len(c["rows"]) for c in cards), "srt_checked": bool(args.srt)}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for text in meta.values():
            print(text)
        for c in cards:
            print(f"\n{c['id']}　{c['name']}")
            for row in c["rows"]:
                print(row["display"])
            print(c["line"])
        print(f"\n共 {len(cards)} 團，{report['fares']} 筆。" + ("已核對 SRT 文字。" if args.srt else "尚未核對字幕。"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, OverflowError) as exc:
        print(f"請檢查團費資料　{exc}", file=sys.stderr)
        raise SystemExit(1)
