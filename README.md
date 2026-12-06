# TransScript

**Burned-in subtitles for any video, in Vietnamese (or English, or any language), for free.** Burned-in means the subtitles are drawn onto the picture, so they show in any video player.

Give TransScript a Bilibili or YouTube link, a link from almost any video site, a screen recording, or a whole folder of clips. It listens to the audio, reads any Chinese subtitles already on screen, times every line to the speech, and gets the lines ready for a free chatbot (ChatGPT, Gemini or Claude) to translate. Then it burns the finished subtitles onto the video.

- **Free.** No paid API and no API keys. The free plan of any of those chatbots is enough.
- **Runs on your computer.** Downloading, listening, reading and burning all happen locally.
- **Light.** No local AI model to install, so laptops with 8 GB of RAM work.
- **Fast.** A 24-minute video with no Chinese on screen was ready for translating in about a minute on a MacBook Pro (Apple chip).

> **For personal viewing only.** Respect each site's terms and the rights of the people who made the video. Don't redistribute the output videos.

## How it works

### Default: a free chatbot translates

```mermaid
flowchart TD
    A["1. Get the video"] --> B{"Chinese subs<br/>on screen?"}
    B -- yes --> C["2. OCR + Whisper"]
    B -- no --> D["2. Whisper only"]
    C --> E["3. Time lines to speech"]
    D --> E
    E --> F["4. You: chatbot translates"]
    F --> G["5. finish: burn subtitles"]
```

### Offline option (`--qwen`)

A free local AI (Qwen, run by [Ollama](https://ollama.com)) can translate on your computer instead, with no chatbot. It's slower, makes more mistakes, and needs a 9 GB download and 16 GB of RAM. See [Offline with Qwen](docs/GUIDE.md#offline-with-qwen).

### Good to know

- **Timing follows the voices.** Subtitles appear when people actually speak. The Chinese on screen is used only to get the meaning right.
- **Chinese subtitles get covered.** When the video has burned-in Chinese, a navy bar hides it under your subtitles. Videos without it get plain white text and no box.
- **Each language comes straight from the source.** Vietnamese is never translated from English, so one language's mistakes don't copy into another.
- **Messages speak your language.** If your computer is set to Vietnamese, the Terminal messages are in Vietnamese.

## Before you start

You need:

- **A Mac with an Apple chip.** To check: click the Apple menu (the apple in the top-left corner) → **About This Mac**. The **Chip** line should say *Apple M1*, *M2*, or newer. On Windows, see [Windows](#windows) below.
- About **5 GB of free space** and an internet connection.
- A free account on **ChatGPT** (chatgpt.com), **Gemini** (gemini.google.com) or **Claude** (claude.ai).

### How to use Terminal (read this once)

Terminal is a Mac app where you type commands. Every gray box below is a command.

1. **Open Terminal:** press **Command (⌘) + Space**, type `Terminal`, press **Return**.
2. **Run a command:** click the copy button on a gray box, click inside Terminal, press **⌘ + V** to paste, then press **Return**.
3. **Wait** until the last line in Terminal ends in `%` again. Then run the next command.
4. **Password:** when Terminal asks for a password, type your Mac login password. **Nothing shows while you type. That is normal.** Press **Return**.
5. **Stop a command:** press **Control + C**.

## Install (one time, about 15 minutes)

**1. Install Homebrew** (a free tool that installs the other tools) [Source: [brew.sh](https://brew.sh)]:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Press **Return** when it asks, and type your password. It may also install Apple's "Command Line Tools". This can take 10 minutes.

**2. Turn Homebrew on.** Run these two lines (one after the other):

```bash
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
```

```bash
eval "$(/opt/homebrew/bin/brew shellenv)"
```

**3. Install FFmpeg (for video) and Python:**

```bash
brew install ffmpeg python
```

**4. Install the Python parts:**

```bash
python3 -m pip install --user --break-system-packages "yt-dlp[default,curl-cffi]" ocrmac mlx-whisper requests pypinyin rapidocr_onnxruntime
```

**5. Download TransScript:**

1. At the top of this page, click the green **Code** button → **Download ZIP**.
2. Open **Finder** → **Downloads**. Double-click `TransScript-main.zip` to unzip it. (If you see a `TransScript-main` folder already, your browser unzipped it for you.)
3. Click the new folder `TransScript-main` once, press **Return**, type `subtitles`, press **Return**. It is now named `subtitles`.

**6. Check that it works:**

```bash
cd ~/Downloads/subtitles
```

```bash
python3 anysub.py --help
```

You should see a long help text. If you see `No such file or directory`, check step 5.

### Windows

See the short Vietnamese guide `docs/Hướng dẫn làm phụ đề (Windows).pdf`, or [Windows and Linux](docs/GUIDE.md#windows-and-linux) in the full guide. Windows has not been tested on a real PC yet.

## Make subtitles (every time)

**1. Open Terminal and go to the TransScript folder.** Do this every time you open a new Terminal window:

```bash
cd ~/Downloads/subtitles
```

**2. Start the tool.** Pick the line that matches your video. Replace the link and `My Show` with your own. **Keep the quote marks.** Use a simple show name without accents, like `My Show`.

```bash
python3 anysub.py "https://www.youtube.com/watch?v=..." --show "My Show"
```

- **YouTube, Bilibili or another site:** copy the link from your browser's address bar and paste it between the quote marks.
- **Bilibili in 1080p:** be logged in to bilibili.com in Chrome and add `--browser chrome` at the end. If your Mac asks to use "Chrome Safe Storage", type your password and click **Always Allow**.
- **A video file on your Mac:** type `python3 anysub.py ` (with a space at the end), drag the video from Finder into the Terminal window, then type ` --show "My Show"` and press **Return**.
- **A folder of videos:** same as a file, but drag the folder. The videos become episodes 1, 2, 3… in name order.

**3. Wait.** Messages scroll by. A short video takes a few minutes. The tool is done with its part when it shows **YOUR TURN**. Leave Terminal open.

**4. Open the files for the chatbot:**

```bash
open ~/Subfiles
```

In the window that opens, go to `My Show - Subtitle Files` → `Polish`. You will see files like:

- `My Show EP01 VI part 1.srt` (and `part 2.srt`, … for long videos)
- `My Show EP01 VI message.txt` (the instructions for the chatbot)
- `My Show EP01 VI answers.txt` (empty, for you to fill)

**5. Let the chatbot translate.** For each `part` file:

1. Open ChatGPT, Gemini or Claude in your browser and start a new chat.
2. Attach the `part 1.srt` file: click the **+** or 📎 button in the chat box, or drag the file into it.
3. Double-click `message.txt` to open it. Press **⌘ + A**, then **⌘ + C** to copy all of it. Paste it in the chat box (**⌘ + V**) and send.
4. If the reply stops in the middle, type `continue` and send.
5. Copy the whole reply (use the copy button under it). Double-click `answers.txt`, click at the very end, paste with **⌘ + V**, and save with **⌘ + S**.
6. Do the same for `part 2.srt`, and so on. Paste each new reply **below** the last one in the same `answers.txt`.

If the chatbot gives you a file instead of text, download it, rename it `My Show EP01 VI answers 2.srt` (your show name and episode), and put it in the same `Polish` folder.

Only upload the `.srt` files. Never upload a `.ass` file.

**6. Finish.** Go back to Terminal. The **YOUR TURN** message shows the exact command in its step 3. Copy it and run it. It looks like this:

```bash
python3 anysub.py finish 1 --show "My Show"
```

The `1` is the episode number. Lines the chatbot didn't answer keep their text. Answers that look wrong are skipped.

**7. Watch your video:**

```bash
open ~/Subfiles/"My Show - Vietnamese Sub"
```

Double-click the video in that folder.

### If something goes wrong

| You see | Do this |
|---|---|
| `command not found: brew` | Do Install step 2 again, then close Terminal and open it again. |
| `No module named ...` | Do Install step 4 again. |
| `can't open file ... anysub.py` | Run `cd ~/Downloads/subtitles` first (Make subtitles step 1). |
| `More than one show` | Add `--show "My Show"` to the end of the command. |
| `[WAITING] … no chat-AI answers yet` | `answers.txt` is empty or not saved. Do step 5, then run the finish command again. |
| Anything else | See [Troubleshooting](docs/GUIDE.md#troubleshooting) in the full guide. |

## Handy options

Add these at the end of the command in step 2, with a space before each.

| Option | What it does |
|---|---|
| `--lang en` / `en,vi` | English subtitles, or both (Vietnamese is the default) |
| `--mode audio` | Listen only, skip looking for Chinese on screen |
| `--cast "https://mydramalist.com/..."` | Read the show's character names once, so they're spelled right |
| `--browser chrome` | Use your browser login (Bilibili 1080p, members-only videos) |
| `--force` | Redo an episode that's already done |
| `--ui vi` / `en` | Language of the Terminal messages (default: your computer's) |
| `--qwen` | Translate on your computer first with Qwen through Ollama (optional, offline, slower) |
| `--skip-polish` | With `--qwen`: no chatbot step, burn Qwen's version right away |

Every option, the show profile, one-step-at-a-time commands and troubleshooting are in the **[full guide](docs/GUIDE.md)**.

## Known limits

- Only burned-in **Chinese** subtitles are detected. Videos with other burned-in captions use the listen-only path.
- Whisper writes names by sound, so it can misspell them. `--cast` with the MyDramaList link fixes most of this.
- Not yet tested on a real Windows PC.
- Sites with copy protection (Netflix and other paid streaming) can't be downloaded.

## Built with

[yt-dlp](https://github.com/yt-dlp/yt-dlp) · [curl_cffi](https://github.com/lexiforest/curl_cffi) · [FFmpeg](https://ffmpeg.org) · [ocrmac](https://github.com/straussmaximilian/ocrmac) · [RapidOCR](https://github.com/RapidAI/RapidOCR) · [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [pypinyin](https://github.com/mozillazg/python-pinyin) · optional [Ollama](https://ollama.com) + [Qwen2.5](https://github.com/QwenLM/Qwen2.5)
