"""
translate.py - step 3: time the lines to the speech and write the chatbot files (step 4).
With --qwen, the local AI (Ollama) translates first, then a check pass. Used by anysub.py (you don't run this file).

  OCR path   ("ocr"):   each line is timed to the SPEECH (Whisper word timing). The burned-in Chinese
                        shown at the same moment helps with the meaning; the audio gives names.
                        (profile "timing": "chinese" = old way, timed to the Chinese captions)
  Audio path ("audio"): meaning from the audio transcript (videos with no Chinese subs)
  Check pass:           the AI sees the source and its own translation side by side and fixes
                        wrong names, wrong meaning, he/she mix-ups and untranslated lines

Each language is translated straight from the source (Vietnamese is NOT made from English).
Writes <Show> - Subtitle Files/<Show> EPNN <LANG>.srt + .ass. Settings come from _Work/<Show> profile.json.
"""
import json, re
import requests

import anysub as core

BATCH = 15        # lines per AI request
PAD = 0.25        # seconds of audio slack around each Chinese line
MIN_DUR = 1.2     # shortest time a line stays on screen
GAP_FILL = 0.8    # blank gaps shorter than this get closed
KEEP_CJK = {"zh", "ja", "yue", "ko"}   # target languages that are allowed to contain Chinese/Japanese characters

CJK = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
JUNK_LINE = re.compile(r"^(Doctors? use|Use|Medical)?\s*PHS\.?$", re.I)


# on-screen "医療用PHS" phone label; OCR garbles 療 (瘵/燾/意/癡) and adds stray chars
PHS_ZH = re.compile(r"(?:医.|[食集應应医])?用\s*PHS?|A?PHS", re.I)
PHS_EN = re.compile(r"^\W*((the|a|an|for|doctors?'?s?|medical|use[ds]?|using|collect|e-therapy|aphs)\s*)*PHS\W*$", re.I)


def clean_zh(zh):
    """Strip the PHS label. Returns '' if nothing real is left."""
    rest = PHS_ZH.sub("", zh).strip()
    return rest if re.search(r"[\u4e00-\u9fff]", rest) else ""


def clean_sub(line):
    line = line.strip().strip("\"'")
    if line.count(" or ") == 1:
        line = line.split(" or ")[0].strip(" \"'")
    return line


# Whisper often "hears" these in silence or music. Dropped before translating.
HALLUCINATIONS = re.compile(
    r"(ご視聴ありがとうございました|チャンネル登録|字幕|お疲れ様でした。?$|"
    r"请不吝点赞|订阅|谢谢观看|明镜与点点|시청해 주셔서|구독)")


def heard_names(heard, names):
    """Names the audio says in this line, written the way the profile "names" wants."""
    return sorted({good for pat, good in names.items() if re.search(pat, heard)})


def query_llm(prompt, model):
    r = requests.post("http://localhost:11434/api/generate", timeout=300, json={
        "model": model, "prompt": prompt, "stream": False, "format": "json",
        "options": {"temperature": 0.2}})
    text = r.json().get("response", "").strip()
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


def merge_short(cues):
    """Join tiny back-to-back pieces Whisper splits off ('ドクターX' + 'だぞ!')."""
    out = []
    for a, z, src in cues:
        if out:
            pa, pz, psrc = out[-1]
            if a - pz <= 0.3 and pz - pa < 1.5 and len(psrc) + len(src) <= 20:
                out[-1] = (pa, z, psrc + " " + src)
                continue
        out.append((a, z, src))
    return out


# ------------------------------------------------------------------ input lines
def speech_cues(words, ja_cues):
    """Subtitle-sized pieces of speech: split Whisper's word timing at pauses and sentence ends.
    Without word timing, Whisper's own sentences are used."""
    if not words:
        return [(a, z, t) for a, z, _, t in ja_cues]
    cues, cur = [], []

    def flush():
        text = "".join(w["w"] for w in cur).strip()
        if text and not (cues and cues[-1][2] == text and cur[0]["s"] - cues[-1][1] < 2):   # Whisper repeats
            cues.append((cur[0]["s"], cur[-1]["e"], text))

    for w in sorted(words, key=lambda w: w["s"]):
        if cur:
            gap = w["s"] - cur[-1]["e"]
            dur = cur[-1]["e"] - cur[0]["s"]
            size = len("".join(x["w"] for x in cur).strip())
            end = cur[-1]["w"].strip()[-1:]
            if (gap > 0.6 or w["e"] - cur[0]["s"] > 7.0 or size > 36
                    or (end in "。！？!?." and dur > 1.0) or (end in "、，," and size > 22)):
                flush()
                cur = []
        cur.append(w)
    if cur:
        flush()
    return cues


def _overlap(a, z, b, y):
    return min(z, y) - max(a, b)


def audio_timed_items(show, ep, prof, zh_cues, ja_cues, words):
    """OCR path, timed to the speech: one item per spoken line, with the Chinese on screen at that time.
    Chinese lines that Whisper heard nothing for are kept with the caption's own timing."""
    names = prof.get("names") or {}
    speech = speech_cues(words, ja_cues)
    items, used = [], set()
    for a, z, heard in speech:
        if HALLUCINATIONS.search(heard):
            print(f"[DROP] {core.fmt(a)} {heard}  (likely Whisper hallucination)"); continue
        zhs = [i for i, (s0, s1, _, t) in enumerate(zh_cues)
               if _overlap(a, z, s0, s1) > min(0.25, 0.4 * min(z - a, s1 - s0))]
        used.update(zhs)
        zh = " / ".join(dict.fromkeys(zh_cues[i][3] for i in zhs))
        items.append({"a": a, "z": z, "heard": heard, "zh": zh, "names": heard_names(heard + " " + zh, names)})
    only_zh = 0
    for i, (s0, s1, _, t) in enumerate(zh_cues):
        if i not in used and t:
            items.append({"a": s0, "z": s1, "heard": "", "zh": t, "names": heard_names(t, names)})
            only_zh += 1
    items.sort(key=lambda it: it["a"])
    both = sum(1 for it in items if it["heard"] and it["zh"])
    print(f"    timed to the speech: {len(items)} lines ({both} with Chinese to help, "
          f"{sum(1 for it in items if not it['zh'])} audio only, {only_zh} Chinese only)")
    return items


def add_cast(show, ep, prof):
    """MyDramaList cast list (profile "cast_link"): tell the translator the right spellings, and match the
    Chinese names in this episode to them. Your own "names" in the profile always win."""
    import source
    chars = source.characters(show)
    if not chars:
        return
    text = " ".join(c[-1] for f in (show.zh_ocr(ep), show.ja_srt(ep)) for c in core.parse_srt(f))
    names = dict(prof.get("names") or {})
    added = 0
    for zh, en in sorted(source.chinese_names(chars, text).items(), key=lambda x: -len(x[0])):
        if not any(re.search(pat, zh) for pat in names):
            names[re.escape(zh)] = en; added += 1
    prof["names"] = names
    prof["notes"] = list(prof.get("notes") or []) + [
        "Characters in this show, spelled the right way: " + ", ".join(chars) + ". "
        "When one of them is named, write the name exactly like this."]
    print(f"    cast list: {len(chars)} characters" + (f", {added} Chinese names matched" if added else ""))


def load_items(show, ep, mode, prof):
    """Lines to translate, with timing. OCR path: Chinese + what the audio says. Audio path: transcript."""
    add_cast(show, ep, prof)
    names = prof.get("names") or {}
    if mode == "ocr":
        zh_cues, ja_cues = core.parse_srt(show.zh_ocr(ep)), core.parse_srt(show.ja_srt(ep))
        wp = show.ja_words(ep)
        words = json.loads(wp.read_text(encoding="utf-8")) if wp.exists() else None
        print(f"    {len(zh_cues)} Chinese lines, audio timing: "
              + ("word-level" if words else "sentence-level" if ja_cues else "none (names from the Chinese only)"))
        cleaned_cues = []
        for a, z, timing, zh in zh_cues:
            if "PH" in zh.upper():
                cleaned = clean_zh(zh)
                if not cleaned:
                    print(f"[DROP] {timing} {zh}"); continue
                zh = cleaned
            cleaned_cues.append((a, z, timing, zh))
        zh_cues = cleaned_cues
        if prof.get("timing", "audio") == "audio" and (words or ja_cues):
            return audio_timed_items(show, ep, prof, zh_cues, ja_cues, words)
        items = []                                # old way: timed to the Chinese captions
        for a, z, timing, zh in zh_cues:
            if words:
                heard = "".join(w["w"] for w in words if w["s"] < z + PAD and w["e"] > a - PAD)
            else:
                heard = " ".join(t for s0, s1, _, t in ja_cues if s0 < z + PAD and s1 > a - PAD)
            items.append({"a": a, "z": z, "zh": zh, "heard": heard, "names": heard_names(heard, names)})
        return items
    cues = []
    for a, z, timing, src in core.parse_srt(show.ja_srt(ep)):
        if HALLUCINATIONS.search(src):
            print(f"[DROP] {timing} {src}  (likely Whisper hallucination)"); continue
        cues.append((a, z, src))
    print(f"    {len(cues)} spoken lines")
    return [{"a": a, "z": z, "src": src, "names": heard_names(src, names)} for a, z, src in merge_short(cues)]


# ------------------------------------------------------------------ prompts
def _esc(s):
    return str(s).replace("{", "{{").replace("}", "}}")


def _numbered(rules):
    return "\n".join(f"{i}. {r}" for i, r in enumerate(rules, 1))


def _style(lang):
    name = core.LANGS.get(lang, lang)
    extra = " with correct Vietnamese accent marks" if lang == "vi" else ""
    return f"Write natural, short {name} TV subtitles{extra}."


def translate_prompt(prof, lang, mode, spoken):
    name, title = core.LANGS.get(lang, lang), _esc(prof["title"] or "a TV show")
    if mode == "ocr":
        heard = core.LANGS.get(spoken, spoken)
        rules = [f'"heard" is what is said during this line: a {heard} speech-recognition transcript '
                 '(it can have small hearing mistakes).',
                 '"zh" is the Chinese fan subtitle on screen at the same time, written by a person who understood '
                 'the audio: use it to get the meaning right and to fix hearing mistakes. '
                 'It may cover a little more or less than this line.',
                 'Translate what is said in this line. If an item has only "heard" or only "zh", use that one.',
                 'If an item has "names", write those people\'s names exactly that way. '
                 'Only use a name if it is in "names", "heard" or "zh". Never guess a name.']
    else:
        heard = core.LANGS.get(spoken, spoken)
        rules = [f'Meaning comes from "src": a {heard} speech-recognition transcript. '
                 'It can have small hearing mistakes: use the context to pick the most likely meaning.',
                 'If an item has "names", write those people\'s names exactly that way. '
                 'Never invent a name that was not said.',
                 'Use "before" only as context. Do not translate it again.']
    rules += [_esc(n) for n in prof.get("notes") or []]
    if lang not in KEEP_CJK:
        rules += ["Never leave Chinese or Japanese characters in the answer: write every name in Latin letters."]
    rules += ["Never translate the meaning of a name.",
              'One answer per line. No "or", no slashes, no notes.',
              'Reply with JSON only: {{"lines": [...]}} with exactly {n} strings, same order.']
    return (f"You translate subtitles for {title} into {name}.\n{_style(lang)}\n\nRules:\n{_numbered(rules)}\n\n"
            + ("before: {before}\n\n" if mode == "audio" else "") + "Items:\n{items}")


def check_prompt(prof, lang, mode, spoken):
    name, title = core.LANGS.get(lang, lang), _esc(prof["title"] or "a TV show")
    if mode == "ocr":
        src = ('"heard" is what the audio says during this line (speech recognition, can have small mistakes). '
               '"zh" is the Chinese fan subtitle on screen at the same time, written by a person: it is the most '
               'reliable guide to the meaning, but may cover a little more or less than this line.')
    else:
        src = (f'"src" is a {core.LANGS.get(spoken, spoken)} speech-recognition transcript: it gives the meaning '
               '(it can have small hearing mistakes).')
    rules = [src,
             f'"draft" is a {name} subtitle made from it. Fix the draft only where it is wrong: wrong meaning, '
             'a wrong or misspelled name, he/she or I/you mixed up, text left untranslated, or clumsy wording.',
             'If an item has "names", those are the correct spellings. Never invent a name.',
             'If the draft is already good, return it unchanged.']
    rules += [_esc(n) for n in prof.get("notes") or []]
    if lang not in KEEP_CJK:
        rules += ["Never leave Chinese or Japanese characters in the answer: write every name in Latin letters."]
    rules += ["One answer per line. No notes, no explanations.",
              'Reply with JSON only: {{"lines": [...]}} with exactly {n} strings, same order.']
    return f"You check {name} subtitles for {title}.\n{_style(lang)}\n\nRules:\n{_numbered(rules)}\n\nItems:\n{{items}}"


# ------------------------------------------------------------------ talking to the AI
def ask(prompt, n, model, lang, **fill):
    """One request. Returns n lines, or None when the answer is unusable."""
    try:
        res = query_llm(prompt.format(n=n, **fill), model)
        arr = [clean_sub(str(x)) for x in res.get("lines", [])]
    except Exception as e:
        print(f"[WARN] AI error: {e}")
        return None
    if len(arr) != n:
        return None
    return arr


def _cjk(text, lang):
    """How many Chinese/Japanese characters are left in a line that should not have any."""
    return 0 if lang in KEEP_CJK else len(CJK.findall(text or ""))


def _payload(c, mode):
    if mode == "ocr":
        d = {k: c[k] for k in ("heard", "zh") if c.get(k)}
    else:
        d = {"src": c["src"]}
    if c["names"]:
        d["names"] = c["names"]
    return d


def translate_chunk(chunk, prompt, model, lang, mode, before):
    """Try the batch; then smaller batches; then one line at a time. A line that never works keeps its source text."""
    fill = {"items": json.dumps([_payload(c, mode) for c in chunk], ensure_ascii=False)}
    if mode == "audio":
        fill["before"] = json.dumps(before, ensure_ascii=False)
    arr = ask(prompt, len(chunk), model, lang, **fill)
    if arr:
        for i, x in enumerate(arr):              # a line still in Chinese/Japanese: ask again for just that line
            if _cjk(x, lang):
                arr[i] = _one(chunk[i], prompt, model, lang, mode, (before + arr[:i])[-3:], first=x)
        return arr
    if len(chunk) > 5:
        print(f"[RETRY] batch at {core.fmt(chunk[0]['a'])} -> smaller batches")
        out = []
        for j in range(0, len(chunk), 5):
            out += translate_chunk(chunk[j:j + 5], prompt, model, lang, mode, (before + out)[-3:])
        return out
    out = []
    for c in chunk:
        out.append(_one(c, prompt, model, lang, mode, (before + out)[-3:]))
    return out


def _one(c, prompt, model, lang, mode, before, first=None):
    """One line on its own, up to 2 tries. Keeps the try with the fewest Chinese/Japanese characters left,
    so a line with one name still in kanji beats the raw source text."""
    fill = {"items": json.dumps([_payload(c, mode)], ensure_ascii=False)}
    if mode == "audio":
        fill["before"] = json.dumps(before, ensure_ascii=False)
    tries = [first] if first else []
    for _ in range(2):
        got = ask(prompt, 1, model, lang, **fill)
        if got and got[0].strip():
            tries.append(got[0])
            if not _cjk(got[0], lang):
                break
    if not tries:
        return c.get("heard") or c.get("zh") or c.get("src") or ""
    return min(tries, key=lambda x: _cjk(x, lang))


def check_chunk(chunk, drafts, prompt, model, lang, mode):
    """Check pass for one batch. If the AI's answer is unusable, the drafts are kept as they are."""
    send = []
    for c, d in zip(chunk, drafts):
        item = _payload(c, mode)
        if mode == "ocr" and c.get("heard"):
            item["heard"] = c["heard"]
        item["draft"] = d
        send.append(item)
    arr = ask(prompt, len(chunk), model, lang, items=json.dumps(send, ensure_ascii=False))
    if arr is None and len(chunk) > 5:
        return [x for j in range(0, len(chunk), 5)
                for x in check_chunk(chunk[j:j + 5], drafts[j:j + 5], prompt, model, lang, mode)]
    if arr is None:
        return list(drafts)
    return [new if new.strip() and _cjk(new, lang) <= _cjk(old, lang) else old for new, old in zip(arr, drafts)]


# ------------------------------------------------------------------ one episode, one language
def _safe(text, rules):
    for pat, good in rules:
        text = re.sub(pat, good, text)
    return text


def up_to_date(show, ep, lang, mode):
    """True when <LANG>.srt is newer than the source subtitles it was made from."""
    out = show.srt(ep, lang)
    src = show.zh_ocr(ep) if mode == "ocr" else show.ja_srt(ep)
    return out.exists() and src.exists() and out.stat().st_mtime > src.stat().st_mtime


def make(show, ep, lang, mode, check=True):
    """Translate one episode into one language (+ check pass) -> <tag> <LANG>.srt + .ass. True when done."""
    prof = show.profile()
    need = show.zh_ocr(ep) if mode == "ocr" else show.ja_srt(ep)
    if not need.exists():
        print(f"[ERROR] Missing {need.name}. Run: python3 anysub.py {'ocr' if mode == 'ocr' else 'whisper'} {ep}")
        return False
    name = core.LANGS.get(lang, lang)
    print(f"{show.tag(ep)}: translating -> {name} "
          f"({'burned-in Chinese + audio for names' if mode == 'ocr' else 'audio only'})")
    items = load_items(show, ep, mode, prof)
    if not items:
        print(f"[ERROR] {show.tag(ep)}: nothing to translate"); return False
    spoken = show.spoken_lang(ep)
    safe = core.per_lang(prof.get("safe_fixes"), lang, [])

    model, prompt = prof["model"], translate_prompt(prof, lang, mode, spoken)
    drafts = []
    for i in range(0, len(items), BATCH):
        drafts += translate_chunk(items[i:i + BATCH], prompt, model, lang, mode, drafts[-3:])
        print(f"    translated {min(i + BATCH, len(items))}/{len(items)}", end="\r")
    print()
    drafts = [_safe(d, safe) for d in drafts]

    if check:
        cmodel = prof.get("check_model") or model
        cprompt = check_prompt(prof, lang, mode, spoken)
        print(f"    check pass ({cmodel})...")
        checked = []
        for i in range(0, len(items), BATCH):
            checked += check_chunk(items[i:i + BATCH], drafts[i:i + BATCH], cprompt, cmodel, lang, mode)
        checked = [_safe(c, safe) for c in checked]
        changed = [(it, d, c) for it, d, c in zip(items, drafts, checked) if c != d]
        print(f"    check pass fixed {len(changed)} of {len(items)} lines")
        for it, d, c in changed:
            print(f"[CHECK] {core.fmt(it['a'])}  {d}  ->  {c}")
        drafts = checked

    smooth = finish_cues(items, drafts, lang, mode)
    save_subs(show, ep, lang, mode, smooth)
    print(f"[DONE] {show.srt(ep, lang).name} + {show.ass(ep, lang).name} ({len(smooth)} lines)")
    return True


def finish_cues(items, texts, lang, mode, report=True):
    """Lines + their text -> [(start, end, text)]: drop empty/junk, join repeats, readable timing."""
    out = []
    for it, text in zip(items, texts):
        if not text.strip() or (mode == "ocr" and (JUNK_LINE.match(text) or PHS_EN.match(text)
                                                   or it.get("zh", "").strip().upper() in ("PHS", "医用PHS"))):
            if report:
                print(f"[DROP] {core.fmt(it['a'])} {text or it.get('zh', '')}")
            continue
        if report and lang not in KEEP_CJK and CJK.search(text):
            print(f"[UNTRANSLATED] {core.fmt(it['a'])} {text}")
        out.append((it["a"], it["z"], text))

    merged = []                                       # back-to-back repeats -> one line
    for a, z, t in out:
        if merged and merged[-1][2] == t and a - merged[-1][1] <= 1.0:
            merged[-1] = (merged[-1][0], z, t)
        else:
            merged.append((a, z, t))
    smooth = []                                       # readable length, no flashing, no tiny gaps, no overlap
    for i, (a, z, t) in enumerate(merged):
        nxt = merged[i + 1][0] if i + 1 < len(merged) else None
        z = max(z, a + MIN_DUR)
        if nxt is not None:
            if nxt - z < GAP_FILL:
                z = nxt
            z = min(z, nxt)
        smooth.append((a, z, t))
    return smooth


def prepare_for_chatbot(show, ep, lang, mode):
    """Chatbot-only mode (weak computers): no Qwen. Times the lines exactly as usual, but the text stays in
    the original language until the chatbot's answers come back with 'finish'."""
    prof = show.profile()
    need = show.zh_ocr(ep) if mode == "ocr" else show.ja_srt(ep)
    if not need.exists():
        print(f"[ERROR] Missing {need.name}"); return False
    items = load_items(show, ep, mode, prof)
    if not items:
        print(f"[ERROR] {show.tag(ep)}: nothing to translate"); return False
    texts = [it.get("zh") or it.get("heard") or it.get("src") or "" for it in items]
    smooth = finish_cues(items, texts, lang, mode, report=False)
    save_subs(show, ep, lang, mode, smooth)
    print(core.T(f"[READY] {show.tag(ep)}: {len(smooth)} lines timed; the chatbot will translate them",
                 f"[READY] {show.tag(ep)}: đã canh giờ {len(smooth)} câu; chatbot sẽ dịch các câu này"))
    return True


def save_subs(show, ep, lang, mode, cues, write_srt=True):
    """cues [(start, end, text)] -> <LANG>.srt (old one backed up to _Work) + <LANG>.ass with the cover bar."""
    prof = show.profile()
    srt = show.srt(ep, lang)
    if write_srt:
        if srt.exists():                              # keep a backup so hand edits are never lost
            (show.work_dir / (srt.name + ".bak")).write_bytes(srt.read_bytes())
        core.write_srt(srt, cues)
    smooth = cues
    raw = show.raw(ep)
    covers, area = None, None
    if mode == "ocr" and prof.get("cover_chinese", True):   # hide the Chinese whenever it is on screen
        import extract
        t, b, l, r = prof.get("ocr_area") or extract.AREA
        area = (max(0.0, t - 0.01), min(1.0, b + 0.01), max(0.0, l - 0.02), min(1.0, r + 0.02))
        gj = show.work_dir / f"{show.tag(ep)} gaps.json"           # lines the gap check found elsewhere
        places = json.loads(gj.read_text(encoding="utf-8")).get("places", []) if gj.exists() else []
        elsewhere = {(round(a, 1)): y for a, _, y in places if not (area[0] <= y <= area[1])}
        covers = []
        for a, z, _, _ in core.parse_srt(show.zh_ocr(ep)):
            y = elsewhere.get(round(a, 1))
            covers.append((a, z, (max(0.0, y - 0.05), min(1.0, y + 0.05), area[2], area[3])) if y is not None
                          else (a, z))
    core.write_ass(smooth, show.ass(ep, lang), *core.video_size(raw), plain=(mode == "audio"),
                   template=show.style_ass, sar=core.pixel_aspect(raw), box_pad=prof.get("box_padding", 0.15),
                   covers=covers, cover_area=area)


def apply_fixes(show, ep, lang):
    """Profile "fixes" (wrong -> right text) on <LANG>.srt and .ass. True if anything changed."""
    fixes = core.per_lang(show.profile().get("fixes"), lang, {})
    changed = False
    for f in (show.srt(ep, lang), show.ass(ep, lang)):
        if not fixes or not f.exists():
            continue
        text = f.read_text(encoding="utf-8")
        new = text
        for bad, good in fixes.items():
            new = new.replace(bad, good)
        if new != text:
            f.write_text(new, encoding="utf-8")
            print(f"[FIX] {f.name}")
            changed = True
    return changed



# ------------------------------------------------------------------ step 4: translate with a free chat AI
# python3 anysub.py polish 3     -> upload-ready parts in "<Show> - Subtitle Files/Polish/"
# (upload each part to ChatGPT, Gemini or Claude; paste ALL their answers into one answers file)
# python3 anysub.py finish 3     -> puts back only the good answered lines, keeps the rest, burns
#                                   ('polish-in' is the old name and still works)
POLISH_LINES = 100     # subtitles per part: a free chatbot can answer this many in one reply


def episode_mode(show, ep):
    f = show.mode_file(ep)
    if f.exists() and f.read_text(encoding="utf-8").strip() in ("ocr", "audio"):
        return f.read_text(encoding="utf-8").strip()
    return "ocr" if show.zh_ocr(ep).exists() else "audio"


def polish_dir(show):
    return show.sub_dir / "Polish"


def answers_file(show, ep, lang):
    return polish_dir(show) / f"{show.tag(ep)} {lang.upper()} answers.txt"


def _near(cues, a, z):
    """Text of the source lines that overlap [a, z]."""
    return " / ".join(dict.fromkeys(t for s0, s1, _, t in cues if _overlap(a, z, s0, s1) > 0.2 and t))


def message_file(show, ep, lang):
    return polish_dir(show) / f"{show.tag(ep)} {lang.upper()} message.txt"


def export_polish(show, ep, lang):
    """Upload-ready parts for a chatbot: '<tag> <LANG> part N.srt' (each line's source + current subtitle),
    one 'message.txt' to paste with each upload, and an empty answers file. Returns the number of parts."""
    srt = show.srt(ep, lang)
    if not srt.exists():
        print(f"[MISSING] {srt.name}. Make the subtitles first."); return 0
    name, L = core.LANGS.get(lang, lang), lang.upper()
    title = show.profile().get("title") or show.name
    import source
    cast = ", ".join(source.characters(show))
    cast_line = f"Characters in this show, spelled the right way: {cast}.\n" if cast else ""
    subs = core.parse_srt(srt)
    zh, said = core.parse_srt(show.zh_ocr(ep)), core.parse_srt(show.ja_srt(ep))
    d = polish_dir(show)
    d.mkdir(parents=True, exist_ok=True)
    for old in list(d.glob(f"{show.tag(ep)} {L} piece *.txt")) + list(d.glob(f"{show.tag(ep)} {L} part *.srt")):
        old.unlink()
    parts = 0
    for i in range(0, len(subs), POLISH_LINES):
        blocks = []
        for n, (a, z, timing, text) in enumerate(subs[i:i + POLISH_LINES], i + 1):
            lines = []
            if _near(said, a, z):
                lines.append("SAID: " + _near(said, a, z))
            if _near(zh, a, z):
                lines.append("ZH: " + _near(zh, a, z))
            if text and not _cjk(text, lang):
                lines.append(f"{L}: {text}")
            blocks.append(f"{n}\n{timing}\n" + "\n".join(lines or ["-"]) + "\n")
        parts += 1
        (d / f"{show.tag(ep)} {L} part {parts}.srt").write_text("\n".join(blocks), encoding="utf-8")
    message_file(show, ep, lang).write_text(
        f'Please write {name} subtitles for "{title}" from the attached .srt file.\n'
        "Each numbered subtitle in the file has up to three lines:\n"
        "  SAID = what is said (speech recognition, can have small mistakes)\n"
        "  ZH = the Chinese fan subtitle shown on screen (the best guide to the meaning)\n"
        f"  {L} = the current {name} subtitle, if there is one (fix it if needed)\n"
        f"For every number, write one natural, short {name} subtitle. "
        f"Keep people's names as written in the {L} lines, or in Latin letters.\n"
        f"{cast_line}"
        f"Reply ONLY with one line per subtitle, exactly like this:\n#12 | {name} subtitle\n"
        "Keep every number, in order. Do not skip, merge or add any. No other text.\n"
        'If you run out of space, stop after a full line; I will write "continue".\n', encoding="utf-8")
    af = answers_file(show, ep, lang)
    if not af.exists():
        af.write_text("", encoding="utf-8")
    part, msg, fin = f"{show.tag(ep)} {L} part N.srt", message_file(show, ep, lang).name, \
        f"python3 anysub.py finish {ep} --show \"{show.name}\" --lang {lang}"
    print(core.T(f"[POLISH] {parts} part(s) of up to {POLISH_LINES} subtitles in: {d}\n"
                 f"    For each '{part}': upload it to ChatGPT, Gemini or Claude, paste the text of '{msg}', "
                 f"and copy the reply into '{af.name}' (add each reply below the last).\n"
                 f"    Then run: {fin}\n"
                 "    Ran out of free messages? Use another chatbot (ChatGPT, Gemini or Claude) for the next part.",
                 f"[POLISH] {parts} phần (mỗi phần tối đa {POLISH_LINES} câu) trong: {d}\n"
                 f"    Với mỗi file '{part}': tải lên ChatGPT, Gemini hoặc Claude, dán nội dung file '{msg}', "
                 f"rồi chép câu trả lời vào '{af.name}' (câu trả lời sau dán dưới câu trước).\n"
                 f"    Sau đó chạy: {fin}\n"
                 "    Hết lượt miễn phí? Dùng chatbot khác (ChatGPT, Gemini hoặc Claude) cho phần tiếp theo."))
    return parts


ANSWER = re.compile(r"^\s*\**#?\s*(\d+)\s*\**\s*[|:.)\-]\s*(.+?)\s*$")


def import_polish(show, ep, lang):
    """Put the chat AI's answers back. Only good lines are used; everything else keeps the current subtitle.
    Returns True when anything changed, False when nothing did, None when there are no usable answers."""
    srt, af = show.srt(ep, lang), answers_file(show, ep, lang)
    if not srt.exists():
        print(f"[MISSING] {srt.name}"); return None
    if not af.exists() or not af.read_text(encoding="utf-8").strip():
        return None                                   # no answers yet
    subs = core.parse_srt(srt)
    answers, bad = {}, []
    raw = af.read_text(encoding="utf-8")
    for f in sorted(polish_dir(show).glob(f"{show.tag(ep)} {lang.upper()} answers*")):
        if f != af and f.suffix.lower() in (".txt", ".srt"):          # e.g. a downloaded 'answers 2.srt'
            raw += "\n" + f.read_text(encoding="utf-8", errors="replace")
    found = []
    for blk in re.split(r"\n\s*\n", raw):                          # a reply given back as .srt
        ls = [l.strip() for l in blk.strip().splitlines() if l.strip()]
        if len(ls) >= 3 and ls[0].isdigit() and "-->" in ls[1]:
            keep = [l for l in ls[2:] if not re.match(r"^(SAID|ZH)\s*:", l, re.I)]
            if keep:
                found.append((int(ls[0]), " ".join(keep)))
    for line in raw.splitlines():                                    # '#12 | subtitle' lines
        m = ANSWER.match(line)
        if m and "-->" not in line and not line.strip().isdigit():
            found.append((int(m.group(1)), m.group(2)))
    for n, text in found:
        text = re.sub(rf"^(?:{lang.upper()}|{core.LANGS.get(lang, lang)})\s*:\s*", "", text, flags=re.I)
        text = clean_sub(text.split(" | ")[-1])
        if not (1 <= n <= len(subs)) or not text:
            bad.append(n); continue
        old = subs[n - 1][3]
        if _cjk(text, lang) > _cjk(old, lang) or len(text) > 3 * len(old) + 40:
            bad.append(n); continue
        answers[n] = text
    if not answers:
        print(core.T("[POLISH] No usable answers found. Each answer line should look like:  #12 | the subtitle",
                     "[POLISH] Không tìm thấy câu trả lời dùng được. Mỗi dòng trả lời phải có dạng:  #12 | câu phụ đề"))
        return None
    changed = sum(1 for n, t in answers.items() if t != subs[n - 1][3])
    cues = [(a, z, answers.get(n, text)) for n, (a, z, _, text) in enumerate(subs, 1)]
    save_subs(show, ep, lang, episode_mode(show, ep), cues)
    missing = [n for n in range(1, len(subs) + 1) if n not in answers]
    eg = f" (#{missing[0]} - #{missing[-1]})" if missing else ""
    print(core.T(f"[POLISH] {len(answers)} of {len(subs)} lines answered, {changed} changed. "
                 f"{len(missing)} kept as they were{eg}.",
                 f"[POLISH] {len(answers)}/{len(subs)} câu có trả lời, {changed} câu được thay. "
                 f"{len(missing)} câu giữ nguyên{eg}."))
    if bad:
        print(core.T(f"    skipped {len(bad)} answer line(s) that looked wrong: ",
                     f"    bỏ qua {len(bad)} dòng trả lời có vẻ sai: ") + ", ".join(f"#{n}" for n in bad[:12]))
    return changed > 0


def rebuild_ass(show, ep, lang):
    """The .srt was edited (by hand or by a chat AI): rebuild the .ass from it, keeping the look."""
    cues = [(a, z, t) for a, z, _, t in core.parse_srt(show.srt(ep, lang))]
    if cues:
        save_subs(show, ep, lang, episode_mode(show, ep), cues, write_srt=False)
        print(f"[UPDATE] {show.srt(ep, lang).name} was edited -> rebuilt {show.ass(ep, lang).name}")
