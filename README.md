# Caroline

**Share a link from your phone. Your computer turns it into a second brain and AI skill drafts.**

[Türkçe](README.tr.md) · MIT licensed, free to use, change and share.

```text
iPhone: Share → "Send to Brain"
        │  (iCloud Drive folder)
        ▼
Mac: Caroline fetches the page, post, thread or transcript
        │
        ├─ note           summarised, deduplicated, filed under a topic
        ├─ reading card   one minute to read, sent back to the phone as a PDF
        ├─ knowledge      one line per tool or idea, with its source
        └─ skill draft    when the source teaches a repeatable method
```

Everything is plain Markdown in a folder you own. Open it with Obsidian, or point any AI agent at it.

## Requirements

- A Mac with Python 3.11+ and iCloud Drive. An iPhone on the same Apple account.
- One AI engine: [Claude Code](https://claude.com/claude-code) (`claude`), Antigravity (`agy`), or any command that reads a prompt on stdin, such as a local Ollama model.
- Optional: `ffmpeg`, for reading reels and videos.

## Install

```sh
pipx install git+https://github.com/kadirtutenn/caroline.git
caroline init
```

`init` creates the vault (`~/Caroline`), the two iCloud folders, and downloads the Chromium build used to make PDFs.
It prints which AI engine it found.

Keep the vault out of `Desktop`, `Documents` and `Downloads`: macOS blocks background programs from reading those.

## Connect the phone

In the iPhone **Shortcuts** app, create a shortcut named `Send to Brain`:

1. In its details, turn on **Show in Share Sheet** and accept **URLs** and **Safari web pages**.
2. Add **Text** and put **Shortcut Input** in it.
3. Add **Append to Text File** and set the file to `Brain-Link-Inbox/links.txt` in iCloud Drive.

Now use Share → `Send to Brain` in any app. For screenshots and files, save them to `iCloud Drive/Brain-File-Inbox`.

## Run

```sh
caroline run --dry-run   # how many notes are waiting; changes nothing, calls no AI
caroline run             # process everything once
caroline install         # keep running in the background
caroline uninstall       # remove the background service
```

While the background service is installed, the Mac stays awake when plugged in, so links do not wait for hours.
Logs are in `~/Library/Logs/Caroline`.

## Read and answer from the phone

Open `iCloud Drive/Brain Okuma Özetleri` in the Files app:

| Item | What it does |
|---|---|
| `00-Durum.pdf` | Status page: what arrived, what became of it, new skill drafts, answers |
| `21 Aralık/…pdf` | Reading cards, filed by the day you sent the link |
| `Okunanlar/` | Drag a PDF here to mark it as read |
| `Sorular.txt` | Write `K012 does it work on Windows?` and the answer appears on the next status page, taken only from that source |

## From draft to working skill

Drafts land in `Skills/Taslak/<name>.md`. A draft is **what the source claims, not something that was tested**. Read it, try it once,
and if it helps, make it a Claude Code skill by saving it as `~/.claude/skills/<name>/SKILL.md` with this header:

```markdown
---
name: <name>
description: <when to use it>
---
```

Do not skip the reading step: drafts are written from web pages you did not write.

## How the brain learns

- **Topics are data**, not code. The starter list is `caroline/topics.seed.json`; your vault gets its own `Taxonomy/topics.json` once it changes.
- **Move a note to another topic folder** and Caroline treats it as a correction and uses it as an example from then on.
- **New topics** are added only when at least five notes need one and old notes still land where they did. `caroline rollback` undoes the last one.
- **The AI is never trusted**: answers are validated, invalid ones are rejected, and notes are backed up in `.curate/backups` before they are rewritten or moved. Nothing is deleted.

## Settings

| Variable | Meaning | Default |
|---|---|---|
| `BRAIN_STORE_PATH` | Vault folder | `~/Caroline` |
| `CAROLINE_MODEL_CMD` | Your own AI command, e.g. `ollama run <model>` | first of `agy`, `claude` |
| `CAROLINE_LANG` | Language of summaries and cards | `Turkish` |
| `CAROLINE_READING_DIR` | Where PDFs go | `iCloud Drive/Brain Okuma Özetleri` |

`caroline install` stores the `CAROLINE_*` values that are set at that moment; run it again after changing one.
Section headings, folder names and the status page are Turkish for now. Pull requests are welcome.

## Privacy

- The vault stays on your computer. Caroline has no server and no telemetry.
- The text of each captured page **is sent to the AI engine you choose**. Use a local model if you do not want that. Usage counts against your own plan.
- X links are read through the public [FxTwitter](https://github.com/FxEmbed/FxEmbed) API; Instagram captions through `yt-dlp`, without logging in. Respect each site's terms.
- Do not push your vault to a public repository.

## Limits

- Only `agy` reads images and audio for now. With other engines, image-only posts keep just their caption.
- Android and Windows/Linux are untested. `caroline watch --link-inbox <folder>` works on any folder your phone can sync text files into, so a tool like Syncthing should do.
- Small local models may fail the answer checks; the note then waits for the next run.

## Share the brain between computers and agents

[brain-os-starter](https://github.com/kadirtutenn/brain-os-starter) serves a vault like this one to AI agents over MCP.

## Develop

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

Tests never touch your vault or iCloud Drive and never call an AI.
