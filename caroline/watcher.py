"""Poll the phone inbox folders and run the whole pipeline when something arrives."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from caroline.phone_links import import_links


def default_icloud_root() -> Path:
    return Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs"


def default_shortcuts_root() -> Path:
    return Path.home() / "Library" / "Mobile Documents" / "iCloud~is~workflow~my~workflows" / "Documents"


def candidate_link_inboxes(specified: Path | None = None) -> list[Path]:
    if specified:
        return [specified]
    candidates = [
        default_shortcuts_root() / "Brain-Link-Inbox",
        default_icloud_root() / "Brain-Link-Inbox",
    ]
    return [p for p in candidates if p.exists()]


def candidate_file_inboxes(specified: Path | None = None) -> list[Path]:
    if specified:
        return [specified]
    candidates = [
        default_shortcuts_root() / "Brain-File-Inbox",
        default_icloud_root() / "Brain-File-Inbox",
    ]
    return [p for p in candidates if p.exists()]


def nudge_icloud(paths: list[Path]) -> None:
    """Ask iCloud to fetch pending edits now. macOS notices a phone edit within a minute but then
    waits ~10+ minutes to download it; `brctl download` pulls it in seconds. No-op elsewhere."""
    for root in paths:
        try:
            subprocess.run(["brctl", "download", str(root)], capture_output=True, timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            return  # no brctl (not macOS) or it hung: the plain mtime check still works


def snapshot(paths: list[Path]) -> dict[str, int]:
    state: dict[str, int] = {}
    for root in paths:
        root = root.expanduser()
        if not root.exists():
            continue
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        for path in files:
            try:
                stat = path.stat()
            except OSError:
                continue
            state[str(path)] = stat.st_mtime_ns ^ stat.st_size
    return state


def run_once(store: Path, link_inbox: Path | None = None, file_inbox: Path | None = None) -> dict[str, object]:
    results: dict[str, object] = {"ok": True}
    for l_inbox in candidate_link_inboxes(link_inbox):
        if l_inbox.exists():
            key = f"links_{l_inbox.parent.name}_{l_inbox.name}"
            results[key] = import_links(l_inbox, store)
    for f_inbox in candidate_file_inboxes(file_inbox):
        if f_inbox.exists():
            key = f"files_{f_inbox.parent.name}_{f_inbox.name}"
            results[key] = import_files(f_inbox, store)
    # The curator dedupes, summarises and routes; a failure there never breaks the import.
    try:
        from caroline import pipeline
        report = pipeline.run(store)
        results["curate"] = {"ok": report.get("ok", True), **{k: report[k] for k in ("enriched", "duplicates", "corrections", "proposal", "reading", "questions", "phone", "model_tokens") if k in report}}
    except Exception as exc:  # noqa: BLE001 - keep importing even when the model is unreachable
        results["curate"] = {"ok": True, "skipped": str(exc)}
    results["ok"] = all(value.get("ok", True) for value in results.values() if isinstance(value, dict))
    return results



IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def import_image(path: Path, store: Path) -> str | None:
    """A shared screenshot becomes a note whose picture media.py reads (the fallback for posts we cannot fetch).
    The image is kept under Assets/<stem>/; that copy is also what marks the file as already imported."""
    stem = "screenshot-" + (re.sub(r"[^a-z0-9]+", "-", path.stem.lower()).strip("-") or "image")
    assets = store / "Assets" / stem
    if assets.exists():
        return None
    assets.mkdir(parents=True)
    image = assets / (path.stem + ".jpg")
    if path.suffix.lower() == ".heic":  # iPhone default: sips (built into macOS) turns it into a JPEG
        subprocess.run(["sips", "-s", "format", "jpeg", str(path), "--out", str(image)], capture_output=True)
    else:
        image = assets / path.name
        image.write_bytes(path.read_bytes())
    if not image.is_file():
        return None
    uri = image.as_uri()
    note = store / "Inbox" / f"{stem}.md"
    note.write_text(f"""---
type: Inbox
description: "Screenshot shared from phone"
tags: [phone, screenshot, inbox]
source_url: {json.dumps(uri)}
captured_at: "{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}"
capture_status: "partial"
capture_reason: "image_asset"
media_urls: {json.dumps([uri])}
---

# {path.stem}

Source: shared screenshot ({path.name})
""", encoding="utf-8")
    return str(note.relative_to(store))


def import_files(source: Path, store: Path) -> dict[str, object]:
    destination = store / "Inbox"
    destination.mkdir(parents=True, exist_ok=True)
    imported: list[str] = []
    for path in sorted(p for p in source.expanduser().resolve().rglob("*") if p.is_file() and not p.name.startswith(".")):
        if path.suffix.lower() in IMAGE_SUFFIXES:
            if note := import_image(path, store):
                imported.append(note)
            continue
        target = destination / path.name
        if target.exists():
            continue
        target.write_bytes(path.read_bytes())
        imported.append(str(target.relative_to(store)))
    return {"ok": True, "imported": imported, "destination": str(destination)}


def watch(store: Path, link_inbox: Path | None, file_inbox: Path | None, interval: float) -> None:
    l_inboxes = candidate_link_inboxes(link_inbox)
    f_inboxes = candidate_file_inboxes(file_inbox)
    roots = [p for p in (l_inboxes + f_inboxes + [store / "Inbox"]) if p is not None and p.exists()]
    # Process captures that arrived while the agent was stopped or being reloaded.
    # Existing successful captures are skipped by the importer; pending captures
    # are retried, so startup processing is safe and makes LaunchAgent reloads
    # deterministic.
    try:
        print(json.dumps(run_once(store, link_inbox, file_inbox), ensure_ascii=False, sort_keys=True), flush=True)
    except Exception as exc:
        print(f"Initial run error: {exc}", file=sys.stderr, flush=True)
    seen = snapshot(roots)
    while True:
        try:
            time.sleep(interval)
            nudge_icloud(l_inboxes + f_inboxes)
            current = snapshot(roots)
            if current != seen:
                result = run_once(store, link_inbox, file_inbox)
                print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
                seen = snapshot(roots)
        except Exception as exc:
            print(f"Watcher loop transient error: {exc}", file=sys.stderr, flush=True)
