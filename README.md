# Caroline

**Share a link from your phone. Your computer turns it into a second brain and AI skill drafts.**

[![tests](https://github.com/kadirtutenn/caroline/actions/workflows/tests.yml/badge.svg)](https://github.com/kadirtutenn/caroline/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

[Türkçe](README.tr.md) · [Install](#install) · [Connect the phone](#connect-the-phone) · [Use it from an AI agent](#use-it-from-an-ai-agent-mcp) · [Architecture](#architecture) · [Privacy](#privacy)

![A link shared from a phone is fetched, filed and distilled on the Mac, then comes back to the phone as a one-minute reading card](docs/images/hero-en.png)

<sub>The phones are drawn; the text on the card is what Caroline really wrote for [this post](https://jvns.ca/blog/2022/12/08/a-debugging-manifesto/).</sub>

You save links to read later and never do. Caroline reads them for you and gives back four things:

| | What you get |
|---|---|
| **Reading card** | One minute to read, sent back to the phone as a PDF |
| **Note** | Summarised, deduplicated and filed under a topic |
| **Knowledge** | One line per tool or idea, linked to its source |
| **Skill draft** | When the source teaches a repeatable method, a draft you can turn into a Claude Code skill |

Everything is plain Markdown in a folder you own. [Open it with Obsidian](#browse-it-in-obsidian), or [let an AI agent search it](#use-it-from-an-ai-agent-mcp).

## A real run

Six links in one go. `agy` filed five of them and wrote four cards and a skill draft, in 55 seconds and two AI calls (making the PDFs not included).
The sixth site did not respond, so Caroline kept the link to try again:

| Reading card | Status page |
|---|---|
| ![Reading card with the sections What is it, How does it work and What is in it for you](docs/images/card-en.png) | ![Status page listing the links, their topics, which cards are ready and one link that could not be fetched](docs/images/status-en.png) |

## Browse it in Obsidian

Choose **Open folder as vault** in [Obsidian](https://obsidian.md) and pick `~/Caroline`. This is the vault from the run above:

![Obsidian with the vault folders on the left and a filed note open: summary, key points, names, the questions it answers and a link to the source](docs/images/obsidian.png)

Notes link to their source, topic and card, so the graph fills in by itself. This is a vault in daily use, with 1,129 connected notes:

![Obsidian graph with clusters of blue, orange, green and pink dots](docs/images/obsidian-graph.png)

<sub>Blue: knowledge · orange: reading cards · green: skills · pink: hobbies. Colours were set in Obsidian's graph settings.</sub>

## Requirements

- A Mac with Python 3.11+ and [pipx](https://pipx.pypa.io) (`brew install pipx && pipx ensurepath`).
- An iPhone on the same Apple account with iCloud Drive on, or an Android phone.
- One AI engine: [Claude Code](https://claude.com/claude-code) (`claude`), Antigravity (`agy`), or any command that reads a prompt on stdin, such as a local Ollama model.
- Optional: `ffmpeg`, for reading reels and videos.

## Install

```sh
pipx install git+https://github.com/kadirtutenn/caroline.git
echo 'export CAROLINE_LANG=English' >> ~/.zprofile && source ~/.zprofile
caroline init
```

The second line switches notes, cards and folder names to English; the default is Turkish. Set it before the first run, because files that already exist are not renamed.

`init` creates the vault (`~/Caroline`), the two iCloud folders, and downloads the Chromium build used to make PDFs.
It prints which AI engine it found.

Keep the vault out of `Desktop`, `Documents` and `Downloads`: macOS blocks background programs from reading those.

## Connect the phone

Run `caroline init` on the Mac first; it creates the folder the phone writes to. Then follow the section for your phone.

### iPhone

The iPhone and the Mac must use the same Apple account, with iCloud Drive on in both.

1. Open the **Shortcuts** app, tap **+** to create a shortcut and name it `Send to Brain`.
2. In its **ⓘ** (Details) screen, turn on **Show in Share Sheet**. In the input row that appears at the top, leave only **URLs** and **Safari web pages** selected.
3. Add the **Text** action and put the **Shortcut Input** variable in it.
4. Below it, add **Append to Text File** and fill it in:
   - What to append: the **Text** from the previous step
   - **Folder**: `Brain-Link-Inbox` in iCloud Drive
   - **File Path**: `links.txt` (created if it does not exist)
   - **Make New Line**: on
5. Start the background service on the Mac:

```sh
caroline install
```

**Try it:** open an article in Safari and choose Share → `Send to Brain`. If the iPhone asks for permission the first time, allow it. Within a few minutes
`iCloud Drive/Brain Reading Cards/00-Status.pdf` appears in the Files app with your link on it.

Screenshots and files need no shortcut: use Share → **Save to Files** and pick `iCloud Drive/Brain-File-Inbox`.

### Android

No iCloud needed: Termux writes the link into a folder, Syncthing carries the folder to the Mac and brings the PDFs back.
This route has not been tried on a real Android phone yet; reports are welcome.

1. On the phone, install [Termux](https://f-droid.org/packages/com.termux/) and [Syncthing-Fork](https://f-droid.org/packages/com.github.catfriend1.syncthingfork/) from F-Droid.
2. Open Termux, run this and grant the storage permission it asks for:

```sh
termux-setup-storage
```

3. After granting it, paste this into Termux. It creates the folders and the small script that saves a shared link:

```sh
mkdir -p ~/bin ~/storage/shared/Caroline/links ~/storage/shared/Caroline/files ~/storage/shared/Caroline/cards
cat > ~/bin/termux-url-opener <<'EOF'
#!/data/data/com.termux/files/usr/bin/sh
printf '%s\n' "$1" >> ~/storage/shared/Caroline/links/links.txt
EOF
chmod +x ~/bin/termux-url-opener
```

4. Install Syncthing on the Mac, then open `http://127.0.0.1:8384` in a browser:

```sh
brew install syncthing && brew services start syncthing
```

5. Pair the two devices: in Syncthing on the phone, add a device and enter the Mac's device ID (the page on the Mac also shows it as a QR code). Accept the request on the Mac.
6. In Syncthing on the phone, add the `Caroline` folder from internal storage and share it with the Mac. When the Mac asks to accept the folder, set its path to `~/CarolinePhone`.
7. Start Caroline on the Mac with that folder:

```sh
export CAROLINE_READING_DIR=~/CarolinePhone/cards
caroline init --link-inbox ~/CarolinePhone/links --file-inbox ~/CarolinePhone/files
caroline install --link-inbox ~/CarolinePhone/links --file-inbox ~/CarolinePhone/files
```

**Try it:** open an article in the browser and choose Share → **Termux**. Within a few minutes `Caroline/cards/00-Status.pdf` appears on the phone with your link on it.

- Termux accepts a bare link only. When an app adds text around the link, copy the link and share that instead.
- If syncing stops, lift the battery restriction for Syncthing in Android settings.
- Wherever `iCloud Drive/Brain Reading Cards` is mentioned below, read `Caroline/cards`.

### If a link does not arrive

1. Is the Mac on and online? The Mac does the work; links sent while it is off wait in line.
2. Did the link reach the Mac? On the Mac, open `iCloud Drive/Brain-Link-Inbox/links.txt` (iPhone) or `~/CarolinePhone/links/links.txt` (Android). If the link is not there, the problem is on the phone or in syncing.
3. If the link is in the file, the problem is on the Mac: see the logs in `~/Library/Logs/Caroline`.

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

Open `iCloud Drive/Brain Reading Cards` in the Files app:

| Item | What it does |
|---|---|
| `00-Status.pdf` | Status page: what arrived, what became of it, new skill drafts, answers |
| `21 December/…pdf` | Reading cards, filed by the day you sent the link |
| `Read/` | Drag a PDF here to mark it as read |
| `Questions.txt` | Write `K012 does it work on Windows?` and the answer appears on the next status page, taken only from that source |

## From draft to working skill

Drafts land in `Skills/Drafts/<name>.md`. A draft is **what the source claims, not something that was tested**. Read it, try it once,
and if it helps, make it a Claude Code skill by saving it as `~/.claude/skills/<name>/SKILL.md` with this header:

```markdown
---
name: <name>
description: <when to use it>
---
```

Do not skip the reading step: drafts are written from web pages you did not write.

## Use it from an AI agent (MCP)

[brain-os-starter](https://github.com/kadirtutenn/brain-os-starter) is a small MCP server for a vault like this one. Your agent asks a question and gets back the matching notes, with the file each one came from:

![The agent calls brain_context with a question about debugging; the vault answers with two notes and a skill draft, each with its file path](docs/images/mcp.png)

<sub>A real answer from the vault above, shortened.</sub>

Run this on the Mac. It makes a token, adds the server to Claude Code and starts it; keep the window open while you use it:

```sh
git clone https://github.com/kadirtutenn/brain-os-starter.git && cd brain-os-starter
TOKEN="$(openssl rand -hex 32)"
( umask 077; mkdir -p ~/.brain-runtime; echo "sha256\$$(printf '%s' "$TOKEN" | shasum -a 256 | cut -d' ' -f1):me:user" > ~/.brain-runtime/caroline.tokens )
claude mcp add --scope user --transport http caroline http://127.0.0.1:8848/mcp --header "Authorization: Bearer $TOKEN"
BRAIN_STORE_PATH=~/Caroline BRAIN_TOKEN_FILE=~/.brain-runtime/caroline.tokens mcp/install.sh --run
```

Then ask Claude Code something like *"Search my vault: how should I debug a bug I am stuck on?"*

| Tool | What it does |
|---|---|
| `brain_context` | Finds the notes that match a question, within a size limit |
| `brain_expand` | Opens more of a note that was found |
| `search` | Lists matching notes with a one-line description |

Any MCP client that can connect to an HTTP server with a header can use the same address. The server listens only on your Mac.
It also has tools that write to the vault, and notes contain text from web pages, so connect only agents you trust.

## Architecture

Caroline is a chain of small stages around a folder of Markdown files. Caroline itself has no server and no database.

![The phone shares a link; on the Mac it passes through watcher, phone_links, media, curate, reading, questions and phone, which work on a vault of Markdown files; cards return to the phone. Media, curate, reading and questions ask the AI engine.](docs/images/architecture-en.png)

Each stage stands alone: if one fails, the others still run and the notes wait for the next run.

### How a note is stored

One link becomes one Markdown file. It starts with a header in the [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) (OKF), an open convention for knowledge kept as Markdown, so other tools can read your vault without Caroline:

![A real note in three parts: a header with type, description, tags, source, topic and decision; a summary written by the AI; and the source link with the fetched text](docs/images/note-en.png)

`type` says what kind of file it is. Notes that came from a shared link keep `Inbox`, wherever they are filed.

The other files point at that note, so every fact, card and skill draft can be traced back to its source:

![The note in the middle; the ledger, topic index, facts page, reading card and skill draft point at it. Taxonomy and backups sit below](docs/images/vault-en.png)

Two things differ from OKF: links use Obsidian's `[[note]]` form, and `index.md` lists notes in that form too.

### What happens when things go wrong

Shared pages are untrusted text, and AI answers can be wrong. The code assumes both.

| Risk | What Caroline does |
|---|---|
| A page hides instructions for the AI | The AI runs in a temporary folder and is not given the vault. `claude` also runs with every tool turned off. |
| A page carries HTML or scripts | HTML and images are off when the PDF is made. |
| The AI answers badly | Filing and card answers are checked for allowed topics, required sections and length. A bad card is retried once, then skipped. |
| The AI files a note in the wrong place | A copy goes to `.curate/backups` before a note is rewritten or moved. Notes are moved, never deleted. |
| A site does not respond | The link is kept and tried up to three times, at least an hour apart. |

### How it learns

![Moving a note teaches Caroline by example. When five or more notes fit no topic, the AI drafts one, and it is added only if 80 percent of them land in it and 90 percent of old examples stay put.](docs/images/learning-en.png)

- **Topics are data**, not code. The starter list is `caroline/topics.seed.json`; your vault gets its own `Taxonomy/topics.json` once it changes.
- **At most three topics** are added in a week, and every decision is written to `Taxonomy/learning.jsonl`.

### Where things live

```text
~/Caroline
├─ Inbox/               links that just arrived
├─ Knowledge/<topic>/   filed notes, plus _Facts.md with one line per fact
├─ Hobbies/<topic>/     the same, for everything that is not work
├─ Reading/Digests/     the reading cards as Markdown
├─ Skills/Drafts/       skill drafts
├─ Taxonomy/            topics, examples and the decision log
└─ .curate/backups/     copies taken before a change
```

| Read this file | To understand |
|---|---|
| [`pipeline.py`](caroline/pipeline.py) | the order of the stages |
| [`phone_links.py`](caroline/phone_links.py) | how each kind of link is fetched |
| [`curate.py`](caroline/curate.py) | filing, learning and new topics |
| [`reading.py`](caroline/reading.py) | cards, facts and skill drafts |
| [`model.py`](caroline/model.py) | the only place that talks to an AI; add an engine here |

## Settings

| Variable | Meaning | Default |
|---|---|---|
| `BRAIN_STORE_PATH` | Vault folder | `~/Caroline` |
| `CAROLINE_MODEL_CMD` | Your own AI command, e.g. `ollama run <model>` | first of `agy`, `claude` |
| `CAROLINE_LANG` | Language of notes and cards. Anything other than `Turkish` gives English headings and file names | `Turkish` |
| `CAROLINE_READING_DIR` | Where PDFs go | `iCloud Drive/Brain Reading Cards` |

`caroline install` stores the `CAROLINE_*` values that are set at that moment; run it again after changing one.

## Privacy

- The vault stays on your computer. Caroline has no server and no telemetry.
- The text of each captured page **is sent to the AI engine you choose**. Use a local model if you do not want that. Usage counts against your own plan.
- X links are read through the public [FxTwitter](https://github.com/FxEmbed/FxEmbed) API; Instagram captions through `yt-dlp`, without logging in. Respect each site's terms.
- Do not push your vault to a public repository.

## Limits

- Only `agy` reads images and audio for now. With other engines, image-only posts keep just their caption.
- The Android route above and Windows/Linux are untested. `caroline watch --link-inbox <folder>` works on any folder your phone can sync text files into.
- A link that arrives while Caroline is busy may wait until the next change in the folder; `caroline run` picks it up.
- Small local models may fail the answer checks; the note then waits for the next run.

## Develop

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

Tests never touch your vault or iCloud Drive and never call an AI.
