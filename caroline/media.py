"""Media to text: posts whose substance is a carousel, a reel or a photo stop being empty.

Public posts only, all without logging in to anything:
  reel      yt-dlp downloads the video; ffmpeg gives the audio and a few frames
  carousel  yt-dlp metadata lists every slide with a public image URL
  X         FxTwitter lists photo URLs (stored by the importer in `media_urls`)
The model then reads images and listens to audio. Rules learned the hard way: name every file explicitly in the prompt
(otherwise the model runs a shell command, which headless mode denies and returns nothing), ask for the original
language, forbid invention, and scrub creator handles (Rule 7). Only small JPEGs are kept; video and audio are deleted.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from caroline import curate as C
from caroline import model
from caroline.phone_links import INSTAGRAM_RE, TWITTER_RE, YTDLP, fetch_twitter_thread, vault_notes
from caroline.words import t as word

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
MAX_SLIDES, MAX_FRAMES, MAX_SECONDS, MAX_VIDEO_MB = 20, 6, 900, 60  # 20 = Instagram's carousel maximum
MEDIA_REASONS = ("caption_only", "photos_only", "image_asset", "transcript_unavailable")
SLEEP = 2.0  # seconds between notes: public content, polite pace
MIN_TEXT = 150  # characters read from media that count as "recovered"
HANDLE_RE = re.compile(r"(?<![\w/])@[A-Za-z0-9_.]{2,}")  # creator handles never enter the vault (Rule 7)
AskMedia = Callable[[str, Path], str]


@dataclass
class Collected:
    files: list[Path] = field(default_factory=list)  # images (slides, frames) and audio, relative to the work folder
    caption: str = ""
    kind: str = ""  # carousel | reel | photos | image
    error: str = ""


# ---------- collecting ----------

def ytdlp_json(url: str) -> list[dict]:
    p = subprocess.run([YTDLP, "--skip-download", "--ignore-no-formats-error", "--no-warnings", "--dump-json", url], capture_output=True, text=True, timeout=120)
    return [json.loads(line) for line in p.stdout.splitlines() if line.lstrip().startswith("{")]


def download_image(url: str, dest: Path) -> bool:
    try:
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read(12_000_000)
    except Exception:  # noqa: BLE001 - one dead image must not lose the rest
        return False
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":  # Instagram serves some slides as WEBP: convert to JPEG (smaller, universally readable)
        raw = dest.with_suffix(".webp")
        raw.write_bytes(data)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(raw), "-q:v", "4", str(dest)], capture_output=True)
        raw.unlink(missing_ok=True)
        return dest.is_file() and dest.stat().st_size > 500
    if data[:3] != b"\xff\xd8\xff" and data[:4] != b"\x89PNG":
        return False
    dest.write_bytes(data)
    return True


def best_image(entry: dict) -> str:
    thumbs = sorted(entry.get("thumbnails") or [], key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))
    return (thumbs[-1].get("url") if thumbs else "") or entry.get("thumbnail") or ""


def video_to_media(video: Path, out: Path) -> list[Path]:
    """Audio (mono, small) and evenly spaced frames from a downloaded video."""
    files: list[Path] = []
    dur = float(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True).stdout.strip() or 0)
    audio = out / "audio.mp3"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", "-t", str(MAX_SECONDS), str(audio)], capture_output=True)
    if audio.is_file() and audio.stat().st_size > 2000:
        files.append(audio)
    for i in range(MAX_FRAMES):
        frame = out / f"frame{i + 1}.jpg"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{dur * (i + 0.5) / MAX_FRAMES:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=720:-2", "-q:v", "5", str(frame)], capture_output=True)
        if frame.is_file() and frame.stat().st_size > 1000:
            files.append(frame)
    return files


def collect(url: str, media_urls: list[str], folder: Path) -> Collected:
    """Public content only. Instagram carousel: slide URLs from metadata. Instagram reel: video, then audio and frames."""
    folder.mkdir(parents=True, exist_ok=True)
    got = Collected()
    if INSTAGRAM_RE.search(url):
        clean = INSTAGRAM_RE.search(url).group(0)
        clean = clean if clean.startswith("http") else "https://" + clean
        items = ytdlp_json(clean)
        got.caption = next((i.get("description") for i in items if i.get("description")), "") or ""
        if len(items) > 1:  # carousel: one entry per slide
            got.kind = "carousel"
            for n, entry in enumerate(items[:MAX_SLIDES], 1):
                dest = folder / f"slide{n}.jpg"
                if best_image(entry) and download_image(best_image(entry), dest):
                    got.files.append(dest)
        else:
            got.kind = "reel"
            # "duration<=?N": the "?" lets a video with an unknown duration through (Instagram reports none before download);
            # the size cap still bounds it. Without the "?", every reel was skipped as "does not pass filter".
            args = [YTDLP, "-o", str(folder / "video.%(ext)s"), "--no-warnings", "--max-filesize", f"{MAX_VIDEO_MB}M", "--match-filter", f"duration<=?{MAX_SECONDS}", clean]
            p = subprocess.run(args, capture_output=True, text=True, timeout=600)
            video = next(iter(sorted(folder.glob("video.*"))), None)
            if video:
                got.files += video_to_media(video, folder)
                video.unlink(missing_ok=True)  # the video itself is never kept
            elif items and best_image(items[0]) and download_image(best_image(items[0]), folder / "slide1.jpg"):
                got.files.append(folder / "slide1.jpg")
            else:
                got.error = f"reel_not_downloadable: {p.stderr.strip()[-120:]}"
    if TWITTER_RE.search(url) and not media_urls:  # notes captured before photo URLs were stored: ask FxTwitter again
        try:
            media_urls = list(fetch_twitter_thread(url).media)
        except Exception:  # noqa: BLE001 - no photos is a normal outcome
            media_urls = []
    for n, u in enumerate(media_urls[:MAX_SLIDES], 1):
        dest = folder / f"photo{n}.jpg"
        if download_image(u, dest):
            got.files.append(dest)
            got.kind = got.kind or "photos"
    if not got.files and not got.error:
        got.error = "no_media_found"
    return got


# ---------- reading ----------

def prompt_for(batch: dict[str, Collected]) -> str:
    names = [f"{nid}/{f.name}" for nid, c in batch.items() for f in c.files]
    return ("Şu dosyaları sırayla aç (komut çalıştırma, yalnızca dosyaları görüntüle veya dinle): " + ", ".join(names) + ".\n"
            "Görseller sosyal medya gönderisi slaytları veya video kareleri, .mp3 dosyaları konuşma sesi. "
            "Her GÖRSEL için görselde okunabilen tüm metni, ORİJİNAL DİLİNDE (çevirme) ve olduğu gibi çıkar. "
            "Okunabilir yazı yoksa has_text=false ve text boş olsun, ASLA yazı uydurma, görseli tarif etme. "
            "Her SES için konuşulanı konuşulan dilde yazıya dök, anlaşılmayan yeri uydurma. "
            "Kişi adı veya @kullanıcı adı yazma. Yalnızca JSON döndür: "
            '{"files":[{"file":"n1/slide1.jpg","has_text":true,"text":"..."},{"file":"n1/audio.mp3","has_text":true,"text":"transkript"}]}')


def read_batch(batch: dict[str, Collected], folder: Path, ask: AskMedia) -> dict[str, list[dict]]:
    out = C.extract(ask(prompt_for(batch), folder))
    by: dict[str, list[dict]] = {nid: [] for nid in batch}
    for row in out.get("files", []):
        nid = str(row.get("file", "")).split("/", 1)[0]
        if nid in by:
            text = HANDLE_RE.sub("", str(row.get("text") or "")).strip() if row.get("has_text", True) else ""
            by[nid].append({"file": str(row["file"]).split("/", 1)[-1], "text": text})
    return by


def label(row: dict) -> str:
    kind = word("Slayt") if row["file"].startswith(("slide", "photo")) else word("Kare")
    return f"{kind} {re.sub(r'[^0-9]', '', row['file'])}".strip()


def sections(rows: list[dict], caption: str = "") -> str:
    out = []
    images = [r for r in rows if r["text"] and not r["file"].endswith(".mp3")]
    audio = [r for r in rows if r["text"] and r["file"].endswith(".mp3")]
    if images:
        out.append(word("## Görsellerden okunan metin") + "\n\n" + "\n\n".join(f"### {label(r)}\n{r['text']}" for r in images))
    if audio:
        out.append(word("## Konuşma metni") + "\n\n" + "\n\n".join(r["text"] for r in audio))
    return "\n\n".join(out)


def fm_drop(text: str, key: str) -> str:
    return re.sub(rf"(?m)^{re.escape(key)}:.*\n", "", text, count=1)


# ---------- orchestration ----------

def candidates(store: Path) -> list[Path]:
    found = []
    for p in sorted(vault_notes(store)):
        r = C.rel(store, p)
        if r.startswith(("_to_delete/", "Reports/", "Reading/")):
            continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        if not C.is_capture(t) or C.fm_get(t[:3500], "media_at") or re.search(r"^fetch_status:\s*(pending|failed)\s*$", t[:3000], re.M):
            continue
        needs = r.startswith("Archive/EmptyCapture/") or (C.fm_get(t[:3500], "capture_status") == "partial" and C.fm_get(t[:3500], "capture_reason") in MEDIA_REASONS)
        if needs:
            found.append(p)
    return found


def recover(store: Path, ask: AskMedia = model.ask_media, collector: Callable = collect, run: str = "", limit: int | None = None, per_call: int = 4) -> dict:
    """Read the media of every note that needs it, write the text into the note, and send recovered notes back to Inbox/."""
    run = run or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    todo = candidates(store)[:limit]
    stats = {"candidates": len(todo), "recovered": 0, "unreadable": 0, "no_media": 0, "errors": {}}
    for i in range(0, len(todo), per_call):
        chunk = todo[i:i + per_call]
        with tempfile.TemporaryDirectory() as tmp:
            work, batch, notes = Path(tmp), {}, {}
            for j, p in enumerate(chunk):
                t = p.read_text(encoding="utf-8")
                nid = f"n{j}"
                media_urls = json.loads(C.fm_get(t, "media_urls") or "[]")
                time.sleep(SLEEP if j or i else 0)
                try:
                    got = collector((C.shared_of(t) or [C.fm_get(t, "source_url")])[0], media_urls, work / nid)
                except Exception as exc:  # noqa: BLE001 - one bad link must not stop the batch
                    got = Collected(error=f"{type(exc).__name__}: {str(exc)[:100]}")
                if got.files:
                    batch[nid] = got
                    notes[nid] = p
                else:
                    stats["no_media"] += 1
                    stats["errors"][C.rel(store, p)] = got.error
                    mark(store, p, "no_media", run, got.error)
            if not batch:
                continue
            try:
                rows = read_batch(batch, work, ask)
            except Exception as exc:  # noqa: BLE001 - the model failed: leave the notes for the next run
                for nid, p in notes.items():
                    stats["errors"][C.rel(store, p)] = f"model: {str(exc)[:100]}"
                continue
            for nid, p in notes.items():
                text_block = sections(rows.get(nid, []), batch[nid].caption)
                usable = sum(len(r["text"]) for r in rows.get(nid, []))
                keep_assets(store, p, batch[nid], work / nid)
                apply(store, p, text_block, usable, run)
                stats["recovered" if usable >= MIN_TEXT else "unreadable"] += 1
    C.log(store, event="media", **{k: v for k, v in stats.items() if k != "errors"}, errors=len(stats["errors"]))
    return stats


def mark(store: Path, note: Path, status: str, run: str, reason: str) -> None:
    note.write_text(C.fm_set(note.read_text(encoding="utf-8"), media_at=dt.datetime.now().isoformat(timespec="seconds"), media_status=status, media_reason=reason[:120]), encoding="utf-8")


def keep_assets(store: Path, note: Path, got: Collected, folder: Path) -> None:
    """Small JPEG copies only (link rot insurance); audio and video are not kept."""
    imgs = [f for f in got.files if f.suffix == ".jpg" and (folder / f.name).is_file()]
    if not imgs:
        return
    dest = store / "Assets" / note.stem
    dest.mkdir(parents=True, exist_ok=True)
    for f in imgs:
        shutil.copy2(folder / f.name, dest / f.name)


def apply(store: Path, note: Path, block: str, usable: int, run: str) -> None:
    text = note.read_text(encoding="utf-8")
    recovered = usable >= MIN_TEXT
    if block:
        text = re.sub(r"(?s)\n## (Görsellerden okunan metin|Konuşma metni|Text read from images|Spoken text).*?(?=\n## Processing notes|\Z)", "", text)
        marker = "\n## Processing notes"
        text = text.replace(marker, "\n" + block + "\n" + marker, 1) if marker in text else text.rstrip() + "\n\n" + block + "\n"
    text = C.fm_set(text, media_at=dt.datetime.now().isoformat(timespec="seconds"), media_status="read" if recovered else "unreadable",
                    capture_status="full" if recovered else "partial", capture_reason="media_read" if recovered else "media_unreadable")
    for stale in ("enriched_version", "enriched_at", "triage_action", "triage_confidence", "topic", "form", "promoted_to"):
        text = fm_drop(text, stale)  # the earlier analysis saw an empty post; it must be redone on the real content
    text = re.sub(re.escape(C.BEGIN) + r".*?" + re.escape(C.END) + r"\n?", "", text, flags=re.S)
    if recovered and C.rel(store, note).startswith("Archive/") and not (store / "Inbox" / note.name).exists():
        C.relocate(store, note, "Inbox", text, run)  # back to the front of the line: curate enriches and routes it
    else:
        note.write_text(text, encoding="utf-8")
