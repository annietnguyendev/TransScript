"""
source.py - step 1: get ANY video into the show folder, ready for the other steps.
Used by anysub.py (you don't run this file).

Accepts:
  - a video file: screen recordings (.mov), clips you cut, .mkv, .webm, .avi, .ts, .flv, ...
  - a folder of videos (imported in name order: EP01, EP02, ...)
  - a Bilibili link (own downloader: 1080p with --browser, backup CDN mirrors)
  - a YouTube link or any other site yt-dlp supports (playlists too)

Every source ends up as  <Show> - Chinese Sub (raw)/<Show> EPNN (raw).mp4
(Bilibili downloads keep the name "(CN sub).mp4").
What was imported is remembered in _Work/<Show> sources.json, so running the same
file, folder or link again skips what is already there.
"""
import json, re, shutil, subprocess, time
from pathlib import Path

import anysub as core

MAX_HEIGHT = 1080   # set by anysub.py --quality. 1080 on Bilibili needs a login (--browser chrome)
BROWSER = None      # set by anysub.py --browser: reuse your browser login cookies


def index_add(key, show, ep):
    """_Work/index.json: Bilibili ID + part (BV..._p3) -> show + episode."""
    p = core.work() / "index.json"
    idx = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    idx[key] = {"show": show.name, "ep": int(ep)}
    p.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- files, folders, YouTube and other sites ----------
VIDEO_EXT = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".ts", ".m2ts", ".mts",
             ".wmv", ".mpg", ".mpeg", ".3gp", ".ogv", ".f4v", ".vob"}
COPY_VIDEO = {"h264", "hevc"}             # can go into .mp4 without re-encoding
COPY_AUDIO = {"aac", "mp3", "alac", "ac3", "eac3"}
COPY_PIX = {"yuv420p", "yuvj420p"}


# ---------- what kind of input is this? ----------
def is_url(s):
    return bool(re.match(r"^https?://", s.strip(), re.I)) or bool(re.fullmatch(r"BV[0-9A-Za-z]{10}", s.strip()))


def is_bilibili(s):
    return bool(re.search(r"bilibili\.com|b23\.tv|^BV[0-9A-Za-z]{10}$", s.strip(), re.I))


def local_path(s):
    """A file or folder on this computer, else None. Handles ~ and pasted quotes."""
    p = Path(s.strip().strip("'\"")).expanduser()
    return p if p.exists() else None


def videos_in(folder):
    """Video files in a folder, natural name order (clip2 before clip10)."""
    key = lambda p: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]
    return sorted((p for p in Path(folder).iterdir()
                   if p.is_file() and p.suffix.lower() in VIDEO_EXT and not p.name.startswith(".")), key=key)


# ---------- ffprobe ----------
def probe(path):
    """{'v': codec, 'a': codec or None, 'w', 'h', 'pix', 'dur'} for a video file."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name,width,height,pix_fmt:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"not a video ffmpeg can read: {path}")
    j = json.loads(out.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"
              and s.get("codec_name") not in ("mjpeg", "png")), None)       # skip cover art
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        raise RuntimeError(f"no video picture in {path}")
    return {"v": v.get("codec_name"), "a": a.get("codec_name") if a else None,
            "w": int(v.get("width") or 0), "h": int(v.get("height") or 0),
            "pix": v.get("pix_fmt"), "dur": float(j.get("format", {}).get("duration") or 0)}


def has_audio(path):
    try:
        return probe(path)["a"] is not None
    except Exception:
        return True       # can't tell: let Whisper try


def _hw():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return "h264_videotoolbox" in out


def to_mp4(src, dest):
    """Make a clean .mp4 the rest of the pipeline can use.
    Copies the streams when they already fit (fast, no quality loss). Otherwise re-encodes to
    H.264 + AAC with even width/height (needed for burning) and normal 4:2:0 colour."""
    info = probe(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.stem + ".tmp.mp4")
    even = info["w"] % 2 == 0 and info["h"] % 2 == 0
    can_copy = (info["v"] in COPY_VIDEO and info["pix"] in COPY_PIX and even
                and (info["a"] is None or info["a"] in COPY_AUDIO))
    base = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?"]
    if can_copy:
        print(f"  copying {src.name} (no re-encode)")
        cmd = base + ["-c", "copy", "-movflags", "+faststart", str(tmp)]
        if subprocess.run(cmd).returncode == 0:
            tmp.replace(dest)
            return dest
        print("  copy failed, re-encoding instead")
    print(f"  converting {src.name} ({info['v']}/{info['a']}, {info['w']}x{info['h']}) -> H.264 mp4 ...")
    enc = (["-c:v", "h264_videotoolbox", "-b:v", "8000k" if info["h"] > 800 else "4000k", "-tag:v", "avc1"]
           if _hw() else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"])
    cmd = base + ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", *enc,
                  "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-stats", str(tmp)]
    if subprocess.run(cmd).returncode != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg could not convert {src}")
    tmp.replace(dest)
    return dest


# ---------- remember what was imported ----------
def _sources_path(show):
    return show.work_dir / f"{show.name} sources.json"


def sources(show):
    p = _sources_path(show)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def remember(show, key, ep, what):
    s = sources(show)
    s[key] = {"ep": int(ep), "source": what, "added": time.strftime("%Y-%m-%d %H:%M")}
    _sources_path(show).write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def file_key(p):
    st = p.stat()
    return f"file:{p.resolve()}|{st.st_size}"


def next_ep(show):
    used = set(show.episodes()) | {v["ep"] for v in sources(show).values()}
    n = 1
    while n in used:
        n += 1
    return n


# ---------- import ----------
def import_file(show, src, ep=None, key=None, move=False):
    """Local video -> <Show> EPNN (raw).mp4. Returns the episode number."""
    src = Path(src).expanduser()
    key = key or file_key(src)
    done = sources(show).get(key)
    if done and show.raw(done["ep"]).exists():
        print(f"[SKIP] {src.name} already imported as {show.tag(done['ep'])}")
        return done["ep"]
    ep = int(ep or next_ep(show))
    show.make_dirs()
    dest = show.raw_dir / f"{show.tag(ep)} (raw).mp4"
    if dest.exists() or (show.raw_dir / f"{show.tag(ep)} (CN sub).mp4").exists():
        raise RuntimeError(f"{show.tag(ep)} already exists. Pick another --ep or a new --show.")
    print(f"[IMPORT] {src.name} -> {dest.name}")
    to_mp4(src, dest)
    if move:
        src.unlink(missing_ok=True)
    remember(show, key, ep, str(src) if not key.startswith("url:") else key[4:])
    return ep


def import_folder(show, folder, first_ep=None):
    files = videos_in(folder)
    if not files:
        raise RuntimeError(f"no video files in {folder}")
    print(f"[FOLDER] {len(files)} videos in {folder}")
    eps, ep = [], first_ep
    for f in files:
        eps.append(import_file(show, f, ep))
        ep = (ep + 1) if ep else None
    return eps


# ---------- any website (YouTube, etc.) ----------
def _ydl_opts(max_height, browser):
    o = {"quiet": True, "retries": 3, "fragment_retries": 3, "noplaylist": True,
         "format": f"bv*[height<={max_height}]+ba/b[height<={max_height}]/bv*+ba/b",
         "format_sort": ["res", "tbr"], "merge_output_format": "mp4"}
    if browser:
        o["cookiesfrombrowser"] = (browser,)
    return o


def expand_url(url, max_height=1080, browser=None):
    """A playlist/channel link -> one link per video. A normal link -> itself."""
    import yt_dlp
    o = dict(_ydl_opts(max_height, browser), extract_flat="in_playlist", noplaylist=False)
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(url, download=False)
    entries = [e for e in (info.get("entries") or []) if e]
    if not entries:
        return [url]
    links = [e.get("webpage_url") or e.get("url") for e in entries]
    links = [l for l in links if l]
    print(f"[PLAYLIST] {len(links)} videos found")
    return links


def title_of(url, browser=None):
    import yt_dlp
    o = dict(_ydl_opts(1080, browser), extract_flat="in_playlist", noplaylist=False)
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(url, download=False)
    return info.get("title") or info.get("id") or "Video"


def download_url(show, url, ep=None, max_height=1080, browser=None):
    """Any non-Bilibili link -> <Show> EPNN (raw).mp4 via yt-dlp. Returns the episode number."""
    import yt_dlp
    key = "url:" + url
    done = sources(show).get(key)
    if done and show.raw(done["ep"]).exists():
        print(f"[SKIP] {url} already downloaded as {show.tag(done['ep'])}")
        return done["ep"]
    tmpdir = show.work_dir / "_download"
    tmpdir.mkdir(exist_ok=True)
    o = dict(_ydl_opts(max_height, browser), outtmpl=str(tmpdir / "%(extractor_key)s_%(id)s.%(ext)s"))
    print(f"[GET] {url}")
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(url, download=True)
        got = Path(y.prepare_filename(info))
    cands = [got.with_suffix(".mp4"), got] + sorted(tmpdir.glob(got.stem + ".*"))
    got = next((c for c in cands if c.exists() and not c.name.endswith((".part", ".ytdl"))), None)
    if not got:
        raise RuntimeError(f"download finished but no file found for {url}")
    return import_file(show, got, ep, key=key, move=True)


def guess_show_name(target, browser=None):
    """Show name when --show is not given: file name, folder name or the video's title."""
    p = local_path(target)
    if p:
        name = p.stem if p.is_file() else p.name
    elif is_url(target):
        try:
            name = title_of(target, browser)
        except Exception:
            name = "Video " + time.strftime("%Y-%m-%d %H%M")
    else:
        return None
    name = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|【】\[\]]+', " ", name)).strip()
    return name[:60].strip() or "Video"


# ---------- Bilibili ----------
# Bilibili's "mirrorcosov" CDN is behind a Tencent firewall that returns
# HTTP 567 to downloaders (yt-dlp issue #17847). Swap it for other mirrors.
ALT_HOSTS = [None, "upos-sz-mirroraliov.bilivideo.com",
             "upos-sz-mirrorhw.bilivideo.com", "upos-sz-mirrorali.bilivideo.com",
             "upos-sz-mirrorcos.bilivideo.com"]
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


def download(url, dest_dir=None):
    import copy, yt_dlp
    from urllib.parse import urlsplit, urlunsplit
    opts = {
        "http_headers": {"Referer": "https://www.bilibili.com/",
                         "User-Agent": UA},
        "retries": 3, "fragment_retries": 3,
        "format": f"bv*[height<={MAX_HEIGHT}]+ba/b[height<={MAX_HEIGHT}]/b",
        "format_sort": ["res", "tbr"],   # best size first, then highest bitrate
        "merge_output_format": "mp4",
        "noplaylist": True,          # a ?p= link gets only that part, not the whole series
        "outtmpl": str(Path(dest_dir or core.work()) / "%(id)s.%(ext)s"),
        "quiet": True,
    }
    if BROWSER:
        opts["cookiesfrombrowser"] = (BROWSER,)
    # Send Range headers like a real player (the backup CDN wants them).
    opts["http_chunk_size"] = 10 * 1024 * 1024
    # Look like real Chrome at the TLS level, but ONLY for the file download.
    # (Impersonating during page/API extraction makes Bilibili return no formats.)
    dl_opts = dict(opts)
    try:
        import curl_cffi  # noqa: F401
        from yt_dlp.networking.impersonate import ImpersonateTarget
        dl_opts["impersonate"] = ImpersonateTarget.from_str("chrome")
        print("  impersonating Chrome for the download (curl_cffi found)")
    except ImportError:
        print("  WARNING: curl_cffi not installed; run: "
              'pip install "yt-dlp[default,curl-cffi]"')

    def swap(u, host):
        if not host:
            return u
        parts = urlsplit(u)
        if "bilivideo.com" in parts.netloc or "akamaized" in parts.netloc:
            return urlunsplit(parts._replace(netloc=host))
        return u

    with yt_dlp.YoutubeDL(opts) as ex:          # normal: read the page/API
        info = ex.extract_info(url, download=False)
    with yt_dlp.YoutubeDL(dl_opts) as ydl:      # Chrome-like: fetch the file
        target = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
        last = None
        for host in ALT_HOSTS:
            if target.exists():
                return target
            trial = copy.deepcopy(info)
            for f in trial.get("formats", []):
                if f.get("url"):
                    f["url"] = swap(f["url"], host)
            print(f"  trying CDN: {host or 'default'}")
            try:
                ydl.process_ie_result(trial, download=True)
            except Exception as e:
                last = e
                continue
            if target.exists():
                return target
        raise RuntimeError(f"all CDN mirrors failed: {last}")


def clean_url(url):
    m = re.search(r"(BV[0-9A-Za-z]+)", url)
    if not m:
        return url
    p = re.search(r"[?&]p=(\d+)", url)
    return f"https://www.bilibili.com/video/{m.group(1)}/" + (
        f"?p={p.group(1)}" if p else "")


def count_parts(url):
    """How many parts (episodes) a Bilibili link has. 1 for a normal video."""
    import yt_dlp
    opts = {"quiet": True, "extract_flat": "in_playlist",
            "http_headers": {"Referer": "https://www.bilibili.com/", "User-Agent": UA}}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=False)
    return len(list(info.get("entries") or [])) or 1


def expand(url, ep):
    """A link without ?p= to a multi-part video = the whole series: one job per part."""
    url = clean_url(url)
    if re.search(r"[?&]p=\d+", url):
        return [(url, ep)]
    n = count_parts(url)
    if n == 1:
        return [(url, ep)]
    print(f"[SERIES] {n} parts found -> episodes 1-{n}")
    return [(f"{url}?p={i}", None) for i in range(1, n + 1)]


def fetch(show, url, ep=None):
    url = clean_url(url)
    bv = (re.search(r"BV[0-9A-Za-z]+", url) or [None])[0]
    part = int((re.search(r"[?&]p=(\d+)", url) or [None, 1])[1])
    ep = int(ep or part)
    show.make_dirs()
    dest = show.raw(ep)
    if dest.exists():
        print(f"[SKIP] {dest.name} already downloaded")
    else:
        cached = [show.work_dir / f"{bv}_p{part}.mp4"] + ([show.work_dir / f"{bv}.mp4"] if part == 1 else [])
        got = next((c for c in cached if bv and c.exists()), None)
        if got:
            print(f"[REUSE] {got.name} already in _Work -> {dest.name}")
        else:
            print(f"[GET] {url} -> {dest.name}")
            got = download(url)
        shutil.move(str(got), dest)
    if bv:
        index_add(f"{bv}_p{part}", show, ep)
    return ep


# ---------- cast list from MyDramaList (optional, free, no key) ----------
# The show link is saved in the profile ("cast_link"); the names are saved there too ("cast"),
# so the page is read only once per show. If the page can't be read, nothing stops: the run goes on.
ROLES = ("main role", "support role", "guest role")


def is_mdl(s):
    return bool(re.match(r"https?://(www\.)?mydramalist\.com/\d+", (s or "").strip()))


def _get(url):
    """Read a web page. Uses curl_cffi (acts like Chrome) when installed, else plain Python."""
    try:
        from curl_cffi import requests as cr
        r = cr.get(url, impersonate="chrome", timeout=30)
        r.raise_for_status()
        return r.text
    except ImportError:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")


def _plain(html):
    import html as h
    return re.sub(r"\s+", " ", h.unescape(re.sub(r"<[^>]+>", " ", html or ""))).strip()


def parse_cast(page):
    """MyDramaList cast page -> [{"actor", "character", "role"}] (main, support and guest roles only)."""
    box = page.split("cast-credits", 1)[-1]
    parts = re.split(r"<h3[^>]*>(.*?)</h3>", box, flags=re.S)
    out = []
    for i in range(1, len(parts) - 1, 2):
        role = _plain(parts[i])
        if role.lower() not in ROLES:
            continue
        for li in re.findall(r"<li[^>]*>(.*?)</li>", parts[i + 1], flags=re.S):
            a = re.search(r'<a[^>]*class="[^"]*text-primary[^"]*"[^>]*>(.*?)</a>', li, flags=re.S)
            ch = [s for s in re.findall(r"<small([^>]*)>(.*?)</small>", li, flags=re.S) if "text-muted" not in s[0]]
            if not a or not ch:
                continue
            character = re.sub(r"\s*[\(\[].*?[\)\]]", "", _plain(ch[0][1])).strip()
            if character:
                out.append({"actor": _plain(a.group(1)), "character": character, "role": role})
    return out


def fetch_cast(url):
    """Show link (any MyDramaList page of the show) -> cast list, or [] if it can't be read."""
    m = re.match(r"(https?://(?:www\.)?mydramalist\.com/\d+[^/?#]*)", url.strip())
    if not m:
        print(f"[CAST] not a MyDramaList show link: {url}"); return []
    try:
        cast = parse_cast(_get(m.group(1) + "/cast"))
    except Exception as e:
        print(f"[CAST] could not read MyDramaList ({str(e)[:120]}). Going on without the cast list.")
        return []
    if not cast:
        print("[CAST] no character names found on the page (it may have changed). Going on without them.")
    return cast


def save_cast(show, url):
    """--cast LINK: remember the link and the names in the show profile."""
    show.profile()                                       # make sure the file exists
    p = show.profile_path
    saved = json.loads(p.read_text(encoding="utf-8"))
    saved["cast_link"] = url.strip()
    cast = fetch_cast(url)
    if cast:
        saved["cast"] = cast
    p.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    if cast:
        print(f"[CAST] {len(cast)} characters saved to {p.name}: "
              + ", ".join(c["character"] for c in cast[:8]) + (" ..." if len(cast) > 8 else ""))
    return cast


def characters(show):
    """Character names for this show (fetched once if the link is saved but the names are not)."""
    prof = show.profile()
    cast = prof.get("cast") or []
    if not cast and prof.get("cast_link") and not getattr(show, "_cast_tried", False):
        show._cast_tried = True
        cast = save_cast(show, prof["cast_link"])
    seen, out = set(), []
    for c in cast:
        for name in re.split(r"\s*/\s*", c.get("character", "")):
            if name and name.lower() not in seen:
                seen.add(name.lower()); out.append(name)
    return out


def _key(s):
    return re.sub(r"[^a-z]", "", s.lower().replace("ü", "v"))


def chinese_names(chars, zh_text):
    """Match Chinese names in the subtitles to the English cast names by sound (pinyin):
    林婉清 -> 'Lin Wan Qing', 婉清 -> 'Wan Qing'. Needs: pip3 install pypinyin. Returns {chinese: english}."""
    try:
        from pypinyin import pinyin, Style
    except ImportError:
        print("[CAST] to match Chinese names to the cast list, run once: pip3 install pypinyin")
        return {}
    want = {}
    for full in chars:
        parts = full.split()
        want.setdefault(_key(full), full)
        if len(parts) >= 3 or (len(parts) == 2 and len(_key(parts[1])) > 4):
            given = " ".join(parts[1:])                  # Chinese order: family name first
            want.setdefault(_key(given), given)
    found = {}
    for run in set(re.findall(r"[一-鿿]{2,}", zh_text or "")):
        for n in (4, 3, 2):
            for i in range(len(run) - n + 1):
                w = run[i:i + n]
                if w in found:
                    continue
                keys = [""]                              # every reading: 长 = chang or zhang
                for r in pinyin(w, style=Style.NORMAL, heteronym=True):
                    keys = [k + x for k in keys for x in r[:4]][:64]
                hit = next((want[k] for k in keys if k in want), None)
                if hit and len(_key(hit)) >= 4:
                    found[w] = hit
    return found
