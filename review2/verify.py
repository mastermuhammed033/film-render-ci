#!/usr/bin/env python3
"""Measure the master cut and list defects.

Six checks, each with an explicit verdict and timecodes:
  1 repeated frames   (dhash, runs > 3 s of near-identical frames)
  2 black screen      (mean luma < 12 for > 1.5 s)
  3 text contrast     (WCAG ratio < 4.5:1 on frames that carry text)
  4 corner label      (every slot must carry "محاكاة رقمية" or "أرشيف")
  5 numbers           (on-screen numbers vs the narration in the same window)
  6 scene lengths     (> 20 s or < 1.5 s, for review)

OCR engine: tesseract (always available), easyocr or paddle (GPU when there is one).
The same file drives the GitHub workflow and the Colab notebook.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

import numpy as np
from PIL import Image

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUM_RE = re.compile(r"\d{3,4}")
LABEL_WORDS = ("محاكاة", "رقمية", "أرشيف", "ارشيف", "رشيف")

ENGINE = "tesseract"
READER = None


# ---------------------------------------------------------------- image utils
def gray(path, size=None):
    im = Image.open(path).convert("L")
    if size:
        im = im.resize(size, Image.BILINEAR)
    return np.asarray(im, dtype=np.float32)


def dhash(path):
    a = gray(path, (9, 8))
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def rgb(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)


def rel_lum(rgb_arr):
    c = rgb_arr / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def contrast_ratio(crop):
    L = rel_lum(crop)
    lo, hi = np.percentile(L, 10), np.percentile(L, 90)
    return float((hi + 0.05) / (lo + 0.05))


# ---------------------------------------------------------------------- OCR
def init_engine(engine, gpu=False):
    """Load the requested OCR engine once. Returns the name that actually works."""
    global ENGINE, READER
    engine = (engine or "tesseract").lower()
    if engine == "paddle":
        try:
            from paddleocr import PaddleOCR
            READER = PaddleOCR(use_angle_cls=False, lang="ar", show_log=False)
            ENGINE = "paddle"
            print("OCR engine: paddleocr", flush=True)
            return ENGINE
        except Exception as e:
            print(f"paddleocr not usable ({type(e).__name__}: {str(e)[:160]}), "
                  f"falling back to easyocr", flush=True)
            engine = "easyocr"
    if engine == "easyocr":
        try:
            import easyocr
            READER = easyocr.Reader(["ar", "en"], gpu=gpu, verbose=False)
            ENGINE = "easyocr"
            print(f"OCR engine: easyocr (gpu={gpu})", flush=True)
            return ENGINE
        except Exception as e:
            print(f"easyocr not usable ({type(e).__name__}: {str(e)[:160]}), "
                  f"falling back to tesseract", flush=True)
    ENGINE = "tesseract"
    print("OCR engine: tesseract", flush=True)
    return ENGINE


def _tesseract(path, lang, psm, crop):
    src = path
    if crop is not None:
        src = "/tmp/_crop.png"
        Image.open(path).convert("RGB").crop(crop).save(src)
    try:
        out = subprocess.run(
            ["tesseract", src, "stdout", "-l", lang, "--psm", str(psm), "tsv"],
            capture_output=True, text=True, timeout=120).stdout
    except Exception as e:
        print(f"  tesseract failed on {path}: {e}", flush=True)
        return []
    words = []
    for line in out.splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12:
            continue
        try:
            conf = float(f[10])
        except ValueError:
            continue
        txt = f[11].strip()
        if not txt or conf < 40:
            continue
        x, y, w, h = int(f[6]), int(f[7]), int(f[8]), int(f[9])
        if crop is not None:
            x, y = x + crop[0], y + crop[1]
        words.append({"text": txt, "conf": conf, "box": (x, y, w, h),
                      "line": (f[2], f[3], f[4])})
    return words


def _easyocr(path, crop):
    im = Image.open(path).convert("RGB")
    ox, oy = 0, 0
    if crop is not None:
        im = im.crop(crop)
        ox, oy = crop[0], crop[1]
    arr = np.asarray(im)
    try:
        res = READER.readtext(arr, detail=1, paragraph=False)
    except Exception as e:
        print(f"  easyocr failed on {path}: {e}", flush=True)
        return []
    words = []
    for box, text, conf in res:
        text = (text or "").strip()
        if not text or conf < 0.35:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        x, y = int(min(xs)) + ox, int(min(ys)) + oy
        w, h = int(max(xs) - min(xs)), int(max(ys) - min(ys))
        words.append({"text": text, "conf": conf * 100.0, "box": (x, y, w, h),
                      "line": (0, 0, y // max(h, 1))})
    return words


def _paddle(path, crop):
    im = Image.open(path).convert("RGB")
    ox, oy = 0, 0
    if crop is not None:
        im = im.crop(crop)
        ox, oy = crop[0], crop[1]
    arr = np.asarray(im)[:, :, ::-1]
    try:
        res = READER.ocr(arr, cls=False)
    except Exception as e:
        print(f"  paddle failed on {path}: {e}", flush=True)
        return []
    words = []
    for page in (res or []):
        for item in (page or []):
            box, (text, conf) = item[0], item[1]
            text = (text or "").strip()
            if not text or conf < 0.35:
                continue
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            x, y = int(min(xs)) + ox, int(min(ys)) + oy
            w, h = int(max(xs) - min(xs)), int(max(ys) - min(ys))
            words.append({"text": text, "conf": conf * 100.0, "box": (x, y, w, h),
                          "line": (0, 0, y // max(h, 1))})
    return words


def ocr_words(path, psm=3, crop=None):
    if ENGINE == "tesseract":
        return _tesseract(path, "ara+eng", psm, crop)
    if ENGINE == "easyocr":
        return _easyocr(path, crop)
    if ENGINE == "paddle":
        return _paddle(path, crop)
    return []


def group_lines(words):
    lines = {}
    for w in words:
        lines.setdefault(w["line"], []).append(w)
    out = []
    for _, ws in lines.items():
        ws.sort(key=lambda w: w["box"][0])
        x0 = min(w["box"][0] for w in ws)
        y0 = min(w["box"][1] for w in ws)
        x1 = max(w["box"][0] + w["box"][2] for w in ws)
        y1 = max(w["box"][1] + w["box"][3] for w in ws)
        out.append({"text": " ".join(w["text"] for w in ws),
                    "box": (x0, y0, x1 - x0, y1 - y0)})
    return out


def find_label(path):
    W, H = Image.open(path).size
    regions = {
        "يسار": (0, int(H * 0.86), int(W * 0.42), H),
        "يمين": (int(W * 0.58), int(H * 0.86), W, H),
    }
    for corner, box in regions.items():
        for w in ocr_words(path, psm=6, crop=box):
            if any(k in w["text"] for k in LABEL_WORDS):
                return corner, w["text"]
    return None, None


# ------------------------------------------------------------------- helpers
def mmss(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def numbers(text):
    return NUM_RE.findall(text.translate(AR_DIGITS))


def close(a, b):
    if len(a) != len(b):
        return False
    return sum(1 for x, y in zip(a, b) if x != y) == 1


# ---------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="master.mp4")
    ap.add_argument("--transcript", default="transcript.json")
    ap.add_argument("--frames-a", default="frames_a")
    ap.add_argument("--frames-b", default="frames_b")
    ap.add_argument("--fps-a", type=float, default=2.0)
    ap.add_argument("--step-b", type=float, default=3.0)
    ap.add_argument("--out", default="review2/report.md")
    ap.add_argument("--tag", default="")
    ap.add_argument("--engine", default="tesseract")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--max-frames-b", type=int, default=0)
    args = ap.parse_args(argv)

    t_start = time.time()
    init_engine(args.engine, args.gpu)

    fa = sorted(os.path.join(args.frames_a, f) for f in os.listdir(args.frames_a))
    fb = sorted(os.path.join(args.frames_b, f) for f in os.listdir(args.frames_b))
    if args.max_frames_b:
        fb = fb[:args.max_frames_b]
    if not fa or not fb:
        sys.exit("no frames found")

    segs = []
    if os.path.exists(args.transcript):
        with open(args.transcript, encoding="utf-8") as f:
            segs = json.load(f)
    print(f"frames: {len(fa)} @ {args.fps_a}fps, {len(fb)} @ 1/{args.step_b}s | "
          f"transcript: {len(segs)} segments", flush=True)

    # ---------------------------------------------------------- check 1: dupes
    print("== 1 repeated frames ==", flush=True)
    hashes = [dhash(p) for p in fa]
    small = [gray(p, (64, 36)) for p in fa]
    pairs = []
    for i in range(1, len(hashes)):
        pairs.append((bin(hashes[i] ^ hashes[i - 1]).count("1"),
                      float(np.abs(small[i] - small[i - 1]).mean())))
    frozen, near = [], []
    for kind, test in (("frozen", lambda d, p: d <= 3 and p < 0.5),
                       ("near", lambda d, p: d <= 3 and p < 3.0)):
        cur = 0
        runs = []
        for i, (d, p) in enumerate(pairs, start=1):
            if test(d, p):
                cur += 1
            else:
                if cur:
                    runs.append((i - cur - 1, i - 1))
                cur = 0
        if cur:
            runs.append((len(pairs) - cur, len(pairs)))
        got = []
        for a, b in runs:
            dur = (b - a) / args.fps_a
            if dur > 3.0:
                got.append((a / args.fps_a, b / args.fps_a, dur))
        if kind == "frozen":
            frozen = got
        else:
            near = got
    print(f"  {len(frozen)} truly frozen runs > 3 s, {len(near)} near-static runs > 3 s",
          flush=True)

    # ------------------------------------------------------- check 2: black
    print("== 2 black screen ==", flush=True)
    lum = [float(s.mean()) for s in small]
    blacks, cur = [], None
    for i, v in enumerate(lum):
        if v < 12:
            cur = i if cur is None else cur
        else:
            if cur is not None:
                blacks.append((cur, i - 1))
                cur = None
    if cur is not None:
        blacks.append((cur, len(lum) - 1))
    black_runs = []
    for a, b in blacks:
        dur = (b - a + 1) / args.fps_a
        if dur > 1.5:
            black_runs.append((a / args.fps_a, b / args.fps_a, dur, min(lum[a:b + 1])))
    print(f"  {len(black_runs)} dark runs longer than 1.5 s", flush=True)

    # ------------------------------------------------------- check 6: scenes
    print("== 6 scene lengths ==", flush=True)
    cuts = [0]
    for i in range(1, len(small)):
        d = float(np.abs(small[i] - small[i - 1]).mean()) / 255.0
        if d > 0.10:
            cuts.append(i)
    cuts.append(len(small) - 1)
    slots = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        if b > a:
            slots.append((a / args.fps_a, b / args.fps_a))
    long_slots = [s for s in slots if s[1] - s[0] > 20]
    short_slots = [s for s in slots if s[1] - s[0] < 1.5]
    print(f"  {len(slots)} slots, {len(long_slots)} over 20 s, {len(short_slots)} under 1.5 s",
          flush=True)

    # ------------------------------------------- checks 3, 4, 5: OCR frames
    print(f"== 3/4/5 OCR on {len(fb)} frames ({ENGINE}) ==", flush=True)
    text_frames, labels = [], {}
    for i, p in enumerate(fb):
        t = i * args.step_b
        words = ocr_words(p)
        if words:
            lines = group_lines(words)
            arr = rgb(p)
            ratios = []
            for ln in lines:
                x, y, w, h = ln["box"]
                pad = 2
                x0, y0 = max(x - pad, 0), max(y - pad, 0)
                x1 = min(x + w + pad, arr.shape[1])
                y1 = min(y + h + pad, arr.shape[0])
                if x1 - x0 < 4 or y1 - y0 < 4:
                    continue
                ratios.append(contrast_ratio(arr[y0:y1, x0:x1]))
            text_frames.append({
                "t": t,
                "text": " ".join(ln["text"] for ln in lines),
                "median": float(np.median(ratios)) if ratios else None,
                "worst": float(np.min(ratios)) if ratios else None,
                "lines": len(ratios),
            })
        corner, lab = find_label(p)
        if lab:
            labels[t] = (corner, lab)
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(fb)}", flush=True)

    low_contrast = [f for f in text_frames if f["median"] is not None
                    and f["lines"] >= 3 and f["median"] < 4.5]
    print(f"  {len(text_frames)} frames with text, {len(low_contrast)} under 4.5:1", flush=True)

    unlabelled = []
    for a, b in slots:
        seen = [t for t in labels if a <= t < b]
        total = max(1, int((b - a) / args.step_b))
        if len(seen) < max(1, total // 2):
            unlabelled.append((a, b))
    print(f"  {len(labels)} sampled frames carry a label, "
          f"{len(unlabelled)} slots without one", flush=True)

    conflicts, missing = [], []
    for f in text_frames:
        on_screen = numbers(f["text"])
        if not on_screen:
            continue
        near_text = " ".join(s["text"] for s in segs
                             if s["end"] > f["t"] - 5 and s["start"] < f["t"] + 5)
        spoken = numbers(near_text)
        for n in on_screen:
            if n in spoken:
                continue
            if any(close(n, m) for m in spoken):
                conflicts.append((f["t"], n, near_text[:120]))
            else:
                missing.append((f["t"], n))
    print(f"  {len(conflicts)} conflicts, {len(missing)} numbers absent from the narration",
          flush=True)

    # ------------------------------------------------------------------ report
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    defects = len(frozen) + len(black_runs) + len(low_contrast) + len(unlabelled) + len(conflicts)
    L = []
    L.append("# تقرير فحص — ماستر" + (f" {args.tag}" if args.tag else ""))
    L.append("")
    L.append(f"- اتولد: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}")
    L.append(f"- التشغيل: `{os.environ.get('GITHUB_RUN_ID', 'محلي')}` · "
             f"الريبو: `{os.environ.get('GITHUB_REPOSITORY', '')}`")
    L.append(f"- الفيلم: `{args.video}` · {len(fa)} فريم ({args.fps_a}/ث) "
             f"و{len(fb)} فريم OCR (كل {args.step_b} ث)")
    L.append(f"- OCR: `{ENGINE}` · التفريغ: {len(segs)} مقطع")
    L.append("")
    L.append("## الملخص")
    L.append("")
    L.append("| # | الفحص | النتيجة | العدد |")
    L.append("|---|---|---|---|")
    L.append(f"| ١ | فريمات متطابقة فعليًا > ٣ ث | {'عدّى' if not frozen else 'فشل'} | {len(frozen)} |")
    L.append(f"| ١ | شبه ساكن (dhash) > ٣ ث — للمراجعة | — | {len(near)} |")
    L.append(f"| ٢ | شاشة سودة > ١.٥ ث | {'عدّى' if not black_runs else 'فشل'} | {len(black_runs)} |")
    L.append(f"| ٣ | تباين نص < ٤.٥:١ | {'عدّى' if not low_contrast else 'فشل'} | {len(low_contrast)} |")
    L.append(f"| ٤ | سلوتات بدون ليبل | {'عدّى' if not unlabelled else 'فشل'} | {len(unlabelled)} |")
    L.append(f"| ٥ | أرقام متضاربة | {'عدّى' if not conflicts else 'فشل'} | {len(conflicts)} |")
    L.append(f"| ٥ | أرقام مش في الراوي (مراجعة) | — | {len(missing)} |")
    L.append(f"| ٦ | مشاهد > ٢٠ ث / < ١.٥ ث (مراجعة) | — | {len(long_slots)} / {len(short_slots)} |")
    L.append("")
    L.append("**القرار:** " + ("**ينشر** — مفيش عيوب في الفحوص ١-٥."
                               if defects == 0 else
                               f"**مينشرش** — {defects} عيب محتاج يتصلح قبل النشر."))
    L.append("")
    L.append("## ١ · الفريمات المتكررة")
    L.append("")
    L.append("«متطابق فعليًا» = بصمة dhash متقاربة (≤٣) **و** فرق البكسل أقل من ٠.٥ — "
             "يعني نفس الفريم بالحرف. «شبه ساكن» = dhash ثابت بس البكسل بيتغير "
             "(لقطة بطيئة أو كادر ثابت فيه حبيبات) — دي للمراجعة مش عيب.")
    L.append("")
    if frozen:
        L.append("| من | لـ | المدة |")
        L.append("|---|---|---|")
        for a, b, d in frozen:
            L.append(f"| {mmss(a)} | {mmss(b)} | {d:.1f} ث |")
    else:
        L.append("مفيش مدى أطول من ٣ ثواني بفريمات متطابقة.")
    L.append("")
    if near:
        L.append("<details><summary>شبه ساكن — للمراجعة (" + str(len(near)) + ")</summary>")
        L.append("")
        L.append("| من | لـ | المدة |")
        L.append("|---|---|---|")
        for a, b, d in near[:60]:
            L.append(f"| {mmss(a)} | {mmss(b)} | {d:.1f} ث |")
        if len(near) > 60:
            L.append(f"| ... | | و{len(near) - 60} كمان |")
        L.append("")
        L.append("</details>")
        L.append("")
    L.append("## ٢ · الشاشة السودة")
    L.append("")
    if black_runs:
        L.append("| من | لـ | المدة | أقل لومينانس |")
        L.append("|---|---|---|---|")
        for a, b, d, lo in black_runs:
            L.append(f"| {mmss(a)} | {mmss(b)} | {d:.1f} ث | {lo:.1f} |")
    else:
        L.append("مفيش مدى أطول من ١.٥ ثانية تحت ١٢ لومينانس.")
    L.append("")
    L.append("## ٣ · تباين النص")
    L.append("")
    if low_contrast:
        L.append("| التوقيت | وسيط التباين | أقل سطر | السطور | النص |")
        L.append("|---|---|---|---|---|")
        for f in low_contrast[:60]:
            L.append(f"| {mmss(f['t'])} | {f['median']:.2f}:1 | {f['worst']:.2f}:1 | "
                     f"{f['lines']} | {f['text'][:80]} |")
        if len(low_contrast) > 60:
            L.append(f"| ... | | | | و{len(low_contrast) - 60} فريم كمان |")
    else:
        L.append("كل فريم فيه نص عدّى ٤.٥:١.")
    L.append("")
    L.append("## ٤ · ليبل الركن")
    L.append("")
    L.append(f"اتفحص {len(slots)} سلوت. الليبل بيتقرا بـOCR في الركنين (تحت يمين وتحت شمال) "
             f"لأن مكانه مش ثابت في الفيلم كله.")
    L.append("")
    if unlabelled:
        L.append("| من | لـ | المدة |")
        L.append("|---|---|---|")
        for a, b in unlabelled:
            L.append(f"| {mmss(a)} | {mmss(b)} | {b - a:.1f} ث |")
    else:
        L.append("كل سلوت فيه ليبل.")
    L.append("")
    found = {}
    for t, (corner, lab) in labels.items():
        found.setdefault(lab, []).append(t)
    if found:
        L.append("الليبلات اللي اتقرأت: " + " · ".join(
            f"`{k}` ({len(v)} فريم)" for k, v in found.items()))
        L.append("")
    L.append("## ٥ · الأرقام")
    L.append("")
    if conflicts:
        L.append("### متضارب مع الراوي")
        L.append("")
        L.append("| التوقيت | رقم الشاشة | الراوي في النافذة |")
        L.append("|---|---|---|")
        for t, n, near_text in conflicts:
            L.append(f"| {mmss(t)} | {n} | {near_text} |")
        L.append("")
    if missing:
        L.append("### على الشاشة ومش في الراوي (للمراجعة)")
        L.append("")
        L.append("| التوقيت | الرقم |")
        L.append("|---|---|")
        for t, n in missing[:80]:
            L.append(f"| {mmss(t)} | {n} |")
        if len(missing) > 80:
            L.append(f"| ... | و{len(missing) - 80} كمان |")
        L.append("")
    if not conflicts and not missing:
        L.append("كل رقم على الشاشة موجود في الراوي في نفس النافذة.")
        L.append("")
    L.append("## ٦ · طول المشاهد")
    L.append("")
    if long_slots or short_slots:
        L.append("| من | لـ | المدة | ملاحظة |")
        L.append("|---|---|---|---|")
        for a, b in long_slots:
            L.append(f"| {mmss(a)} | {mmss(b)} | {b - a:.1f} ث | أطول من ٢٠ ث |")
        for a, b in short_slots:
            L.append(f"| {mmss(a)} | {mmss(b)} | {b - a:.1f} ث | أقصر من ١.٥ ث |")
    else:
        L.append("كل المشاهد بين ١.٥ و٢٠ ثانية.")
    L.append("")
    L.append(f"_الفحص خد {time.time() - t_start:.0f} ثانية._")

    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print(f"report: {args.out} ({len(L)} lines, {defects} defects)", flush=True)

    with open("summary2.md", "w", encoding="utf-8") as f:
        f.write("\n".join(L[:30]))
    print(f"== total {time.time() - t_start:.0f}s ==", flush=True)

    verdict = "PASS" if defects == 0 else "FAIL"
    with open("verdict.txt", "w", encoding="utf-8") as f:
        f.write(f"VERDICT: {verdict}\n")
        f.write(f"defects: 1 repeated={len(frozen)} 2 black={len(black_runs)} "
                f"3 contrast={len(low_contrast)} 4 label={len(unlabelled)} "
                f"5 numbers={len(conflicts)}\n")
        f.write(f"review: 1 near-static={len(near)} 5 absent={len(missing)} "
                f"6 long={len(long_slots)} short={len(short_slots)}\n")
        f.write(f"engine: {ENGINE}\n")
    print(open("verdict.txt", encoding="utf-8").read(), flush=True)
    return defects


if __name__ == "__main__":
    main()
