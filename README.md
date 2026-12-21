# Caroline

**Share a link from your phone. Your computer turns it into a second brain and AI skill drafts.**

[Türkçe](README.tr.md) · MIT licensed, free to use, change and share.

```text
Phone: Share → "Send to Brain"  (Android: Termux)
        │  (iPhone: iCloud Drive, Android: Syncthing)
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

- A Mac with Python 3.11+ and [pipx](https://pipx.pypa.io) (`brew install pipx && pipx ensurepath`).
- An iPhone on the same Apple account with iCloud Drive on, or an Android phone.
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
`iCloud Drive/Brain Okuma Özetleri/00-Durum.pdf` appears in the Files app with your link on it.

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

**Try it:** open an article in the browser and choose Share → **Termux**. Within a few minutes `Caroline/cards/00-Durum.pdf` appears on the phone with your link on it.

- Termux accepts a bare link only. When an app adds text around the link, copy the link and share that instead.
- If syncing stops, lift the battery restriction for Syncthing in Android settings.
- Wherever `iCloud Drive/Brain Okuma Özetleri` is mentioned below, read `Caroline/cards`.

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
- The Android route above and Windows/Linux are untested. `caroline watch --link-inbox <folder>` works on any folder your phone can sync text files into.
- Small local models may fail the answer checks; the note then waits for the next run.

## Share the brain between computers and agents

[brain-os-starter](https://github.com/kadirtutenn/brain-os-starter) serves a vault like this one to AI agents over MCP.

## Develop

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

Tests never touch your vault or iCloud Drive and never call an AI.
