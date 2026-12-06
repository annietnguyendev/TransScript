"""
extract.py - step 2: turn the video into source subtitles. Used by anysub.py (you don't run this file).

  OCR      read the burned-in Chinese subs -> _Work/<Show> EPNN ZH ocr.srt
           (Apple Vision on a Mac, RapidOCR on Windows/Linux, 4 frames a second ("ocr_fps"), bottom + top of the picture)
  Whisper  transcript of the spoken audio with word timing -> <Show> EPNN JA (whisper).srt
           (mlx-whisper on a Mac, faster-whisper elsewhere; any language, "auto" detects it)
  has_subs quick check: does a video have burned-in Chinese subs?
"""
import difflib, json, os, re, subprocess, sys, tempfile
from pathlib import Path

# =========================== OCR ===========================
FPS = 4                # frames read per second ("ocr_fps" in the profile); 4 catches short lines
CROP = "crop=iw*0.76:ih*0.13:iw*0.12:ih*0.85"   # default area; see AREA below


# End credits: the Chinese subs move to the TOP of the frame and the credits roll at the bottom.
TOP_CROP = "crop=iw*0.76:ih*0.09:iw*0.12:0"
TOP_MIN_SEC = 2.0      # top text must last this long in total to count
TOP_MIN_LINES = 3      # ...and change at least this often: real subs change, a sign/caption/website stays the same
TOP_HOLD = 10.0        # ignore bottom text (credits) up to this long after the last top sub


# Per-show overrides from _Work/<Show> profile.json (set by load_profile()):
#   "ocr_area":        [top, bottom, left, right]  where to read, as parts of the picture
#   "ocr_text_height": [min, max]  keep only text this tall (part of picture height); skips big
#                      Japanese captions and small background logos. null = keep everything.
#   "ocr_min_width":   skip text narrower than this (part of picture width), e.g. logos
#   "ocr_lang":        ["zh-Hant"] for Traditional Chinese, ["zh-Hans"] for Simplified
#   "ocr_top":         false = don't look for subs at the top during end credits
#   "ocr_ignore":      regex of background words to cut out (logos, sponsor walls)
AREA = (0.85, 0.98, 0.12, 0.88)
TEXT_H = None
MIN_W = 0.0
LANGS = ["zh-Hans"]
USE_TOP = True
IGNORE = ""     # "ocr_ignore": regex of background words to cut out, e.g. a sponsor wall
MIN_HAN = 3     # with ocr_text_height set: skip bits with fewer Chinese characters than this


def crop_of(area):
    t, b, l, r = area
    return f"crop=iw*{r - l:.4f}:ih*{b - t:.4f}:iw*{l:.4f}:ih*{t:.4f}"


def keep_box(h, w):
    """h, w = text box size as parts of the CROPPED image. True if it looks like a subtitle."""
    if not TEXT_H:
        return True
    h *= AREA[1] - AREA[0]
    w *= AREA[3] - AREA[2]
    return TEXT_H[0] <= h <= TEXT_H[1] and w >= MIN_W


def png_size(png):
    with open(png, "rb") as f:
        head = f.read(24)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def ts(sec):
    ms = int(round(sec * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


_RAPID = None


def rapid():
    """Second reader (RapidOCR) for frames Apple's reader finds empty. Optional."""
    global _RAPID
    if _RAPID is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _RAPID = RapidOCR()
        except ImportError:
            print("    tip: pip install rapidocr_onnxruntime  (catches lines Apple's OCR misses)")
            _RAPID = False
    return _RAPID


def clean(t):
    t = re.sub(r"\s+", "", t)
    if re.search(PROMO, t):
        return ""
    if IGNORE:
        t = re.sub(IGNORE, "", t, flags=re.I)
    if TEXT_H and len(re.findall(r"[一-鿿]", t)) < MIN_HAN:
        return ""
    return t if re.search(r"[一-鿿]", t) else ""


_APPLE = None


def apple():
    """Apple Vision OCR (macOS only). False on Windows/Linux."""
    global _APPLE
    if _APPLE is None:
        try:
            from ocrmac import ocrmac
            _APPLE = ocrmac
        except ImportError:
            _APPLE = False
    return _APPLE


def han(t):
    return len(re.findall(r"[一-鿿]", t or ""))


def read_line(png):
    """Chinese text in one cropped frame. Apple's reader first; RapidOCR too when Apple finds little,
    and the reading with more Chinese characters wins."""
    t = ""
    if apple():
        res = apple().OCR(str(png), language_preference=LANGS).recognize()
        res = [r for r in res if r[1] > 0.4 and keep_box(r[2][3], r[2][2])]
        res.sort(key=lambda r: r[2][0])
        t = clean("".join(r[0] for r in res))
    if han(t) < 2 and rapid():
        out, _ = rapid()(str(png))
        W, H = png_size(png)

        def ok(box):
            ys, xs = [p[1] for p in box], [p[0] for p in box]
            return keep_box((max(ys) - min(ys)) / H, (max(xs) - min(xs)) / W)
        out = sorted(out or [], key=lambda r: min(p[0] for p in r[0]))
        t2 = clean("".join(str(r[1]) for r in out if float(r[2]) > 0.6 and ok(r[0])))   # score can come back as text
        if han(t2) > han(t):
            t = t2
    return t


# Small subtitle strips are enlarged 2x before reading (sharper characters, fewer misses).
UPSCALE = "scale=w=-2:h='if(lt(ih,160),ih*2,ih)':flags=lanczos"


def frames(video, crop, d):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video),
                    "-vf", f"fps={FPS},{crop},{UPSCALE}", f"{d}/%06d.png"], check=True)
    return sorted(Path(d).glob("*.png"))


PROMO = r"微博|更多作品|更多作晶|字幕组|转载"   # uploader ads, not dialogue
WATERMARK_SHARE = 0.15  # text seen in this share of all frames = channel watermark, not a sub


def drop_watermark(lines, where):
    """Blank out text that never changes (an uploader's logo/watermark)."""
    from collections import Counter
    seen = [t for t in lines if t]
    if not seen:
        return lines
    common, n = Counter(seen).most_common(1)[0]
    if n < WATERMARK_SHARE * len(lines):
        return lines
    print(f"    ignoring {where} watermark: {common}")
    out = []
    for t in lines:
        if t and (common in t or difflib.SequenceMatcher(None, t, common).ratio() > 0.6):
            t = t.replace(common, "")
            if len(t) < 2 or difflib.SequenceMatcher(None, t, common).ratio() > 0.6:
                t = ""
        out.append(t)
    return out


def top_regions(top):
    """Times where subs sit at the top (end credits). Returns [(start, end)] in seconds."""
    hits = [i / FPS for i, t in enumerate(top) if len(t) >= 3]
    runs = []
    for t in hits:
        if runs and t - runs[-1][1] <= TOP_HOLD:
            runs[-1][1] = t
        else:
            runs.append([t, t])
    keep = []
    for a, b in runs:
        n = sum(1 for t in hits if a <= t <= b)
        lines, prev = 0, ""
        for i in range(int(a * FPS), int(b * FPS) + 1):
            cur = top[i] if len(top[i]) >= 3 else ""
            if cur and (not prev or difflib.SequenceMatcher(None, cur, prev).ratio() < 0.6):
                lines += 1
            if cur:
                prev = cur
        if n / FPS >= TOP_MIN_SEC and lines >= TOP_MIN_LINES:
            keep.append((a, b + TOP_HOLD))
    return keep


# Speed: a frame that looks the same as the last one read keeps its text (no OCR). A subtitle stays on
# screen for 1-4 s = 4-16 frames, so most frames are skipped. Every READ_EVERY frames one is read anyway.
SAME_PIXELS = 0.004   # frames differ when more than this share of (small, grey) pixels changed
READ_EVERY = 8        # = 2 seconds at 4 frames per second


def _thumb(png):
    try:
        from PIL import Image
    except ImportError:
        return None
    im = Image.open(png).convert("L")
    w, h = im.size
    return im.resize((160, max(8, h * 160 // max(w, 1))))


def _same(a, b):
    if a is None or b is None or a.size != b.size:
        return False
    from PIL import ImageChops
    hist = ImageChops.difference(a, b).histogram()
    return sum(hist[40:]) <= SAME_PIXELS * a.size[0] * a.size[1]


def read_all(files, where):
    """OCR every frame that changed; unchanged frames copy the text of the last one read."""
    out, last, since, skipped = [], None, 0, 0
    for i, f in enumerate(files):
        if i and i % 600 == 0:
            print(f"    {where} {i}/{len(files)}")
        th = _thumb(f)
        if out and since < READ_EVERY and _same(th, last):
            out.append(out[-1]); since += 1; skipped += 1
            continue
        out.append(read_line(f)); last, since = th, 0
    if files:
        print(f"    {where}: read {len(files) - skipped} of {len(files)} frames ({skipped} unchanged, skipped)")
    return out


def ocr_cues(video):
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        bot_f = frames(video, crop_of(AREA), d1)
        top_f = frames(video, TOP_CROP, d2) if USE_TOP else []
        print(f"    checking {len(bot_f)} frames" + (" (bottom + top)..." if USE_TOP else "..."))
        bot = read_all(bot_f, "bottom")
        top = read_all(top_f, "top") if USE_TOP else [""] * len(bot)
    top = drop_watermark(top, "top")
    bot = drop_watermark(bot, "bottom")
    regions = top_regions(top)
    for a, b in regions:
        print(f"    subs at TOP from {ts(a)} to {ts(b)} (bottom text there = credits, ignored)")

    def pick(i):
        t = i / FPS
        if any(a <= t <= b for a, b in regions):
            return top[i] if i < len(top) and len(top[i]) >= 3 else ""   # credits roll at the bottom: ignore it
        return bot[i]

    cues, cur = [], None
    for i in range(len(bot)):
        t, txt = i / FPS, pick(i)
        same = cur and txt and difflib.SequenceMatcher(None, txt, cur[2]).ratio() > 0.7
        if same:
            cur[1] = t + 1 / FPS
            if len(txt) > len(cur[2]):
                cur[2] = txt
        else:
            if cur:
                cues.append(tuple(cur))
            cur = [t, t + 1 / FPS, txt] if txt else None
    if cur:
        cues.append(tuple(cur))
    return [c for c in cues if c[1] - c[0] >= 0.4]


def load_profile(prof):
    """Read the ocr_* settings from a show profile."""
    global AREA, TEXT_H, MIN_W, LANGS, USE_TOP, IGNORE, FPS
    AREA = tuple(prof.get("ocr_area") or AREA)
    FPS = prof.get("ocr_fps") or FPS
    TEXT_H = prof.get("ocr_text_height") or None
    MIN_W = prof.get("ocr_min_width") or 0.0
    LANGS = prof.get("ocr_lang") or LANGS
    USE_TOP = prof.get("ocr_top", True)
    IGNORE = prof.get("ocr_ignore") or ""


def has_subs(video, samples=30):
    """Quick check: does this video have burned-in Chinese subtitles?
    Reads `samples` single frames spread over the video (skips the first/last 5%).
    Yes = Chinese text in at least 20% of them AND at least 4 different lines
    (one fixed caption or logo is not subtitles). No OCR installed = None (can't tell)."""
    if not apple() and not rapid():
        print("    no OCR reader installed (Mac: pip install ocrmac) -> can't check for burned-in subs")
        return None
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip() or 0)
    if dur <= 0:
        return False
    hits = []
    with tempfile.TemporaryDirectory() as d:
        for k in range(samples):
            t = dur * (0.05 + 0.9 * k / max(samples - 1, 1))
            png = f"{d}/{k:03d}.png"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                            "-frames:v", "1", "-vf", crop_of(AREA), png])
            if Path(png).exists():
                txt = read_line(png)
                if len(re.findall(r"[一-鿿]", txt)) >= 2:
                    hits.append(txt)
    distinct = []
    for h in hits:
        if all(difflib.SequenceMatcher(None, h, x).ratio() < 0.7 for x in distinct):
            distinct.append(h)
    yes = len(hits) >= 0.2 * samples and len(distinct) >= 4
    print(f"    sub check: Chinese text in {len(hits)}/{samples} frames, {len(distinct)} different -> "
          + ("burned-in subs" if yes else "no burned-in subs"))
    return yes

def ocr(show, ep, redo=False):
    """Read the burned-in Chinese of one episode -> _Work/<Show> EPNN ZH ocr.srt.
    True when a usable file exists afterwards."""
    out, vid = show.zh_ocr(ep), show.raw(ep)
    if out.exists() and not redo:
        print(f"[SKIP] {out.name} already exists (add --force to redo)")
        return True
    if not vid.exists():
        print(f"[MISSING] {vid}"); return False
    prof = show.profile()
    load_profile(prof)
    if prof.get("ocr_area"):
        print(f"    reading area {AREA}, text height {TEXT_H}, languages {LANGS}")
    if not apple() and not rapid():
        print("[ERROR] No OCR found. Mac: pip install ocrmac. Windows/Linux: pip install rapidocr_onnxruntime")
        return False
    print(f"{show.tag(ep)}: OCR {vid.name}")
    cues = ocr_cues(vid)
    if not cues:
        print(f"[ERROR] {show.tag(ep)}: OCR read nothing")
        return False
    with open(out, "w", encoding="utf-8") as f:
        for i, (a, b, t) in enumerate(cues, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
    print(f"    wrote {len(cues)} lines -> {out.name}")
    return True


# =========================== Gap check ===========================
# Where someone is talking but no Chinese was read, look again: the whole picture, more often,
# both readers. Catches lines the strip missed, subs in an unusual place, and very short lines.
GAP_FPS = 6
GAP_MIN = 1.0          # speech shorter than this (seconds) is not checked
GAP_COVERED = 0.3      # speech counts as covered when this share of it has Chinese on screen
GAP_MAX_TOTAL = 1200   # re-read at most this many seconds per episode


def read_full(png):
    """Subtitle-like Chinese lines in a whole frame: [(text, y_middle)], y from 0 (top) to 1 (bottom)."""
    boxes = []                                    # (text, x, y_mid, h) as parts of the picture
    if apple():
        for text, conf, (x, y, w, h) in apple().OCR(str(png), language_preference=LANGS).recognize():
            if conf > 0.4:
                boxes.append((text, x, 1 - (y + h / 2), h))
    if rapid() and han("".join(b[0] for b in boxes)) < 2:
        W, H = png_size(png)
        out, _ = rapid()(str(png))
        for box, text, conf in out or []:
            if float(conf) > 0.6:
                ys, xs = [p[1] for p in box], [p[0] for p in box]
                boxes.append((text, min(xs) / W, (min(ys) + max(ys)) / 2 / H, (max(ys) - min(ys)) / H))
    lines = []                                    # group boxes on the same row, left to right
    for text, x, y, h in sorted(boxes, key=lambda b: (round(b[2], 2), b[1])):
        if TEXT_H and not (TEXT_H[0] <= h <= TEXT_H[1]):
            continue
        if lines and abs(lines[-1][1] - y) < 0.03:
            lines[-1][0] += text
        else:
            lines.append([text, y])
    return [(clean(t), y) for t, y in lines if han(clean(t)) >= 2]


def pick_line(found):
    """The subtitle among the text in a frame: (text, y). Lowest line in the bottom part, else a line at the top."""
    low = [(t, y) for t, y in found if y > 0.55]
    if low:
        return max(low, key=lambda r: r[1])
    top = [(t, y) for t, y in found if y < 0.2]
    return top[0] if top else ("", 0.0)


def speech_spans(show, ep):
    """[(start, end)] where someone is talking, from the Whisper transcript."""
    import anysub, translate
    spans = []
    for a, z, _, text in anysub.parse_srt(show.ja_srt(ep)):
        if z - a >= GAP_MIN and not translate.HALLUCINATIONS.search(text):
            spans.append((a, z))
    return spans


def coverage(spans, cues, pad=0.5):
    """Share of the speech time that has Chinese on screen."""
    total = sum(z - a for a, z in spans) or 1
    hit = 0.0
    for a, z in spans:
        hit += sum(max(0.0, min(z, c1 + pad) - max(a, c0 - pad)) for c0, c1, *_ in cues)
    return min(1.0, hit / total)


def fill_gaps(show, ep, force=False):
    """Re-read the Chinese wherever there is speech but no Chinese line. Adds what it finds to the
    ZH ocr.srt and prints how much of the speech has Chinese. Remembered in _Work/<tag> gaps.json."""
    import anysub
    zh, video, done = show.zh_ocr(ep), show.raw(ep), show.work_dir / f"{show.tag(ep)} gaps.json"
    if not zh.exists() or not show.ja_srt(ep).exists():
        return None
    if done.exists() and not force and done.stat().st_mtime >= zh.stat().st_mtime:
        info = json.loads(done.read_text(encoding="utf-8"))
        print(f"    OCR covers {info['after']:.0%} of the speech (checked before)")
        return info
    load_profile(show.profile())
    spans = speech_spans(show, ep)
    cues = [(a, z, t) for a, z, _, t in anysub.parse_srt(zh)]
    before = coverage(spans, cues)
    gaps = []
    for a, z in spans:
        if coverage([(a, z)], cues) < GAP_COVERED:
            if gaps and a - gaps[-1][1] <= 1.0:
                gaps[-1][1] = z
            else:
                gaps.append([a, z])
    budget, new = GAP_MAX_TOTAL, []
    if gaps and (apple() or rapid()):
        print(f"    OCR covers {before:.0%} of the speech; re-reading {len(gaps)} gaps (whole picture)...")
        for a, z in gaps:
            a, z = max(0.0, a - 0.5), z + 0.5
            if budget <= 0:
                break
            z = min(z, a + budget)
            budget -= z - a
            with tempfile.TemporaryDirectory() as d:
                subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{a:.2f}", "-t", f"{z - a:.2f}",
                                "-i", str(video), "-vf", f"fps={GAP_FPS},scale=w=-2:h='min(ih,1080)'",
                                f"{d}/%05d.png"], check=True)
                texts = [pick_line(read_full(f)) for f in sorted(Path(d).glob("*.png"))]
            cur = None
            for i, (txt, y) in enumerate(texts):
                t = a + i / GAP_FPS
                if cur and txt and difflib.SequenceMatcher(None, txt, cur[2]).ratio() > 0.7:
                    cur[1] = t + 1 / GAP_FPS
                    cur[3].append(y)
                    if len(txt) > len(cur[2]):
                        cur[2] = txt
                    continue
                if cur and cur[1] - cur[0] >= 0.4:
                    new.append((cur[0], cur[1], cur[2], sorted(cur[3])[len(cur[3]) // 2]))
                cur = [t, t + 1 / GAP_FPS, txt, [y]] if txt else None
            if cur and cur[1] - cur[0] >= 0.4:
                new.append((cur[0], cur[1], cur[2], sorted(cur[3])[len(cur[3]) // 2]))
    places = [(c[0], c[1], round(c[3], 3)) for c in new]       # where each found line sits (for the cover bar)
    new = [c[:3] for c in new]
    new = [c for c in new if not any(difflib.SequenceMatcher(None, c[2], o[2]).ratio() > 0.7
                                     and c[0] < o[1] + 1 and c[1] > o[0] - 1 for o in cues)]
    if new:
        allc = sorted(cues + new)
        with open(zh, "w", encoding="utf-8") as f:
            for i, (s0, s1, t) in enumerate(allc, 1):
                f.write(f"{i}\n{ts(s0)} --> {ts(s1)}\n{t}\n\n")
        cues = allc
    after = coverage(spans, cues)
    still = [(a, z) for a, z in spans if coverage([(a, z)], cues) < GAP_COVERED]
    print(f"    OCR covers {after:.0%} of the speech (was {before:.0%}); found {len(new)} more lines; "
          f"{len(still)} spoken stretches still have no Chinese (translated from the audio)")
    for a, z in still[:15]:
        print(f"      no Chinese at {ts(a)[:8]}")
    old = json.loads(done.read_text(encoding="utf-8")).get("places", []) if done.exists() else []
    places = [p for p in old if any(abs(p[0] - c[0]) < 0.3 for c in cues)] + \
             [p for p in places if any(abs(p[0] - c[0]) < 0.3 and abs(p[1] - c[1]) < 0.3 for c in new)]
    info = {"before": round(before, 3), "after": round(after, 3), "added": len(new),
            "still_empty": [ts(a)[:8] for a, z in still], "places": places}
    done.write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


# =========================== Whisper ===========================
def t(s):
    h, rem = divmod(int(s), 3600)
    m, sec = divmod(rem, 60)
    return f"{h:02}:{m:02}:{sec:02},{int(s % 1 * 1000):03}"


WHISPER = "turbo"   # set from the profile "whisper": turbo (fast) or large-v3 (a little more accurate, slower)


def WHISPER_SIZE():
    return (os.environ.get("SUBFILES_WHISPER") or os.environ.get("SUBDONE_WHISPER")
            or os.environ.get("BILIEN_WHISPER") or WHISPER or "turbo")


def transcribe(src, lang):
    """Mac: mlx-whisper. Windows/Linux: faster-whisper (uses an NVIDIA GPU if there is one).
    Returns (segments, language). Segments are dicts: start, end, text, words[start, end, word].
    lang "auto" or empty = let Whisper detect the language."""
    lang = None if lang in (None, "", "auto") else lang
    opts = dict(language=lang, task="transcribe", condition_on_previous_text=False,
                word_timestamps=True, hallucination_silence_threshold=2.0)
    try:
        import mlx_whisper
    except ImportError:
        mlx_whisper = None
    size = WHISPER_SIZE()
    if mlx_whisper:
        repo = {"turbo": "mlx-community/whisper-large-v3-turbo"}.get(size, f"mlx-community/whisper-{size}-mlx")
        print(f"    whisper model: {size}")
        r = mlx_whisper.transcribe(str(src), path_or_hf_repo=repo, **opts)
        return r["segments"], r.get("language") or lang
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("[ERROR] No Whisper found. Mac: pip install mlx-whisper. Windows/Linux: pip install faster-whisper")
    size = {"turbo": "large-v3-turbo"}.get(size, size)
    print(f"    whisper model: {size}")
    segs, info = WhisperModel(size, device="auto", compute_type="default").transcribe(str(src), **opts)
    return [{"start": s.start, "end": s.end, "text": s.text,
             "words": [{"start": w.start, "end": w.end, "word": w.word} for w in (s.words or [])]}
            for s in segs], (getattr(info, "language", None) or lang)


def whisper(show, ep, lang=None):
    """Transcript of one episode's audio. lang: ja, zh, ... or auto (default: the profile's audio_lang)."""
    global WHISPER
    WHISPER = show.profile().get("whisper") or "turbo"
    lang = lang or show.profile().get("audio_lang") or "auto"
    src, out, words_out = show.raw(ep), show.ja_srt(ep), show.ja_words(ep)
    if not src.exists():
        print(f"[ERROR] Video not found: {src}"); return
    show.make_dirs()
    import source
    if not source.has_audio(src):
        print(f"[WARN] {src.name} has no sound track. Nothing to transcribe."); return
    segments, found = transcribe(src, lang)
    if found:
        show.lang_file(ep).write_text(found, encoding="utf-8")
        if lang in (None, "", "auto"):
            print(f"    language detected: {found}")
    last = None; n = 0
    with open(out, "w", encoding="utf-8") as f:
        for s in segments:
            text = s["text"].strip()
            if not text or text == last:
                continue
            last = text; n += 1
            f.write(f"{n}\n{t(s['start'])} --> {t(s['end'])}\n{text}\n\n")
    words = [{"s": w["start"], "e": w["end"], "w": w["word"]}
             for s in segments for w in s.get("words", [])]
    with open(words_out, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    print("done:", n, "lines,", len(words), "words ->", out)
