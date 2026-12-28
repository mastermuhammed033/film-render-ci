#!/usr/bin/env python3
"""
measure.py — قياس المونتاج من ملفات فيديو محلية. مفيش أي شبكة، مفيش أي تقدير من الذاكرة.

الاستخدام:
    python3 measure.py /path/to/video.mp4
    python3 measure.py /path/to/folder --out-dir /path/to/out
    python3 measure.py a.mp4 b.mp4 --out-dir out --fps-ocr 3 --jobs 2

المخرج:
    لكل فيديو:  <out-dir>/<اسم الفيديو>.measure.json
    ملخص الكل:  <out-dir>/summary.json   و  <out-dir>/summary.csv
    وفي الآخر جدول مختصر على الشاشة.

بيحتاج: ffmpeg + ffprobe (على الـPATH) و tesseract مع لغات eng و ara.
لو tesseract مش موجود، باقي المقاييس بتشتغل والنص بيطلع "available": false.
لو لغة ara مش متسطبة، السكربت بيقع لوحده على eng.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
TESS = shutil.which("tesseract")
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi", ".ts", ".mpg", ".mpeg"}

# لغات tesseract المتاحة عندنا
_TESS_LANGS = None


def tess_langs():
    global _TESS_LANGS
    if _TESS_LANGS is not None:
        return _TESS_LANGS
    langs = []
    try:
        out = subprocess.run([TESS, "--list-langs"], capture_output=True, text=True).stdout
        langs = [l.strip() for l in out.splitlines()[1:] if l.strip()]
    except Exception:
        pass
    _TESS_LANGS = langs
    return langs


def tess_lang_arg():
    have = tess_langs()
    if "eng" in have and "ara" in have:
        return "eng+ara"
    if "ara" in have:
        return "ara"
    if "eng" in have:
        return "eng"
    return None


def run(cmd, timeout=None):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return (p.stdout or "") + (p.stderr or "")


def probe(path):
    out = run([FFPROBE, "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", path])
    try:
        d = json.loads(out[out.index("{"):])
    except Exception:
        return {"duration": 0.0, "fps": 0.0, "w": 0, "h": 0, "has_audio": False}
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    fps = 0.0
    try:
        num, den = v.get("avg_frame_rate", "0/1").split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except Exception:
        pass
    dur = 0.0
    try:
        dur = float(d.get("format", {}).get("duration") or v.get("duration") or 0.0)
    except Exception:
        pass
    return {"duration": dur, "fps": fps, "w": v.get("width", 0), "h": v.get("height", 0),
            "has_audio": a is not None}


def scene_cuts(path, thr=0.3):
    out = run([FFMPEG, "-nostdin", "-hide_banner", "-i", path, "-an",
               "-vf", "scale=480:-2,select='gt(scene,%s)',metadata=print:file=-" % thr,
               "-f", "null", "-"])
    times, scores, cur = [], [], None
    for line in out.splitlines():
        m = re.match(r"frame:\d+\s+pts:\d+\s+pts_time:([0-9.]+)", line)
        if m:
            cur = float(m.group(1))
            times.append(cur)
        m2 = re.match(r"lavfi\.scene_score=([0-9.]+)", line)
        if m2:
            scores.append(float(m2.group(1)))
    return times, scores


def freeze(path):
    out = run([FFMPEG, "-nostdin", "-hide_banner", "-i", path, "-an",
               "-vf", "freezedetect=n=-55dB:d=0.7", "-map", "0:v", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"freeze_start:\s*([0-9.]+)", out)]
    durs = [float(x) for x in re.findall(r"freeze_duration:\s*([0-9.]+)", out)]
    return starts, durs


def gray_share(path):
    out = run([FFMPEG, "-nostdin", "-hide_banner", "-i", path, "-an",
               "-vf", "fps=1,signalstats,metadata=print:file=-", "-f", "null", "-"])
    flags = []
    for line in out.splitlines():
        m = re.match(r"lavfi\.signalstats\.SATAVG=([0-9.]+)", line)
        if m:
            flags.append(1 if float(m.group(1)) < 8.0 else 0)
    return (sum(flags) / len(flags) if flags else 0.0), len(flags)


def audio_stats(path):
    out = run([FFMPEG, "-nostdin", "-hide_banner", "-i", path, "-vn",
               "-af", "silencedetect=noise=-35dB:d=1.0", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[0-9.]+)", out)]
    durs = [float(x) for x in re.findall(r"silence_duration:\s*([0-9.]+)", out)]
    out2 = run([FFMPEG, "-nostdin", "-hide_banner", "-i", path, "-vn",
                "-af", "ebur128", "-f", "null", "-"])
    m = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", out2)
    lufs = float(m[-1]) if m else None
    return {"silence_count": len(starts),
            "silence_total_s": round(sum(durs), 2),
            "silence_gaps_s": [[round(s, 1), round(d, 1)] for s, d in zip(starts, durs)][:60],
            "lufs": lufs}


def ocr_frames(path, step, tmp):
    fdir = os.path.join(tmp, "frames")
    os.makedirs(fdir, exist_ok=True)
    run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", path, "-an",
         "-vf", "fps=1/%d,scale=1280:-2" % step, "-q:v", "3",
         os.path.join(fdir, "%05d.jpg")])
    return [os.path.join(fdir, f) for f in sorted(os.listdir(fdir))]


def ocr_one(args):
    fpath, lang = args
    if not TESS or not lang:
        return 0
    try:
        p = subprocess.run([TESS, fpath, "-", "-l", lang, "--psm", "3"],
                           capture_output=True, text=True, timeout=60)
    except Exception:
        return 0
    toks = [t for t in re.split(r"\s+", p.stdout)
            if len(t.strip(".,:;'\"()[]-|/0123456789")) >= 2]
    return len(toks)


def text_stats(frames, step, min_words=3, jobs=8):
    if not frames or not TESS:
        return {"available": False}
    lang = tess_lang_arg()
    if not lang:
        return {"available": False}
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        counts = list(ex.map(ocr_one, [(f, lang) for f in frames]))
    present = [1 if c >= min_words else 0 for c in counts]
    runs, cur = [], 0
    for v in present:
        if v:
            cur += 1
        elif cur:
            runs.append(cur * step)
            cur = 0
    if cur:
        runs.append(cur * step)
    first = present[: max(1, int(30 / step))]
    return {"available": True, "samples": len(present), "sampled_every_s": step,
            "cover_pct": round(100.0 * sum(present) / len(present), 1),
            "runs_count": len(runs),
            "run_median_s": round(sorted(runs)[len(runs) // 2], 1) if runs else 0.0,
            "run_max_s": max(runs) if runs else 0.0,
            "first30_cover_pct": round(100.0 * sum(first) / len(first), 1) if first else 0.0,
            "first30_first_text_s": (present.index(1) * step) if 1 in first else None}


def measure(path, step=3, jobs=8):
    meta = probe(path)
    dur = meta["duration"] or 0.0
    cuts, _ = scene_cuts(path)
    _, durs = freeze(path)
    gshare, gsamples = gray_share(path)

    cut_list = [0.0] + [c for c in cuts if 0.5 < c < dur]
    asl = (dur / len(cut_list)) if cut_list else dur
    first30 = [c for c in cut_list if c <= 30]
    with tempfile.TemporaryDirectory() as tmp:
        frames = ocr_frames(path, step, tmp)
        tstats = text_stats(frames, step, jobs=jobs)

    res = {
        "file": os.path.basename(path),
        "path": os.path.abspath(path),
        "duration_s": round(dur, 1),
        "fps": round(meta["fps"], 2),
        "resolution": "%dx%d" % (meta["w"], meta["h"]),
        "has_audio": meta["has_audio"],
        "shots": len(cut_list),
        "asl_s": round(asl, 2),
        "cuts_per_min": round(len(cut_list) / dur * 60.0, 2) if dur else 0.0,
        "first30_cuts": len(first30),
        "first30_asl_s": round(30.0 / max(1, len(first30)), 2),
        "cut_times_first60_s": [round(c, 1) for c in cut_list if c <= 60],
        "static_pct": round(100.0 * sum(durs) / dur, 1) if dur else 0.0,
        "static_segments": len(durs),
        "static_segments_over1_5s": sum(1 for d in durs if d >= 1.5),
        "gray_pct": round(100.0 * gshare, 1),
        "gray_samples": gsamples,
        "text": tstats,
        "audio": audio_stats(path) if meta["has_audio"] else {"available": False},
    }
    return res


def collect(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for f in sorted(files):
                    if os.path.splitext(f)[1].lower() in VIDEO_EXT:
                        out.append(os.path.join(root, f))
        elif os.path.isfile(p) and os.path.splitext(p)[1].lower() in VIDEO_EXT:
            out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+", help="ملف فيديو أو مجلد (أو أكتر)")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--fps-ocr", type=int, default=3, help="كل كام ثانية يتاخد فريم للـOCR (افتراضي 3)")
    ap.add_argument("--jobs", type=int, default=8, help="توازي الـOCR")
    a = ap.parse_args()

    files = collect(a.paths)
    if not files:
        print("مفيش فيديو في المسارات دي", file=sys.stderr)
        sys.exit(2)
    out_dir = a.out_dir or (os.path.dirname(os.path.abspath(files[0])) or ".")
    os.makedirs(out_dir, exist_ok=True)

    results = []
    for i, f in enumerate(files, 1):
        print("[%d/%d] %s" % (i, len(files), os.path.basename(f)), flush=True)
        try:
            r = measure(f, step=a.fps_ocr, jobs=a.jobs)
        except Exception as e:
            r = {"file": os.path.basename(f), "path": os.path.abspath(f), "error": str(e)}
        results.append(r)
        per = os.path.join(out_dir, os.path.splitext(os.path.basename(f))[0] + ".measure.json")
        json.dump(r, open(per, "w"), ensure_ascii=False, indent=1)
        print("      asl=%ss cuts/min=%s text=%s%% static=%s%%" % (
            r.get("asl_s"), r.get("cuts_per_min"),
            (r.get("text") or {}).get("cover_pct"), r.get("static_pct")), flush=True)

    json.dump(results, open(os.path.join(out_dir, "summary.json"), "w"),
              ensure_ascii=False, indent=1)
    cols = ["file", "duration_s", "shots", "asl_s", "cuts_per_min", "first30_cuts",
            "first30_asl_s", "static_pct", "gray_pct"]
    with open(os.path.join(out_dir, "summary.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols + ["text_cover_pct", "text_run_median_s", "silence_total_s", "lufs"])
        for r in results:
            t = r.get("text") or {}
            au = r.get("audio") or {}
            w.writerow([r.get(c) for c in cols] + [t.get("cover_pct"), t.get("run_median_s"),
                                                   au.get("silence_total_s"), au.get("lufs")])
    print("\nتم. الملفات في:", out_dir)
    print("  summary.json / summary.csv + ملف .measure.json لكل فيديو")


if __name__ == "__main__":
    main()
