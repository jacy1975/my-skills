"""Read-only final checks for single-video, single-audio, fixed-rate local MP4s."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess
import sys


def need(ok, message):
    if not ok:
        raise ValueError(message)


def local(path):
    file = Path(path).resolve(strict=True)
    need(file.is_file(), f"需指定可讀取的檔案 {path}")
    return str(file)


def run(*cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    need(not result.returncode, (result.stderr or cmd[0])[-650:])
    return result


def probe(file, *args):
    return json.loads(run("ffprobe", "-v", "error", "-of", "json", *args, file).stdout)


def sound(stream, target, eps):
    seconds = float(stream["duration"])
    need(abs(seconds - target) <= eps, f"聲音長度 {seconds} 秒，預期 {target} 秒")
    need(abs(float(stream.get("start_time", 0))) <= eps, "音訊時間軸偏移")
    return {"codec": stream["codec_name"], "seconds": seconds, "channels": stream["channels"],
            "sample_rate": int(stream["sample_rate"])}


def movie(file, args, eps):
    data = probe(file, "-show_streams", "-show_data_hash", "sha256")["streams"]
    vids = [t for t in data if t["codec_type"] == "video"]
    auds = [t for t in data if t["codec_type"] == "audio"]
    need(len(vids) == len(auds) == 1, "此檢查適用於單影像及單音訊的成片")
    v = vids[0]
    need((v["width"], v["height"]) == (args.width, args.height),
         f"尺寸 {v['width']}×{v['height']}，預期 {args.width}×{args.height}")
    need(v.get("sample_aspect_ratio", "1:1") in ("1:1", "N/A"), "像素長寬比並非 1:1")
    turns = [float(v.get("tags", {}).get("rotate", 0))]
    turns.extend(float(s.get("rotation", 0)) for s in v.get("side_data_list", []))
    need(not any(turn % 360 for turn in turns), "包含旋轉標記，請核對實際顯示方向")
    need(abs(float(Fraction(v["avg_frame_rate"])) - args.fps) <= .0005, "幀率與預期不符")
    need(abs(float(v["duration"]) - args.seconds) <= eps, "影片長度與預期不符")
    expected = math.floor(args.fps * args.seconds + .5)
    pkts = probe(file, "-select_streams", "v:0", "-show_packets",
                 "-show_entries", "packet=pts_time,duration_time,data_hash",
                 "-show_data_hash", "sha256")["packets"]
    need(len(pkts) == expected, f"影像封包數 {len(pkts)}，預期 {expected}")
    if "nb_frames" in v:
        need(int(v["nb_frames"]) == expected, "畫格數與目標不符")
    need(all(p.get("data_hash") and "pts_time" in p for p in pkts), "影像缺少雜湊或顯示時間")
    times = sorted(float(p["pts_time"]) for p in pkts)
    for j, at in enumerate(times):
        need(abs(at - j / args.fps) < .001, f"第 {j} 格偏離固定幀率時間軸，請確認起點與掉格")
    props = ["codec_name", "profile", "pix_fmt", "width", "height", "sample_aspect_ratio",
             "color_primaries", "color_range", "color_transfer", "color_space", "extradata_hash"]
    signature = [{k: v.get(k) for k in props}, pkts]
    return signature, times, sound(auds[0], args.seconds, eps)


def check_beats(path, times, eps):
    rows = json.loads(Path(local(path)).read_text("utf-8-sig"))
    need(isinstance(rows, dict) and isinstance(rows.get("cues"), list) and rows["cues"], "缺少 cues")
    offsets = []
    last_frame, last_hit = -1, -1
    for item in rows["cues"]:
        need(isinstance(item, dict), "重拍項目格式錯誤")
        f, hit = item.get("frame"), item.get("transient")
        need(type(f) is int and last_frame < f < len(times), f"畫格號無效或重複 {f}")
        need(type(hit) in (int, float) and math.isfinite(hit) and hit >= 0 and hit > last_hit,
             f"第 {f} 格重拍秒數無效或非遞增")
        delta = times[f] - hit
        need(abs(delta) <= eps, f"第 {f} 格與指定重拍相差 {delta*1000:+.2f} ms，超過半格")
        offsets.append(abs(delta) * 1000)
        last_frame, last_hit = f, hit
    return {"provided_markers": len(offsets), "max_abs_ms": round(max(offsets), 4)}


def decode(file):
    log = run("ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info",
              "-xerror", "-i", file, "-map", "0:v:0", "-map", "0:a:0", "-af",
              "ebur128=peak=true:framelog=verbose", "-f", "null", "-").stderr.split("Summary:")[-1]
    integral = re.search(r"\bI:\s*([+-]?[\d.]+)\s+LUFS", log)
    peak = re.search(r"Peak:\s*([+-]?[\d.]+)\s+dBFS", log)
    need(integral and peak, "請確認音訊非全靜音，且 FFmpeg 可執行 ebur128")
    return {"integrated_lufs": float(integral[1]), "true_peak_dbtp": float(peak[1])}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("movie", type=Path)
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--fps", default="30")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--baseline", type=Path, help="與指定原版比較影像，不可指定成片本身")
    ap.add_argument("--beats", type=Path, help="已由剪輯者核對的畫格與重拍配對 JSON")
    ap.add_argument("--voice", type=Path, help="獨立乾聲，檢查軌長和聲道規格")
    ap.add_argument("--decode", action="store_true", help="完整解碼並測量響度")
    args = ap.parse_args()
    args.fps = float(Fraction(args.fps))
    need(math.isfinite(args.seconds) and args.seconds > 0 and args.fps > 0, "無效的秒數或幀率")
    eps = .5 / args.fps + .000002
    file = local(args.movie)
    sig, times, audio = movie(file, args, eps)
    out = {"video": sig[0], "frames": len(times), "fps": args.fps,
           "seconds": len(times) / args.fps, "audio": audio}
    if args.baseline:
        before = local(args.baseline)
        need(not Path(before).samefile(file), "基準須為另一個檔案")
        comparison, _, _ = movie(before, args, eps)
        need(sig == comparison, "影像封包、顯示時間或格式資訊有變，無法宣稱沿用原影像")
        out["same_video_as_baseline"] = True
    if args.beats:
        out["timing"] = check_beats(args.beats, times, eps)
    if args.voice:
        stems = probe(local(args.voice), "-show_streams")["streams"]
        need(len(stems) == 1 and stems[0]["codec_type"] == "audio", "乾聲應為獨立單音軌檔案")
        out["voice_file"] = sound(stems[0], args.seconds, eps)
    if args.decode:
        out["decoded"] = decode(file)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, ZeroDivisionError, OverflowError, TypeError) as exc:
        print(f"請檢查成片與輸入資料　{exc}", file=sys.stderr)
        raise SystemExit(1)
