# TransScript

**Burned-in subtitles for any video, in Vietnamese (or English, or any language), for free.**

Give anysub a Bilibili or YouTube link, a link from almost any video site, a screen recording, or a whole folder of clips. It listens to the audio, reads any Chinese subtitles already on screen, times every line to the speech, and gets the lines ready for a free chatbot (ChatGPT, Gemini or Claude) to translate. Then it burns the finished subtitles onto the video.

- **Free.** No paid API and no API keys. The free plan of any of those chatbots is enough.
- **Runs on your computer.** Downloading, listening, reading and burning all happen locally.
- **Light.** No local AI model to install, so laptops with 8 GB of RAM work.
- **Fast.** A 24-minute video with no Chinese on screen was ready for translating in about a minute on a MacBook Pro (Apple chip).

> **For personal viewing only.** Respect each site's terms and the rights of the people who made the video. Don't redistribute the output videos.

## How it works

### Default: a free chatbot translates

```mermaid
flowchart TD
    A["1. Get the video<br/>link, file or folder"] --> B{"Chinese subtitles<br/>on screen?"}
    B -- yes --> C["2a. Read + listen<br/>OCR reads the Chinese<br/>Whisper hears the voices"]
    B -- no --> D["2b. Listen only<br/>Whisper hears the voices"]
    C --> E["3. Time each line to the speech<br/>+ character names from MyDramaList"]
    D --> E
    E --> F["4. You: upload the .srt parts<br/>to ChatGPT, Gemini or Claude"]
    F --> G["5. finish: burn the subtitles<br/>onto the video"]
```

### Offline: everything on your computer (`--qwen`)

No chatbot, no internet needed after the video is downloaded. A free local AI (Qwen, run by [Ollama](https://ollama.com)) translates on your own computer instead. It's slower and makes more mistakes than the chatbots, and it needs a 9 GB download and 16 GB of RAM or more.

```mermaid
flowchart TD
    A["1. Get the video<br/>link, file or folder"] --> B{"Chinese subtitles<br/>on screen?"}
    B -- yes --> C["2a. Read + listen<br/>OCR + Whisper"]
    B -- no --> D["2b. Listen only<br/>Whisper"]
    C --> E["3. Time each line to the speech"]
    D --> E
    E --> F["4. Qwen translates<br/>on your computer"]
    F --> G["Qwen checks its own work<br/>names, meaning, he/she"]
    G -- "--skip-polish" --> I["5. Burn the subtitles<br/>onto the video"]
    G -. "optional: polish with a chatbot" .-> H["Upload the .srt parts<br/>to ChatGPT, Gemini or Claude"]
    H -.-> I
```

```bash
brew install ollama && brew services start ollama && ollama pull qwen2.5:14b   # once
python3 anysub.py "https://www.youtube.com/watch?v=..." --show "My Show" --qwen --skip-polish
```

Leave out `--skip-polish` to stop at YOUR TURN anyway: the chatbot then fixes Qwen's lines instead of starting from nothing. Any other Ollama model works too: set `"model"` in the show's profile.

### Good to know

- **Timing follows the voices.** Subtitles appear when people actually speak. The Chinese on screen is used only to get the meaning right.
- **Chinese subtitles get covered.** When the video has burned-in Chinese, a navy bar hides it under your subtitles. Videos without it get plain white text and no box.
- **Each language comes straight from the source.** Vietnamese is never translated from English, so one language's mistakes don't copy into another.
- **Messages speak your language.** If your computer is set to Vietnamese, the Terminal messages are in Vietnamese.

## Install (macOS, Apple chip)

You need Python 3.10+ and [Homebrew](https://brew.sh).

```bash
brew install ffmpeg
python3 -m pip install --user --break-system-packages \
  "yt-dlp[default,curl-cffi]" ocrmac mlx-whisper requests pypinyin rapidocr_onnxruntime
```

Then download this repository (green **Code** button → **Download ZIP**), unzip it, and open Terminal in that folder.

**Windows:** see [Windows and Linux](docs/GUIDE.md#windows-and-linux) in the full guide, or the short Vietnamese guide `docs/Hướng dẫn làm phụ đề (Windows).pdf`. Windows support has not been tested on a real PC yet.

## Use it

```bash
# A Bilibili episode (add --browser chrome for 1080p, logged in to bilibili.com)
python3 anysub.py "https://www.bilibili.com/video/BV.../?p=3" --show "My Show" --browser chrome

# A YouTube video or playlist, or a link from almost any other site
python3 anysub.py "https://www.youtube.com/watch?v=..." --show "My Show"

# A file or a whole folder on your computer
python3 anysub.py ~/Desktop/"Screen Recording.mov" --show "My Clip"
python3 anysub.py ~/Movies/clips/ --show "My Clips"
```

The run stops with **YOUR TURN**. In `~/Subfiles/My Show - Subtitle Files/Polish/`:

1. Upload `part 1.srt` to ChatGPT, Gemini or Claude, and paste the text of `message.txt`.
2. Copy the reply into `answers.txt`. Do the same for each part, each reply below the last.
3. Finish:

```bash
python3 anysub.py finish 1 --show "My Show"
```

Your video is in `~/Subfiles/My Show - Vietnamese Sub/`.

Upload only the `.srt` files, never the `.ass` file. Lines the chatbot didn't answer keep their current text, and answers that look wrong are skipped.

## Handy options

| Option | What it does |
|---|---|
| `--lang en` / `en,vi` | English subtitles, or both (Vietnamese is the default) |
| `--mode audio` | Listen only, skip looking for Chinese on screen |
| `--cast "https://mydramalist.com/..."` | Read the show's character names once, so they're spelled right |
| `--browser chrome` | Use your browser login (Bilibili 1080p, members-only videos) |
| `--force` | Redo an episode that's already done |
| `--ui vi` / `en` | Language of the Terminal messages (default: your computer's) |
| `--qwen` | Translate on your computer first with Qwen through Ollama (optional, offline, slower) |

Every option, the show profile, one-step-at-a-time commands and troubleshooting are in the **[full guide](docs/GUIDE.md)**.

## Files

| File | What it does |
|---|---|
| `anysub.py` | The only file you run: options, steps, burning the subtitles |
| `source.py` | Step 1: downloads links (Bilibili, YouTube, other sites) and imports files and folders |
| `extract.py` | Step 2: reads burned-in Chinese (OCR) and listens to the audio (Whisper) |
| `translate.py` | Step 3: times the lines, prepares the chatbot files, reads the answers back |
| `docs/GUIDE.md` | The full guide |

Keep the four `.py` files in the same folder.

## Known limits

- Only burned-in **Chinese** subtitles are detected. Videos with other burned-in captions use the listen-only path.
- Whisper writes names by sound, so it can misspell them. `--cast` with the MyDramaList link fixes most of this.
- Not yet tested on a real Windows PC.
- Sites with copy protection (Netflix and other paid streaming) can't be downloaded.

## Built with

[yt-dlp](https://github.com/yt-dlp/yt-dlp) · [curl_cffi](https://github.com/lexiforest/curl_cffi) · [FFmpeg](https://ffmpeg.org) · [ocrmac](https://github.com/straussmaximilian/ocrmac) · [RapidOCR](https://github.com/RapidAI/RapidOCR) · [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [pypinyin](https://github.com/mozillazg/python-pinyin) · optional [Ollama](https://ollama.com) + [Qwen2.5](https://github.com/QwenLM/Qwen2.5)
