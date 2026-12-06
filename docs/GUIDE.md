# TransScript — full guide

The short version, with step-by-step setup for beginners, is in the [README](../README.md). This page has every option, the show profile, Windows/Linux setup and troubleshooting. TransScript is the project; `anysub.py` is the command you run.

Give it **any video**: a Bilibili link, a YouTube link (or any of the ~1,800 sites yt-dlp supports), a screen recording, a clip you cut, or a whole folder of videos. It makes **Vietnamese** subtitles by default (or English, or both, or another language) and burns them onto the video. The original audio is kept.

Everything runs on your own computer. **Free: no paid API, no API keys.**

> **For personal viewing only.** Respect each site's terms and the rights holders. Do not redistribute output videos.

---

## How it works

You only ever run **`anysub.py`**. It does 5 steps (step 4 is you):

| Step | What happens | Code |
|---|---|---|
| 1. **Get** | Downloads the link, or imports the file/folder. Converts to mp4 only when needed. | `source.py` |
| 2. **Subtitles** | `--mode both` (default): a quick check looks for **burned-in Chinese**. **Found:** OCR reads it **and** Whisper listens; then a **gap check** looks again (whole picture) wherever people talk but no Chinese was read. **Not found:** Whisper only. `--mode audio`: Whisper only. | `extract.py` |
| 3. **Prepare** | Each line is **timed to the speech** (when people actually talk). The tool writes upload-ready `.srt` parts: what is said + the Chinese on screen at that moment (+ the character names from MyDramaList, `--cast`). | `translate.py` |
| 4. **Translate (you)** | Upload the parts to a free chatbot (ChatGPT, Gemini or Claude), save the replies, run `finish`. | — |
| 5. **Burn** | Draws the subtitles onto the video (fast Mac hardware encoder). A navy bar hides the burned-in Chinese whenever it is on screen. | `anysub.py` |

Each language is made from the original Chinese/Japanese — Vietnamese is **not** translated from English, so a mistake in one language does not copy into another.

**Optional: `--qwen`.** A local AI (Qwen, through Ollama) translates first, on your computer, then checks its own work. It is slower and not needed for good subtitles. Use it to work offline, to have a backup when the free chatbot runs out of messages, or with `--skip-polish` (no chatbot at all).

---

## How to use Terminal

Terminal is a Mac app where you type commands. Every gray box in the README and this guide is a command.

1. **Open Terminal:** press **Command (⌘) + Space**, type `Terminal`, press **Return**.
2. **Run a command:** click the copy button on a gray box, click inside Terminal, press **⌘ + V** to paste, then press **Return**.
3. **Wait** until the last line in Terminal ends in `%` again. Then run the next command.
4. **Password:** when Terminal asks for a password, type your Mac login password. **Nothing shows while you type. That is normal.** Press **Return**.
5. **Stop a command:** press **Control + C**.

---

## Requirements

- **macOS on Apple Silicon** (tested: MacBook Pro M5, 32 GB). Windows and Linux: see [Windows and Linux](#windows-and-linux).
- Python 3.10+, Homebrew (https://brew.sh)
- ~2 GB for Whisper, plus space for videos (+ ~10 GB only if you use `--qwen`)
- A free ChatGPT, Gemini or Claude account
- For Bilibili 1080p: be logged in to bilibili.com in Chrome

## Install

Run each line in Terminal:

```bash
# 1. System tools (Python 3.10+ too: the Mac's built-in python3 is older)
brew install ffmpeg python

# 2. Python packages
python3 -m pip install --user --break-system-packages \
  "yt-dlp[default,curl-cffi]" ocrmac mlx-whisper requests pypinyin

# 3. (Optional) second OCR reader for lines Apple's OCR misses
python3 -m pip install --user --break-system-packages rapidocr_onnxruntime

# (Steps 2 and 3 together are the same as the one install line in the README.)

# 4. Make user-installed commands work (one time only)
echo "export PATH=\"$(python3 -m site --user-base)/bin:\$PATH\"" >> ~/.zshrc
source ~/.zshrc
```

Check it:

```bash
ffmpeg -version | head -1
yt-dlp --version
python3 -c "import ocrmac, mlx_whisper, requests; print('python ok')"
```

### Optional: Qwen (only for `--qwen`)

```bash
brew install ollama
brew services start ollama
ollama pull qwen2.5:14b     # ~9 GB; needs 16 GB RAM or more
```

---

## Quick start

Download the repository (green **Code** button → **Download ZIP**), unzip it, rename the folder to `subtitles`, and move it to Downloads. Then:

```bash
cd ~/Downloads/subtitles     # the folder with anysub.py
```

```bash
# Bilibili (one part, or a whole series if the link has no ?p=)
python3 anysub.py "https://www.bilibili.com/video/BVxxxxxxxxxx/?p=3" --show "My Show" --browser chrome

# YouTube video or playlist (or any site yt-dlp supports)
python3 anysub.py "https://www.youtube.com/watch?v=XXXXXXXXXXX" --show "My Show"

# Screen recording or a clip you cut (.mov .mkv .webm .avi .ts .flv ...)
python3 anysub.py ~/Desktop/"Screen Recording.mov" --show "My Clip"

# A whole folder of videos -> EP01, EP02, ... in name order
python3 anysub.py ~/Movies/clips/ --show "My Clips"

# A list file: one link or file path per line, optional episode number after it
python3 anysub.py --list ~/Subfiles/todo.txt --show "My Show"

# Episodes you already downloaded
python3 anysub.py 2-10 --show "My Show"
```

Leave out `--show` and the file name, folder name or video title is used.

Watch the result:

```bash
open ~/Subfiles/"My Show - Vietnamese Sub"/"My Show EP01 (VI sub).mp4"
```

---

## Options

| Option | What it does | Default |
|---|---|---|
| `--lang vi` / `en` / `en,vi` / `es` ... | Subtitle language(s). Each is translated straight from the source. | `vi` (or `"lang"` in the show profile) |
| `--mode both` | Burned-in Chinese (OCR) + audio for names. Switches to audio if no Chinese is found. | ✓ |
| `--mode audio` | Audio only (Whisper). For videos with no Chinese subs. | |
| `--mode ocr` | Always read the Chinese, skip the quick check. | |
| `--qwen` | Qwen (Ollama) translates first on your computer. Offline, slower. Needs the optional Qwen setup in Install. | off |
| `--no-check` | With `--qwen`: skip Qwen's check pass (about 2× faster, more mistakes). | check is on |
| `--skip-polish` | No chatbot step: Qwen translates and the video is made right away. Needs the Qwen setup. | stop at YOUR TURN |
| `--force` | Redo episodes that are already done. | |
| `--ep 12` | Episode number for one link/file (first number for a folder). | next free number |
| `--quality 720` | Max download height: `480`, `720`, `1080`. | `1080` |
| `--browser chrome` | Use your browser login (`chrome`, `safari`, `firefox`). Needed for Bilibili 1080p and members-only videos. | |
| `--ui vi` / `en` | Language of the messages in Terminal. | your computer's language |
| `--cast LINK` | MyDramaList link of the show. Reads the character names once and saves them in the show profile. | |
| `--list FILE` | Text file: one link or file path per line, optional episode number after it. | |

Episodes: `5`, `2-10`, `1,3,7`, or `all` (every downloaded episode).

---

## One step at a time

Every step can also be run by itself:

```bash
python3 anysub.py get "<link, file or folder>" --show "X"   # 1. download / import only (Ollama not needed)
python3 anysub.py detect 3 --show "X"                       #    burned-in Chinese subs or not?
python3 anysub.py ocr 3 --show "X"                          # 2. read the Chinese      (--force to redo)
python3 anysub.py whisper 3 --show "X"                      # 2. listen to the audio   (--force to redo)
python3 anysub.py gaps 3 --show "X"                         # 2. look again where people talk but no Chinese was read
python3 anysub.py translate 3 --show "X" --lang vi          # 3. Qwen translate + check, no burn (needs the Qwen setup)
python3 anysub.py polish 3 --show "X" --lang vi             # 4. make the chatbot files again (part N.srt, message.txt)
python3 anysub.py finish 3 --show "X" --lang vi             # 5. put the chatbot answers in and burn
python3 anysub.py fix 3 --show "X" --lang vi                #    apply profile "fixes", re-burn if anything changed
python3 anysub.py burn 3 --show "X" --lang vi               # 5. burn again (an edited .srt or .ass is picked up)
```

What to re-run after a change:

| You changed… | Run |
|---|---|
| The `.srt` or `.ass` file by hand | `burn N` |
| `fixes` in the profile | `fix N` |
| `names`, `notes`, `safe_fixes`, `title`, `model` | `translate N`, then `fix N` (or just `N --force` for everything) |
| OCR settings (`ocr_*`) | `ocr N --force`, then `translate N`, then `burn N` |

> `translate` **overwrites hand edits** in the `.srt`/`.ass` (a backup goes to `_Work/… .srt.bak`). Put repeat fixes in the profile `fixes` instead.

---

## Step 4: translate with ChatGPT, Gemini or Claude (free chat, by hand)

The run stops at **YOUR TURN** and leaves these in `<Show> - Subtitle Files/Polish/`:

- `<Show> EP01 VI part 1.srt`, `part 2.srt`, ... (up to 100 subtitles each: what was said, the Chinese, the current Vietnamese)
- `<Show> EP01 VI message.txt` (the instructions for the chatbot)
- `<Show> EP01 VI answers.txt` (empty, for the replies)

For each part: upload the `.srt` to ChatGPT, Gemini or Claude, paste the text of `message.txt`, copy the reply into `answers.txt` (one below the other). A reply downloaded as a file can also be saved in the same folder as `<Show> EP01 VI answers 2.srt`. Never upload the `.ass` file: it holds styling code, and the tool rebuilds it.

```bash
python3 anysub.py finish 3 --show "My Show"     # puts the good answers in (only good lines) and burns
```

- Every line needs an answer. Lines the chatbot didn't answer stay in the original language (such as Japanese or Chinese); answers that look wrong are skipped and listed.
- By default the chatbot translates everything, from what was said and the Chinese.
- To have Qwen translate first on your computer, add `--qwen`. No chatbot at all: `--qwen --skip-polish`. Both need the optional Qwen setup in Install.
- **Weak computer (8 GB RAM):** works as is. If Whisper is slow, use a smaller one: `SUBFILES_WHISPER=small`.

---

## Offline with Qwen

No chatbot, no internet needed after the video is downloaded. A free local AI (Qwen, run by [Ollama](https://ollama.com)) translates on your own computer instead. It's slower and makes more mistakes than the chatbots, and it needs a 9 GB download and 16 GB of RAM or more (see [Optional: Qwen](#optional-qwen-only-for---qwen) in Install).

```mermaid
flowchart TD
    A["1. Get the video"] --> B{"Chinese subs<br/>on screen?"}
    B -- yes --> C["2. OCR + Whisper"]
    B -- no --> D["2. Whisper only"]
    C --> E["3. Time lines to speech"]
    D --> E
    E --> F["4. Qwen translates<br/>and checks itself"]
    F -- "--skip-polish" --> G["5. finish: burn subtitles"]
    F -. "optional" .-> H["You: chatbot polishes"]
    H -.-> G
```

```bash
brew install ollama && brew services start ollama && ollama pull qwen2.5:14b   # once
python3 anysub.py "https://www.youtube.com/watch?v=..." --show "My Show" --qwen --skip-polish   # no chatbot step
```

Leave out `--skip-polish` to stop at YOUR TURN anyway: the chatbot then fixes Qwen's lines instead of starting from nothing. Any other Ollama model works too: set `"model"` in the show's profile.

---

## Files

| File | What it does |
|---|---|
| `anysub.py` | The only file you run: options, steps, burning the subtitles |
| `source.py` | Step 1: downloads links (Bilibili, YouTube, other sites) and imports files and folders |
| `extract.py` | Step 2: reads burned-in Chinese (OCR) and listens to the audio (Whisper) |
| `translate.py` | Step 3: times the lines, prepares the chatbot files, reads the answers back |
| `docs/GUIDE.md` | This guide |
| `docs/Hướng dẫn làm phụ đề (Windows).pdf` | Short Windows guide in Vietnamese |

Keep the four `.py` files in the same folder. TransScript is the project; `anysub.py` is the command you run.

---

## Folders

Everything goes in `~/Subfiles/` (change with `export SUBFILES_ROOT=/other/path`; the old names `~/SubDone` and `~/BiliEN` still work).

```
~/Subfiles/
├── <Show> - Chinese Sub (raw)/   <Show> EP01 (CN sub).mp4 or (raw).mp4   ← the video
├── <Show> - Subtitle Files/      <Show> EP01 VI.srt / VI.ass
│                                 <Show> EP01 EN.srt / EN.ass             (with --lang en)
│                                 <Show> EP01 JA (whisper).srt            ← audio transcript (any language)
├── <Show> - Vietnamese Sub/      <Show> EP01 (VI sub).mp4                ← finished video
├── <Show> - English Sub/         <Show> EP01 (EN sub).mp4                (with --lang en)
└── _Work/                        <Show> profile.json                     ← show settings
                                  EP01 ZH ocr.srt, words.json, mode.txt, lang.txt, run_all.log, backups
```

Running the same file, folder or link again **skips** what is already done (`_Work/<Show> sources.json`).

---

## Show profile

`_Work/<Show> profile.json` is made on the first run. Open it with `open -e ~/Subfiles/_Work/"<Show> profile.json"`.

| Key | What it is | Example |
|---|---|---|
| `title` | Show title, given to the AI | `"the Japanese medical comedy \"Doctor-Y\""` |
| `lang` | Default language(s) for this show | `"vi"`, `"en"`, `"en,vi"` |
| `mode` | `"both"`, `"audio"` or `"ocr"` | `"both"` |
| `translator` | `"chatbot"`: the step 4 chatbot translates. `"qwen"`: Qwen translates first (same as `--qwen`) | `"chatbot"` |
| `whisper` | `"turbo"` (fast) or `"large-v3"` (a little more accurate, much slower) | `"turbo"` |
| `cast_link` | MyDramaList link (`--cast` fills it in) | `""` |
| `check` | With Qwen: AI check pass on/off | `true` |
| `polish` | Stop at YOUR TURN for the chatbot step (`false` = same as `--skip-polish`) | `true` |
| `timing` | `"audio"`: lines appear when people speak, Chinese only helps the meaning. `"chinese"`: lines follow the Chinese captions (old way) | `"audio"` |
| `cover_chinese` | Navy bar over the burned-in Chinese whenever it is on screen | `true` |
| `ocr_fps` | Frames read per second. Higher = fewer missed short lines, slower | `4` |
| `audio_lang` | Spoken language for Whisper, or `"auto"` | `"ja"` |
| `model` | Ollama model that translates | `"qwen2.5:14b"` |
| `check_model` | Model for the check pass (`""` = same). A different model catches more. | `"llama3.1:8b"` |
| `notes` | Extra translation rules, one string each | `"未知子 = Michiko (a name)."` |
| `names` | Regex of what the audio says → name as written | `"秀樹\|ひでき": "Hideki"` |
| `safe_fixes` | Regex swaps on every line, per language | `{"vi": [["\\bHideo\\b", "Hideki"]]}` |
| `fixes` | Text swaps before burning, per language | `{"vi": {"Cổng Lớn": "Daimon"}, "en": {"Big Gate": "Daimon"}}` |
| `box_padding` | Space around the text in the box | `0.15` |
| `ocr_area` | Where the Chinese is: `[top, bottom, left, right]`; `null` = bottom strip | `[0.74, 0.95, 0.0, 1.0]` |
| `ocr_text_height` | Keep only text this tall (skips big captions and logos) | `[0.045, 0.085]` |
| `ocr_min_width` | Skip text narrower than this (logos) | `0.10` |
| `ocr_lang` | `["zh-Hant"]` Traditional, `["zh-Hans"]` Simplified | `["zh-Hant", "zh-Hans"]` |
| `ocr_top` | Look for subs at the top during end credits | `true` |
| `ocr_ignore` | Regex of background words to cut out | `"株式会社\|kuraray"` |

Older profiles keep working: `audio_only: false` = `mode: "ocr"`, `audio_only: true` = `mode: "audio"`, and plain `fixes` / `safe_fixes` (not split by language) apply to English only.

**Optional subtitle style:** save an Aegisub style as `_Work/<Show> style.ass` and new subtitles use it automatically.

---

## Getting names right

**Easiest: give the MyDramaList link once.** Free, no key, no account.

```bash
python3 anysub.py --show "My Show" --cast "https://mydramalist.com/12345-my-show"
```

1. The tool opens the show's **Cast** page and saves every character name in `_Work/<Show> profile.json`.
2. From then on, every translation (Qwen and the step 4 chatbot message) gets the list: *"Characters in this show, spelled the right way: …"*.
3. Chinese names in the subtitles are matched to the list by sound (林婉清 → Lin Wan Qing). This needs `pypinyin` (in the install line).
4. Your own `names` in the profile always win.
5. If MyDramaList can't be read (site changed or blocked), the run just goes on without it.

You can also put the link with the first run: `python3 anysub.py "<video link>" --show "My Show" --cast "<MyDramaList link>"`.

### With an AI assistant

Chinese subs write Japanese names in Chinese characters, so the AI can guess the reading wrong (秀树 → "Hideo" instead of "Hideki"). The check pass catches many of these when the name is in the profile `names`. To fill in `names` and `notes`, give this to an AI assistant that can read your files (e.g. Claude with `~/Subfiles` connected):

> Fill in `~/Subfiles/_Work/<Show> profile.json` for `<Show>`. Use `_Work/<Show> EP01 ZH ocr.srt` (Chinese) and `<Show> - Subtitle Files/<Show> EP01 JA (whisper).srt` (audio). Add the show title, every main character's name (what the audio says → name as written), and notes for anything the subtitles got wrong. Then run `python3 anysub.py 1 --show "<Show>" --force`.

To fix single lines you noticed while watching:

> Fix these lines in `<Show>` (`<Show> EP07 VI.ass`), then run `python3 anysub.py burn 7 --show "<Show>"`:
> - EP07 at 12:34 — says "…", should be "…"
> If the same mistake can happen in other episodes, add it to `fixes` in the profile too.

---

## Notes

- Burned-in subtitles are only **detected for Chinese**. Videos with burned-in English or Japanese-only captions go the audio path.
- A video with burned-in Chinese but **no sound**: names come from the Chinese only. No subs and no sound: nothing to translate (`[FAIL]`).
- The OCR path is usually **more accurate** than audio only: the fan-made Chinese gives the meaning, the audio gives the timing and names.
- **OCR coverage report:** each episode prints how much of the speech has Chinese (e.g. "OCR covers 96% of the speech; found 3 more lines; 2 spoken stretches still have no Chinese"). The times without Chinese are listed and saved in `_Work/<Show> EPNN gaps.json`.
- **Not missing Chinese:** 4 frames a second, small text is enlarged, Apple's OCR and RapidOCR both read weak frames, and the gap check re-reads the whole picture where speech has no Chinese. Install RapidOCR (Install step 3) for the best result.
- With `--lang en,vi`, each language is translated and checked separately, so it takes about twice as long.
- YouTube changes often. If a link fails, update yt-dlp first: `python3 -m pip install -U --user --break-system-packages "yt-dlp[default,curl-cffi]"`.
- Bilibili blocks you (every CDN fails, ~509-byte files)? Wait 1–2 hours, update yt-dlp, run the same command again (done episodes are skipped).


---

## Windows and Linux

The scripts pick the right tools by themselves:

| Stage | Mac | Windows / Linux |
|---|---|---|
| OCR (`extract.py`) | Apple Vision (`ocrmac`) | RapidOCR (`rapidocr_onnxruntime`) |
| Audio (`extract.py`) | `mlx-whisper` | `faster-whisper` (NVIDIA GPU if you have one, else CPU) |
| Download, translate, burn | same | same |

> Not yet tested on a real Windows PC. Without an NVIDIA GPU, Whisper is slow. For a faster test: `SUBFILES_WHISPER=small`.

### Windows — Option A: WSL2 (recommended)

WSL2 runs Ubuntu inside Windows. Then every command in this guide works as written, using the Linux column below.

1. Open **PowerShell as Administrator**. Run:

```powershell
wsl --install
```

2. Restart the PC. Open **Ubuntu** from the Start menu. Make a username and password.
3. In Ubuntu, run:

```bash
sudo apt update && sudo apt install -y ffmpeg python3-pip git
# optional, only for --qwen:  curl -fsSL https://ollama.com/install.sh | sh && ollama pull qwen2.5:14b
python3 -m pip install --user --break-system-packages \
  "yt-dlp[default,curl-cffi]" rapidocr_onnxruntime faster-whisper requests pypinyin
cd ~/subtitles     # the folder with anysub.py
mkdir -p ~/Subfiles
```

4. Use `--browser firefox` when downloading (see the Chrome note below).
5. Your videos are in `\\wsl$\Ubuntu\home\<you>\Subfiles` in File Explorer.

### Windows — Option B: native (PowerShell)

1. Install tools:

```powershell
winget install Python.Python.3.12 Gyan.FFmpeg Git.Git
# optional, only for --qwen:  winget install Ollama.Ollama   (then: ollama pull qwen2.5:14b)
```

2. Close and reopen PowerShell. Then:

```powershell
py -m pip install "yt-dlp[default,curl-cffi]" rapidocr_onnxruntime faster-whisper requests pypinyin
cd $HOME\Downloads\subtitles   # the folder with anysub.py
mkdir $HOME\Subfiles
```

3. Set variables (PowerShell syntax):

```powershell
$SHOW = "Doctor Y"
$URL  = "https://www.bilibili.com/video/BVxxxxxxxxxx/"
```

4. Run the same steps with `py` instead of `python3`:

```powershell
py anysub.py get "$URL" --show "$SHOW" --browser firefox
py anysub.py 1 --show "$SHOW"
py anysub.py 2-10 --show "$SHOW"
```

### Linux

```bash
sudo apt install -y ffmpeg python3-pip
# optional, only for --qwen:  curl -fsSL https://ollama.com/install.sh | sh && ollama pull qwen2.5:14b
python3 -m pip install --user --break-system-packages \
  "yt-dlp[default,curl-cffi]" rapidocr_onnxruntime faster-whisper requests pypinyin
```

### Command swaps

| macOS | Linux / WSL2 | Windows (PowerShell) |
|---|---|---|
| `brew install ffmpeg ollama` | `sudo apt install ffmpeg` + Ollama script | `winget install Gyan.FFmpeg Ollama.Ollama` |
| `brew services start ollama` | `sudo systemctl start ollama` or `ollama serve` | Ollama starts with Windows (tray icon) |
| `python3` | `python3` | `py` |
| `SHOW="Doctor Y"` | same | `$SHOW = "Doctor Y"` |
| `~/Subfiles` | `~/Subfiles` | `$HOME\Subfiles` |
| `open video.mp4` | `xdg-open video.mp4` | `start video.mp4` |
| `open -e file` | `nano file` | `notepad file` |
| `caffeinate -i cmd` | `systemd-inhibit cmd` | Settings → System → Power → Sleep: Never |
| `grep -E "FAIL\|ERROR" file` | same | `Select-String "FAIL\|ERROR" file` |
| `--browser chrome` | `--browser chrome` or `firefox` | `--browser firefox` |
| `~/.zshrc` | `~/.bashrc` | — |

### Notes

- **Chrome login on Windows:** newer Chrome encrypts cookies so yt-dlp often can't read them. Log in to bilibili.com in **Firefox** and use `--browser firefox`.
- **Whisper size:** default `turbo` (fast). `"whisper": "large-v3"` in the profile is a little more accurate and much slower. Smaller: `SUBFILES_WHISPER=small` (Linux/WSL) or `$env:SUBFILES_WHISPER="small"` (PowerShell).
- **First run downloads models:** RapidOCR (small) and Whisper turbo (~1.6 GB).
- **NVIDIA GPU:** `faster-whisper` uses it automatically if CUDA 12 + cuDNN are installed. Otherwise it uses the CPU.

---

## If something goes wrong

| You see | Do this |
|---|---|
| `command not found: brew` | Do README Install step 2 again, then close Terminal and open it again. |
| `No module named ...` | Do README Install step 4 again. |
| `can't open file ... anysub.py` | Run `cd ~/Downloads/subtitles` first (README, Make subtitles step 1). |
| `More than one show` | Add `--show "My Show"` to the end of the command. |
| `[WAITING] … no chat-AI answers yet` | `answers.txt` is empty or not saved. Do README Make subtitles step 5, then run the finish command again. |
| Anything else | See [Troubleshooting](#troubleshooting) below. |

## Troubleshooting

| Problem | Fix |
|---|---|
| `Ollama is not running` | Only with `--qwen`: `brew services start ollama`. Or leave out `--qwen`. |
| `More than one show … Add --show` | Add `--show "Name"` |
| `[MISSING] …mp4` | Download/import first, or check the file name (`EP01`, 2 digits) |
| `[UNTRANSLATED]` in the log | Garbled OCR or unknown name, kept in the source language. Fix it by hand or with an AI assistant (see above). |
| Check pass changed something wrong | Add the right text to `fixes`, or run with `--no-check` |
| `zsh: command not found: pip` | Use `python3 -m pip ...` |
| `externally-managed-environment` | Add `--user --break-system-packages` |
| `command not found: mlx_whisper` | Do Install step 4 (PATH) |
| `No OCR found` | Mac: `pip install ocrmac`. Windows/Linux: `pip install rapidocr_onnxruntime` |
| `No Whisper found` | Mac: `pip install mlx-whisper`. Windows/Linux: `pip install faster-whisper` |
| Detected "no burned-in subs" but there are | Run with `--mode ocr`, and set `ocr_area` in the profile if the subs are not at the bottom |
| HTTP 567 from Bilibili | Bilibili firewall. The script tries other CDN mirrors by itself. |
| Only 480p/720p from Bilibili | Add `--browser chrome` and be logged in to bilibili.com in Chrome |
| End credits show up as subtitles | Re-run `ocr N --force` (subs at the top during credits are detected) |
| Channel watermark in subs | Usually dropped by itself; else add the text to `ocr_ignore` and `ocr N --force` |
| Terminal shows `heredoc>` / `zsh: no matches found` | Ctrl+C. Put links and names with spaces in quotes. |

## Known issues / to-do

1. The cover bar can hide credits at the bottom of the picture.
2. If Whisper splits speech oddly (fast talk, music), set `"timing": "chinese"` in the profile.
3. Burned-in subtitle detection is Chinese only.
4. No pause between Bilibili downloads; big batches can get rate-limited.
5. Not yet tested on a real Windows PC.
6. Folder name `<Show> - Chinese Sub (raw)` and file name `JA (whisper).srt` are kept for old shows, even when the video has no Chinese or the audio is not Japanese.

---

## References

- yt-dlp: https://github.com/yt-dlp/yt-dlp (HTTP 567 / impersonation: issue #17847)
- curl_cffi: https://github.com/lexiforest/curl_cffi
- ocrmac: https://github.com/straussmaximilian/ocrmac
- RapidOCR: https://github.com/RapidAI/RapidOCR
- mlx-whisper: https://github.com/ml-explore/mlx-examples/tree/main/whisper
- faster-whisper: https://github.com/SYSTRAN/faster-whisper
- Ollama: https://ollama.com
- Qwen2.5: https://github.com/QwenLM/Qwen2.5
- FFmpeg filters: https://ffmpeg.org/ffmpeg-filters.html
- ASS override tags: https://aegisub.org/docs/latest/ass_tags/
- Bilibili's exact rate limits: unknown.
