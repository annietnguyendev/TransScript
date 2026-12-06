"""
anysub.py - TransScript: subtitles for any video, in any language (Vietnamese by default).
This is the only file you run. The other files hold its code:
  source.py (get the video), extract.py (OCR + Whisper), translate.py (timing, chatbot files, optional Qwen translate + check).

The 5 steps:
  1. GET        a Bilibili / YouTube / any yt-dlp link, a video file, or a folder of videos
  2. SUBTITLES  --mode both  : read the burned-in Chinese (OCR) + listen (Whisper) for names  [default]
                --mode audio : listen only
                ("both" switches to audio by itself when a video has no burned-in Chinese)
  3. PREPARE    timed .srt parts with the Chinese + what is said (+ the MyDramaList cast list, --cast)
                (--qwen: the local AI (Ollama) translates first, offline. Slower, not needed.)
  4. TRANSLATE  YOU upload the .srt parts to ChatGPT, Gemini or Claude (free) and save the replies
  5. FINISH     python3 anysub.py finish 1 --show X  -> puts the answers in and burns
                -> <Show> - Vietnamese Sub/<Show> EP01 (VI sub).mp4   (English Sub/ for en, ...)

Everything goes in ~/Subfiles (change with $SUBFILES_ROOT).

Full run:
  python3 anysub.py "https://www.bilibili.com/video/BV.../?p=3" --show "My Show"
  python3 anysub.py "https://www.youtube.com/watch?v=..." --show "My Show" --lang en
  python3 anysub.py ~/Desktop/"Screen Recording.mov" --show "My Clip" --mode audio
  python3 anysub.py ~/Movies/clips/ --show "My Clips" --lang en,vi
  python3 anysub.py --list todo.txt --show "My Show"    # one link or file per line (+ optional episode number)
  python3 anysub.py 2-10 --show "My Show"              # episodes already downloaded
  (--show can be left out for a link/file/folder: its title or name is used)

One step at a time (episodes: 5, 2-10, 1,3,7 or all):
  python3 anysub.py get "<link/file/folder>" --show X   download / import only
  python3 anysub.py detect 3 --show X                   burned-in Chinese subs or not?
  python3 anysub.py ocr 3 --show X                      read the Chinese        (--force: redo)
  python3 anysub.py whisper 3 --show X                  listen to the audio     (--force: redo)
  python3 anysub.py gaps 3 --show X                     look again where people talk but no Chinese was read
  python3 anysub.py translate 3 --show X --lang vi      Qwen translate + check, no burn (needs Ollama)
  python3 anysub.py fix 3 --show X --lang vi            apply the profile "fixes", re-burn if changed
  python3 anysub.py burn 3 --show X --lang vi           burn again (an edited .srt is picked up by itself)

Polish with a free chat AI (ChatGPT, Gemini, Claude) - the one step you do by hand:
  python3 anysub.py polish 3 --show X                   make the paste-ready pieces again
  python3 anysub.py finish 3 --show X                   put the answers in (only good lines) and burn

Options:
  --lang vi | en | en,vi | ...     subtitle language(s). Default: "lang" in the show profile, else vi
  --mode both | audio              step 2. Default: "mode" in the show profile, else both
                                   (--mode ocr = read the Chinese without checking first)
  --cast LINK                      MyDramaList link of the show: character names spelled right
  --qwen                           Qwen (Ollama) translates first on your computer (offline; slower)
  --no-check                       with --qwen: skip Qwen's check pass (faster)
  --skip-polish                    no chatbot step: burn Qwen's version straight away (uses Qwen)
  --force                          redo episodes that are already done
  --ep N                           episode number for one link/file (first number for a folder)
  --quality 480 | 720 | 1080       max download height (default 1080)
  --browser chrome | safari | firefox   use your browser login (Bilibili 1080p, members-only videos)
"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path

sys.modules.setdefault("anysub", sys.modules[__name__])   # source/extract/translate import this file as "anysub"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


# =====================================================================================
# 1. Folders, file names and show settings
#
#   <Show> - Chinese Sub (raw)/   <Show> EP01 (CN sub).mp4 or (raw).mp4   the video
#   <Show> - Subtitle Files/      <Show> EP01 VI.srt / VI.ass, EN.srt ..., JA (whisper).srt
#   <Show> - Vietnamese Sub/      <Show> EP01 (VI sub).mp4                finished video (one folder per language)
#   _Work/                        <Show> profile.json, OCR, word timing, logs, backups
# =====================================================================================
RAW_TAG, SUB_TAG = "Chinese Sub (raw)", "Subtitle Files"

def _system_lang():
    """Language of the computer's menus: 'vi' for Vietnamese, else 'en'. $SUBFILES_UI (vi/en) wins."""
    env = os.environ.get("SUBFILES_UI")
    if env:
        return "vi" if env.lower().startswith("vi") else "en"
    try:
        if sys.platform == "win32":
            import ctypes
            if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x2A:    # 0x2A = Vietnamese
                return "vi"
        elif sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True,
                                 text=True, timeout=5).stdout
            first = re.search(r'"?([A-Za-z-]+)"?', out.replace("(", ""))
            if first and first.group(1).lower().startswith("vi"):
                return "vi"
    except Exception:
        pass
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(k):
            return "vi" if os.environ[k].lower().startswith("vi") else "en"
    return "en"


UI = _system_lang()     # messages in Vietnamese when the computer is set to Vietnamese (--ui vi / en to choose)


def T(en, vi):
    """Pick the message for the computer's language."""
    return vi if UI == "vi" else en


LANGS = {"vi": "Vietnamese", "en": "English", "ja": "Japanese", "zh": "Chinese", "yue": "Cantonese",
         "ko": "Korean", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
         "pt": "Portuguese", "ru": "Russian", "th": "Thai", "id": "Indonesian", "tl": "Tagalog",
         "hi": "Hindi", "ar": "Arabic", "auto": "spoken"}

# New shows start with this profile (_Work/<Show> profile.json). Edit it per show.
DEFAULT_PROFILE = {
    "title": "",               # full show title, given to the translator
    "lang": "vi",              # subtitle language(s): "vi", "en", "en,vi", ...  (--lang wins)
    "mode": "both",            # "both": burned-in Chinese (OCR) + audio for names, audio if no Chinese found
                               # "audio": audio only. "ocr": always read the Chinese  (--mode wins)
    "check": True,             # second AI pass: checks every line against the source and fixes it
    "polish": True,            # stop before burning so you can polish with ChatGPT/Gemini/Claude, then 'finish'
    "translator": "chatbot",   # "chatbot": the chatbot in step 4 does all the translating (fastest, no Ollama)
                               # "qwen": Qwen translates on your computer first (same as --qwen)
    "whisper": "turbo",        # "turbo": fast; "large-v3": a little more accurate, much slower
    "timing": "audio",         # OCR path: "audio" = lines appear when people speak (Chinese helps the meaning)
                               #           "chinese" = lines follow the Chinese captions (old way)
    "cover_chinese": True,     # OCR path: navy bar over the Chinese whenever it is on screen
    "audio_lang": "auto",      # spoken language for Whisper: ja, zh, ko, en, ... or "auto" (Whisper detects it)
    "model": "qwen2.5:14b",    # Ollama model that translates
    "check_model": "",         # Ollama model for the check pass; "" = same as model (a different one catches more)
    "notes": [],               # extra translation rules, one string each
    "names": {},               # regex of what the audio says -> the name as it should be written
    "cast_link": "",           # MyDramaList show link (--cast): character names are read from its cast page
    "cast": [],                # the names read from that page (saved so the page is read only once)
    "safe_fixes": {},          # {"vi": [[regex, replacement], ...], "en": [...]} run on every line while translating
    "fixes": {},               # {"vi": {"wrong": "right"}, "en": {...}} text swaps before burning
    "box_padding": 0.15,       # box space around the text (part of font size); bigger hides more Chinese
    "ocr_area": None,          # where the Chinese is: [top, bottom, left, right]; None = bottom strip
    "ocr_text_height": None,   # [min, max] height of Chinese text (part of picture); None = keep all
    "ocr_min_width": 0.0,      # skip text narrower than this (logos)
    "ocr_lang": ["zh-Hans"],   # ["zh-Hant"] for Traditional Chinese
    "ocr_top": True,           # look for subs at the top during end credits
    "ocr_ignore": "",          # regex of background words to cut out, e.g. "株式会社|kuraray"
    "ocr_fps": 4,              # frames read per second; more = fewer missed short lines, slower
}

def root():
    """Folder for all videos and subtitles: $SUBFILES_ROOT, else ~/Subfiles
    (older names ~/SubDone and ~/BiliEN are still used if the folder has not been renamed)."""
    env = os.environ.get("SUBFILES_ROOT") or os.environ.get("SUBDONE_ROOT") or os.environ.get("BILIEN_ROOT")
    if env:
        r = Path(env).expanduser()
    else:
        r = Path.home() / "Subfiles"
        for old in ("SubDone", "BiliEN"):
            if not r.exists() and (Path.home() / old).exists():
                r = Path.home() / old
    r.mkdir(parents=True, exist_ok=True)
    return r


def work():
    w = root() / "_Work"
    w.mkdir(exist_ok=True)
    return w


def shows():
    suffix = f" - {RAW_TAG}"
    return sorted(p.name[:-len(suffix)] for p in root().iterdir() if p.is_dir() and p.name.endswith(suffix))


def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|]+', " ", name).strip()
    return re.sub(r"\s+", " ", name)


def per_lang(value, lang, empty):
    """Profile value that can be per language: {"vi": ..., "en": ...}.
    Old profiles have one plain value: it was written for English, so it only applies to "en"."""
    if isinstance(value, dict) and value and all(isinstance(v, (dict, list)) for v in value.values()):
        return value.get(lang, empty)
    if lang == "en" and value:
        return value
    return empty


class Show:
    def __init__(self, name):
        self.name = safe_name(name)
        if not self.name:
            sys.exit("[ERROR] Empty show name.")
        self.raw_dir = root() / f"{self.name} - {RAW_TAG}"
        self.sub_dir = root() / f"{self.name} - {SUB_TAG}"
        self.work_dir = work()

    def make_dirs(self):
        for d in (self.raw_dir, self.sub_dir, self.work_dir):
            d.mkdir(parents=True, exist_ok=True)

    def tag(self, ep):
        return f"{self.name} EP{int(ep):02d}"

    def raw(self, ep):
        """Input video. '<tag> (CN sub).mp4' (Bilibili) or '<tag> (raw).mp4' (anything else)."""
        cn = self.raw_dir / f"{self.tag(ep)} (CN sub).mp4"
        plain = self.raw_dir / f"{self.tag(ep)} (raw).mp4"
        return plain if plain.exists() and not cn.exists() else cn

    # step 2 (extract.py)
    def zh_ocr(self, ep):    return self.work_dir / f"{self.tag(ep)} ZH ocr.srt"
    def ja_srt(self, ep):    return self.sub_dir / f"{self.tag(ep)} JA (whisper).srt"   # audio transcript, any language
    def ja_words(self, ep):  return self.work_dir / f"{self.tag(ep)} JA whisper words.json"
    def lang_file(self, ep): return self.work_dir / f"{self.tag(ep)} lang.txt"        # language Whisper heard
    def mode_file(self, ep): return self.work_dir / f"{self.tag(ep)} mode.txt"        # "ocr" or "audio"

    def spoken_lang(self, ep):
        f = self.lang_file(ep)
        if f.exists() and f.read_text(encoding="utf-8").strip():
            return f.read_text(encoding="utf-8").strip()
        return self.profile().get("audio_lang") or "auto"

    # step 3-4 (translate.py, burn)
    def srt(self, ep, lang): return self.sub_dir / f"{self.tag(ep)} {lang.upper()}.srt"
    def ass(self, ep, lang): return self.sub_dir / f"{self.tag(ep)} {lang.upper()}.ass"

    def out_dir(self, lang):
        return root() / f"{self.name} - {LANGS.get(lang, lang.upper()) if lang in ('en', 'vi') else lang.upper()} Sub"

    def video(self, ep, lang):
        return self.out_dir(lang) / f"{self.tag(ep)} ({lang.upper()} sub).mp4"

    @property
    def style_ass(self):
        """Optional Aegisub style for this show: _Work/<Show> style.ass (used when it exists)."""
        return self.work_dir / f"{self.name} style.ass"

    def episodes(self):
        pat = re.compile(rf"^{re.escape(self.name)} EP(\d+) \((?:CN sub|raw)\)\.mp4$")
        if not self.raw_dir.exists():
            return []
        return sorted({int(m.group(1)) for p in self.raw_dir.iterdir() if (m := pat.match(p.name))})

    def parse_eps(self, spec):
        """'5', '2-10', '1,3,7' or 'all' (every downloaded episode)."""
        if spec == "all":
            return self.episodes()
        out = []
        for part in spec.split(","):
            if "-" in part:
                a, b = part.split("-")
                out += range(int(a), int(b) + 1)
            elif part.strip():
                if not part.strip().isdigit():
                    sys.exit(f"[ERROR] Not a link, file, folder or episode number: {spec!r}")
                out.append(int(part))
        return out

    @property
    def profile_path(self):
        return self.work_dir / f"{self.name} profile.json"

    def profile(self):
        p = self.profile_path
        if not p.exists():
            p.write_text(json.dumps(dict(DEFAULT_PROFILE, title=self.name), ensure_ascii=False, indent=2),
                         encoding="utf-8")
            print(f"[NEW] Created {p.name} in _Work. Edit it to add names and notes for this show.")
        saved = json.loads(p.read_text(encoding="utf-8"))
        prof = dict(DEFAULT_PROFILE)
        prof.update(saved)
        if "mode" not in saved and "audio_only" in saved:          # old profiles
            prof["mode"] = {True: "audio", False: "ocr"}.get(saved["audio_only"], "both")
        return prof


def pick_show(name=None):
    name = name or os.environ.get("SUBFILES_SHOW") or os.environ.get("SUBDONE_SHOW") or os.environ.get("BILIEN_SHOW")
    if name:
        return Show(name)
    have = shows()
    if len(have) == 1:
        return Show(have[0])
    if not have:
        sys.exit('[ERROR] No show yet. Add --show "Show Name".')
    sys.exit("[ERROR] More than one show in " + str(root()) + '. Add --show "Name". Shows: ' + ", ".join(have))


# =====================================================================================
# 2. Subtitle files (.srt / .ass)
# =====================================================================================
def to_sec(s):
    h, mi, rest = s.strip().split(":")
    sec, ms = rest.split(",")
    return int(h) * 3600 + int(mi) * 60 + int(sec) + int(ms) / 1000.0


def fmt(t):
    h, r = divmod(int(t), 3600)
    m, sec = divmod(r, 60)
    return f"{h:02}:{m:02}:{sec:02},{int(round(t % 1 * 1000)) % 1000:03}"


def parse_srt(path):
    cues = []
    if not path.exists():
        return cues
    for blk in path.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = blk.strip().split("\n")
        if len(lines) >= 3 and " --> " in lines[1]:
            a, z = lines[1].split(" --> ")
            try:
                cues.append((to_sec(a), to_sec(z), lines[1], " ".join(lines[2:])))
            except Exception:
                pass
    return cues


def video_size(video):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0",
         str(video)], text=True)
    w, h = out.strip().split(",")[:2]
    return int(w), int(h)


def pixel_aspect(video):
    """Pixel shape of the video (sample aspect ratio). 1.0 = square pixels.
    Many Bilibili uploads are 1440x1080 with 4:3 pixels, shown stretched to 16:9.
    Without a fix, burned text is stretched sideways by the same amount."""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=sample_aspect_ratio", "-of", "csv=p=0",
             str(video)], text=True).strip()
        n, d = out.split(":")
        sar = int(n) / int(d)
        return sar if 0.25 < sar < 4 else 1.0
    except Exception:
        return 1.0


def fix_pixel_aspect(ass_path, sar):
    """Set ScaleX on every style so text looks normal after the player stretches the video."""
    sx = round(100 / sar) if sar else 100
    lines = Path(ass_path).read_text(encoding="utf-8-sig").split("\n")
    for i, l in enumerate(lines):
        if l.startswith("Style:"):
            p = l.split(",")
            if len(p) > 11:
                p[11] = str(sx)          # ScaleX (ScaleY stays as is)
                lines[i] = ",".join(p)
    Path(ass_path).write_text("\n".join(lines), encoding="utf-8")


def fonts_opt(ass):
    """ffmpeg subtitles-filter option pointing at the nearest _Fonts folder above the .ass
    (normally <Subfiles>/_Fonts), so the font works without installing it."""
    import os
    ass = Path(ass).resolve()
    for d in ass.parents:
        if (d / "_Fonts").is_dir():
            return f":fontsdir='{os.path.relpath(d / '_Fonts', ass.parent)}'"
    return ""


def ass_time(sec):
    h, r = divmod(sec, 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def apply_style(ass_path, template):
    """Copy PlayRes + [V4+ Styles] from an Aegisub file onto ass_path. Text and timing are kept.
    Lines use the template's "Cover" style, else its first style."""
    tpl = Path(template).read_text(encoding="utf-8-sig").splitlines()
    cur = Path(ass_path).read_text(encoding="utf-8-sig").splitlines()

    def section(lines, name):
        out, on = [], False
        for l in lines:
            if l.strip().startswith("["):
                on = l.strip().lower() == name.lower()
                continue
            if on:
                out.append(l)
        return out

    styles = [l for l in section(tpl, "[V4+ Styles]") if l.strip()]
    names = [l.split(":", 1)[1].split(",")[0].strip() for l in styles if l.startswith("Style:")]
    if not names:
        print(f"  [WARN] no styles in {template}; style not changed"); return
    use = "Cover" if "Cover" in names else names[0]
    info = {l.split(":")[0]: l for l in section(tpl, "[Script Info]") if l.startswith(("PlayResX", "PlayResY"))}
    res, sec = [], None
    for l in cur:
        s = l.strip()
        if s.startswith("["):
            sec = s.lower()
            res.append(l)
            if sec == "[v4+ styles]":
                res += styles + [""]
            continue
        if sec == "[v4+ styles]":
            continue
        if sec == "[script info]" and l.split(":")[0] in info:
            l = info[l.split(":")[0]]
        if sec == "[events]" and l.startswith("Dialogue:"):
            p = l.split(",", 9)
            p[3] = use
            l = ",".join(p)
        res.append(l)
    Path(ass_path).write_text("\n".join(res) + "\n", encoding="utf-8")


FONT = "Source Serif 4"   # font files live in <Subfiles>/_Fonts (used when burning)
BOX_COLOUR = "&H004A2B1C"   # box colour #1C2B4A midnight navy (ASS writes colours as &H00BBGGRR)


def write_ass(lines, path, w, h, plain=False, template=None, box_pad=0.15, sar=1.0, covers=None, cover_area=None):
    """plain=True: outlined text, no black box (for videos with no burned-in subs). template: Aegisub .ass whose style is used instead.
    box_pad: black-box padding around the text, as a part of the font size (was 0.35)."""
    fs, mv, ml = int(h * 0.055), int(h * 0.035), int(w * 0.08)
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
        "SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + (f"Style: Cover,{FONT},{fs},&H00FFFFFF,&H000000FF,&H00000000,"
           f"&H80000000,1,0,0,0,100,100,0,0,1,{max(2, int(fs*0.08))},1,2,"
           f"{ml},{ml},{mv},1\n\n" if plain else
           f"Style: Cover,{FONT},{fs},&H00FFFFFF,&H000000FF,{BOX_COLOUR},"
           f"{BOX_COLOUR},1,0,0,0,100,100,0,0,3,{max(1, int(fs*box_pad))},0,2,"
           f"{ml},{ml},{mv},1\n\n")
        +
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, "
        "MarginR, MarginV, Effect, Text\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(head)
        for a, b, t in sorted(lines):
            t = t.replace("\n", " ").replace("{", "(").replace("}", ")")
            f.write(f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Cover,,"
                    f"0,0,0,,{t}\n")
        if covers and cover_area:              # bars under the text that hide the burned-in Chinese
            colour = "&H" + BOX_COLOUR[4:] + "&"
            by_area = {}                       # covers: (start, end) in cover_area, or (start, end, own area)
            for c in covers:
                by_area.setdefault(tuple(c[2]) if len(c) > 2 else tuple(cover_area), []).append(c[:2])
            for (top, bot, left, right), times in by_area.items():
                x, y, bw, bh = int(w * left), int(h * top), int(w * (right - left)), int(h * (bot - top))
                spans = []
                for a, b in sorted(times):
                    a, b = max(0.0, a - 0.1), b + 0.1
                    if spans and a <= spans[-1][1] + 0.3:
                        spans[-1][1] = max(spans[-1][1], b)
                    else:
                        spans.append([a, b])
                for a, b in spans:
                    f.write(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Cover,,0,0,0,,"
                            f"{{\\an7\\pos({x},{y})\\fscx100\\fscy100\\bord0\\shad0\\1c{colour}\\p1}}"
                            f"m 0 0 l {bw} 0 l {bw} {bh} l 0 {bh}{{\\p0}}\n")
    if template and Path(template).exists():
        apply_style(path, template)
    fix_pixel_aspect(path, sar)


def write_srt(path, cues):
    """cues: [(start_sec, end_sec, text)]"""
    Path(path).write_text("\n".join(f"{n}\n{fmt(a)} --> {fmt(z)}\n{t}\n" for n, (a, z, t) in enumerate(cues, 1)),
                          encoding="utf-8")


# =====================================================================================
# 3. Burn the subtitles onto the video (one function for every language)
# =====================================================================================
# Burn first, then widen squeezed video (non-square pixels, e.g. 1440x1080 shown as 16:9) to its real size,
# so every player shows the same picture. Normal square-pixel video is left exactly as it is.
SQUARE = "scale=trunc(iw*sar/2)*2:ih,setsar=1"
_HW = None


def hw_encoder():
    """True on a Mac with the fast hardware video encoder (VideoToolbox)."""
    global _HW
    if _HW is None:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        _HW = "h264_videotoolbox" in out
    return _HW


def burn(show, ep, lang):
    """<Show> EPNN <LANG>.ass + the raw video -> <Show> - <Language> Sub/<Show> EPNN (<LANG> sub).mp4"""
    raw, ass, out = show.raw(ep), show.ass(ep, lang), show.video(ep, lang)
    if not raw.exists():
        print(f"[MISSING] {raw}"); return False
    srt = show.srt(ep, lang)
    if srt.exists() and (not ass.exists() or srt.stat().st_mtime > ass.stat().st_mtime + 1):
        import translate                     # the .srt was edited (by hand or a chat AI): use it
        translate.rebuild_ass(show, ep, lang)
    if not ass.exists():
        print(f"[MISSING] {ass.name}. Translate first: python3 anysub.py translate {ep} --lang {lang}"); return False
    height = video_size(raw)[1]
    enc = (["-c:v", "h264_videotoolbox", "-b:v", "6000k" if height > 800 else "3500k", "-tag:v", "avc1"]
           if hw_encoder() else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".tmp.mp4")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-stats", "-i", str(raw),
           "-vf", f"subtitles='{ass.name}'{fonts_opt(ass)},{SQUARE}",   # run inside the subtitle folder: spaces in paths are safe
           *enc, "-c:a", "copy", "-movflags", "+faststart", str(tmp)]
    print(f"[BURN] {show.tag(ep)} {lang.upper()} ({'Mac hardware encoder' if hw_encoder() else 'software encoder'})")
    sys.stdout.flush()
    if subprocess.run(cmd, cwd=str(ass.parent)).returncode == 0:
        tmp.replace(out)
        print(f"[DONE] {out}")
        return True
    tmp.unlink(missing_ok=True)
    print(f"[FAIL] burn {show.tag(ep)} {lang.upper()}")
    return False


# =====================================================================================
# 4. The pipeline: get -> subtitles -> translate + check -> burn
# =====================================================================================
def ollama_up():
    import urllib.request
    try:
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3)
        return True
    except Exception:
        return False


def pick_mode(show, ep, wanted=None):
    """Step 2 path for this episode: 'ocr' (burned-in Chinese + audio for names) or 'audio'.
    wanted: --mode (both / audio / ocr), else the profile "mode". 'both' checks the video once
    for burned-in Chinese and remembers the answer in _Work/<Show> EPNN mode.txt."""
    wanted = wanted or show.profile().get("mode") or "both"
    if wanted in ("audio", "ocr"):
        return wanted
    f = show.mode_file(ep)
    if f.exists() and f.read_text(encoding="utf-8").strip() in ("ocr", "audio"):
        return f.read_text(encoding="utf-8").strip()
    if show.zh_ocr(ep).exists():
        mode = "ocr"
    else:
        import extract
        extract.load_profile(show.profile())
        print(f"{show.tag(ep)}: checking for burned-in Chinese subs...")
        found = extract.has_subs(show.raw(ep))
        if found is None:                       # no OCR installed: use the audio, ask again next time
            print(f"[MODE] {show.tag(ep)}: audio (no OCR reader to check with)")
            return "audio"
        mode = "ocr" if found else "audio"
    f.write_text(mode, encoding="utf-8")
    print(f"[MODE] {show.tag(ep)}: " + ("burned-in Chinese subs + audio" if mode == "ocr"
                                     else "no burned-in Chinese subs -> audio only"))
    return mode


def make_source_subs(show, ep, mode, force=False):
    """Step 2: OCR and/or Whisper. Returns the path used ('ocr' / 'audio'), or None when nothing can be made."""
    import extract, source
    sound = source.has_audio(show.raw(ep))
    if mode == "ocr" and not extract.ocr(show, ep, redo=force):
        if not sound:
            print(f"[FAIL] {show.tag(ep)}: OCR read nothing and the video has no sound"); return None
        print(f"[MODE] {show.tag(ep)}: OCR found nothing usable -> audio only")
        show.mode_file(ep).write_text("audio", encoding="utf-8")
        mode = "audio"
    if not sound:
        if mode == "audio":
            print(f"[FAIL] {show.tag(ep)}: no burned-in Chinese subs and no sound: nothing to translate"); return None
        print(f"[INFO] {show.tag(ep)} has no sound: names come from the Chinese only")
    elif force or not (show.ja_srt(ep).exists() and show.ja_words(ep).exists()):
        extract.whisper(show, ep)
        if not show.ja_srt(ep).exists():
            print(f"[FAIL] {show.tag(ep)} audio"); return None
    if mode == "ocr" and sound:
        extract.fill_gaps(show, ep, force)      # look again where people talk but no Chinese was read
    return mode


def process(show, ep, langs, wanted_mode=None, force=False, check=True, polish=True, chatbot_only=False):
    """Steps 2-4 for one episode, for every language. Finished languages are skipped (unless --force)."""
    import translate
    if not show.raw(ep).exists():
        print(f"[MISSING] {show.raw(ep)}"); return
    todo = [l for l in langs if force or not show.video(ep, l).exists()]
    for l in langs:
        if l not in todo:
            print(f"[SKIP] {show.tag(ep)} {l.upper()} done")
    if not todo:
        return
    print(f"===== {show.tag(ep)}  {time.ctime()} =====")
    mode = make_source_subs(show, ep, pick_mode(show, ep, wanted_mode), force)
    if not mode:
        return
    for lang in todo:
        if force or not translate.up_to_date(show, ep, lang, mode):
            ok = (translate.prepare_for_chatbot(show, ep, lang, mode) if chatbot_only
                  else translate.make(show, ep, lang, mode, check))
            if not ok:
                print(f"[FAIL] {show.tag(ep)} {lang.upper()} translate"); continue
        translate.apply_fixes(show, ep, lang)
        if polish or chatbot_only:
            translate.export_polish(show, ep, lang)   # your turn: upload to a chatbot, then 'finish'
            WAITING.append((ep, lang))
        else:
            burn(show, ep, lang)


WAITING = []        # (episode, language) ready for the chat-AI polish


def finish(show, ep, lang, skip_polish=False):
    """Put the chat AI's answers in (only good lines) and burn. No answers -> wait, unless --skip-polish."""
    import translate
    got = translate.import_polish(show, ep, lang)
    if got is None and not skip_polish:
        af = translate.answers_file(show, ep, lang).name
        print(T(f"[WAITING] {show.tag(ep)} {lang.upper()}: no chat-AI answers yet. Paste them into "
                f"'{af}', or add --skip-polish to burn what is there now.",
                f"[WAITING] {show.tag(ep)} {lang.upper()}: chưa có câu trả lời của chatbot. Dán câu trả lời vào "
                f"'{af}', hoặc thêm --skip-polish để xuất video với bản hiện có."))
        return False
    return burn(show, ep, lang)


def run_step(cmd, show, eps, langs, wanted_mode, force, check, skip_polish=False):
    """One step on episodes that are already downloaded."""
    import extract, translate
    if cmd == "translate" and not ollama_up():
        sys.exit(NO_OLLAMA)
    for ep in eps:
        if not show.raw(ep).exists():
            print(f"[MISSING] {show.raw(ep)}"); continue
        if cmd == "detect":
            extract.load_profile(show.profile())
            found = extract.has_subs(show.raw(ep))
            print(f"{show.tag(ep)}: " + {True: "has burned-in Chinese subs", False: "no burned-in Chinese subs",
                                         None: "can't tell (no OCR reader installed)"}[found])
        elif cmd == "ocr":
            extract.ocr(show, ep, redo=force)
        elif cmd == "whisper":
            if force or not show.ja_srt(ep).exists():
                extract.whisper(show, ep)
            else:
                print(f"[SKIP] {show.ja_srt(ep).name} exists (add --force to redo)")
        elif cmd == "gaps":
            if extract.fill_gaps(show, ep, force=True) is None:
                print(f"[SKIP] {show.tag(ep)}: needs both the OCR file and the Whisper transcript first")
        elif cmd == "translate":
            mode = pick_mode(show, ep, wanted_mode)
            for lang in langs:
                translate.make(show, ep, lang, mode, check)
        elif cmd == "fix":
            for lang in langs:
                if translate.apply_fixes(show, ep, lang) or not show.video(ep, lang).exists():
                    burn(show, ep, lang)
                else:
                    print(f"[SKIP] {show.tag(ep)} {lang.upper()}: nothing to fix (re-burn anyway with: burn)")
        elif cmd == "burn":
            for lang in langs:
                burn(show, ep, lang)
        elif cmd == "polish":
            for lang in langs:
                translate.export_polish(show, ep, lang)
        elif cmd in ("finish", "polish-in"):
            for lang in langs:
                finish(show, ep, lang, skip_polish)


# =====================================================================================
# 5. Command line
# =====================================================================================
STEPS = ("get", "detect", "ocr", "whisper", "gaps", "translate", "fix", "burn", "polish", "finish", "polish-in")
NO_OLLAMA = ("Ollama is not running, so nothing can be translated.\n"
             "Open the Ollama app (or run: ollama serve) and try again,\n"
             "or use 'get' to only download for now.")


class _Tee:
    """Print to the screen and to _Work/run_all.log at the same time."""
    def __init__(self, stream, path):
        self.stream, self.file = stream, open(path, "a", encoding="utf-8")

    def write(self, s):
        self.stream.write(s)
        self.file.write(s)
        return len(s)

    def flush(self):
        self.stream.flush()
        self.file.flush()

    def __getattr__(self, k):
        return getattr(self.stream, k)


def parse_line(line):
    """List-file line -> (link or path, episode or None). Paths may contain spaces."""
    import source
    line = line.strip().strip("'\"")
    if source.local_path(line):
        return line, None
    m = re.match(r"^(.*?)(?:\s+(\d{1,4}))?$", line)
    return m.group(1).strip().strip("'\""), m.group(2)


def parse_langs(spec):
    langs = [l.strip().lower() for l in str(spec).replace(" ", ",").split(",") if l.strip()]
    return list(dict.fromkeys(langs)) or ["vi"]


def main():
    import source
    argv = sys.argv[1:]
    cmd = argv.pop(0) if argv and argv[0] in STEPS else "run"
    ap = argparse.ArgumentParser(prog="anysub.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", help="link, video file, folder, or episodes: 5, 2-10, 1,3,7, all")
    ap.add_argument("--show", help="show name (folder and file names)")
    ap.add_argument("--ep", type=int, help="episode number for one link/file (first number for a folder)")
    ap.add_argument("--list", help="text file: one link or file path per line, optional episode number after it")
    ap.add_argument("--lang", help="subtitle language(s): vi (default), en, en,vi, ...")
    ap.add_argument("--mode", choices=["both", "audio", "ocr"], help="both (default), audio, or ocr")
    ap.add_argument("--no-check", action="store_true", help="skip the AI check pass")
    ap.add_argument("--skip-polish", action="store_true", help="no chat-AI step: burn Qwen's version now")
    ap.add_argument("--qwen", action="store_true",
                    help="Qwen (Ollama) translates on your computer first: works offline, and for --skip-polish")
    ap.add_argument("--chatbot-only", action="store_true",
                    help=argparse.SUPPRESS)
    ap.add_argument("--force", action="store_true", help="redo what is already done")
    ap.add_argument("--quality", type=int, default=1080, help="max video height: 480, 720, 1080")
    ap.add_argument("--ui", choices=["vi", "en"], help="language of these messages (default: your computer's)")
    ap.add_argument("--browser", help="use your login from chrome / safari / firefox")
    ap.add_argument("--cast", metavar="LINK", help="MyDramaList link of the show: get the character names right")
    ap.add_argument("--download-only", action="store_true", help=argparse.SUPPRESS)   # old name for 'get'
    ap.add_argument("--audio-only", action="store_true", help=argparse.SUPPRESS)      # old name for --mode audio
    ap.add_argument("--ocr", action="store_true", help=argparse.SUPPRESS)             # old name for --mode ocr
    a = ap.parse_args(argv)
    global UI
    UI = a.ui or UI
    if cmd == "get":
        a.download_only = True
    a.mode = a.mode or ("audio" if a.audio_only else "ocr" if a.ocr else None)
    if a.target:
        a.target = a.target.strip().strip("'\"")      # pasted links often carry a space or quote
    only_cast = bool(a.cast) and not a.target and not a.list
    if not a.target and not a.list:
        if not a.show:
            sys.exit(__doc__)
        a.target = "all"
    source.MAX_HEIGHT, source.BROWSER = a.quality, a.browser

    # what to work on: (link or path, episode)
    inputs = []
    if a.list:
        for line in Path(a.list).expanduser().read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.strip().startswith("#"):
                inputs.append(parse_line(line))
    elif source.local_path(a.target) or source.is_url(a.target):
        inputs.append((a.target, a.ep))
    if inputs and cmd not in ("run", "get"):
        sys.exit(f"'{cmd}' works on downloaded episodes: give episode numbers (3, 2-10, all), not a link or file.")

    if not a.show and inputs:
        a.show = source.guess_show_name(inputs[0][0], a.browser)
        print(f'[SHOW] no --show given -> using "{a.show}"')
    show = pick_show(a.show)
    show.make_dirs()
    prof = show.profile()                      # creates _Work/<Show> profile.json the first time
    if a.cast:
        if not source.is_mdl(a.cast):
            print(f"[CAST] not a MyDramaList show link (should look like https://mydramalist.com/12345-name): {a.cast}")
        else:
            source.save_cast(show, a.cast)
            prof = show.profile()
        if only_cast:
            print(f'[CAST] link saved. The names are used the next time you translate "{show.name}".')
            return                             # only the cast link was given: done
    sys.stdout = _Tee(sys.stdout, show.work_dir / "run_all.log")
    langs = parse_langs(a.lang or prof.get("lang") or "vi")
    check = bool(prof.get("check", True)) and not a.no_check
    polish = bool(prof.get("polish", True)) and not a.skip_polish
    chatbot_only = not a.qwen and (a.chatbot_only or prof.get("translator", "chatbot") == "chatbot")
    if chatbot_only and a.skip_polish and not a.chatbot_only:
        print("[QWEN] --skip-polish means no chatbot step, so Qwen translates this time.")
        chatbot_only = False

    if cmd not in ("run", "get"):
        run_step(cmd, show, show.parse_eps(a.target), langs, a.mode, a.force, check, a.skip_polish)
        return

    jobs = []                                  # (kind, link/path, ep); kind: bili, url, file, folder, ep
    for src, ep in inputs:
        p = source.local_path(src)
        if p and p.is_dir():
            jobs.append(("folder", p, ep))
        elif p:
            jobs.append(("file", p, ep))
        elif source.is_bilibili(src):
            try:
                jobs += [("bili", u, e) for u, e in source.expand(src, ep)]
            except Exception as e:
                print(f"[WARN] could not list the parts of {src} ({e}); trying it as one video")
                jobs.append(("bili", src, ep))
        elif source.is_url(src):
            try:
                links = source.expand_url(src, a.quality, a.browser)
            except Exception as e:
                print(f"[WARN] could not read {src} ({str(e)[:200]}); trying it as one video")
                links = [src]
            jobs += [("url", u, ep if len(links) == 1 else None) for u in links]
        else:
            print(f"[SKIP] not a file, folder or link: {src}")
    if not inputs:
        jobs += [("ep", None, ep) for ep in show.parse_eps(a.target)]

    if not a.download_only and not chatbot_only and not ollama_up():
        sys.exit(NO_OLLAMA)
    if not a.download_only:
        L, M = ', '.join(l.upper() for l in langs), a.mode or prof.get('mode')
        print(T(f"[PLAN] {show.name}: languages {L}, mode {M}, "
                + ("translator: chatbot (step 4, by you)" if chatbot_only
                   else f"translator: Qwen, check pass {'on' if check else 'off'}"),
                f"[PLAN] {show.name}: ngôn ngữ {L}, chế độ {M}, "
                + ("người dịch: chatbot (bước 4, bạn làm)" if chatbot_only
                   else f"người dịch: Qwen, kiểm tra lại {'bật' if check else 'tắt'}")))
    for kind, src, ep in jobs:
        try:
            if kind == "bili":
                eps = [source.fetch(show, src, ep)]
            elif kind == "url":
                eps = [source.download_url(show, src, ep, a.quality, a.browser)]
            elif kind == "file":
                eps = [source.import_file(show, src, ep)]
            elif kind == "folder":
                eps = source.import_folder(show, src, ep)
            else:
                eps = [ep]
            if a.download_only:
                continue
            for e in eps:
                process(show, e, langs, a.mode, a.force, check, polish, chatbot_only)
        except Exception as e:
            print(f"[FAIL] {src or ep}: {e}")
    if WAITING:
        eps = ",".join(str(e) for e in dict.fromkeys(e for e, _ in WAITING))
        cmd = f"python3 anysub.py finish {eps} --show \"{show.name}\"" + (f" --lang {','.join(langs)}" if langs != ['vi'] else "")
        print(T(f"\n[YOUR TURN] {len(WAITING)} subtitle file(s) are ready in:\n"
                f"    {show.sub_dir / 'Polish'}\n"
                "  1. Upload each 'part N.srt' file to ChatGPT, Gemini or Claude, and paste the text of 'message.txt'.\n"
                "  2. Copy each reply into the matching 'answers.txt' file in the same folder (one below the other).\n"
                f"  3. Then run:  {cmd}",
                f"\n[YOUR TURN] Tới lượt bạn: {len(WAITING)} file phụ đề đã sẵn sàng trong:\n"
                f"    {show.sub_dir / 'Polish'}\n"
                "  1. Tải từng file 'part N.srt' lên ChatGPT, Gemini hoặc Claude, rồi dán nội dung file 'message.txt'.\n"
                "  2. Chép từng câu trả lời vào file 'answers.txt' trong cùng thư mục (câu sau dán dưới câu trước).\n"
                f"  3. Sau đó chạy:  {cmd}"))
    print(T(f"\nFolders: {root()}", f"\nThư mục: {root()}"))


if __name__ == "__main__":
    main()
