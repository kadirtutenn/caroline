"""What the owner sees on the iPhone (Files app, iCloud Drive/Brain Okuma Özetleri).

    00-Durum.pdf      one status page: what to do next, every recent link and what became of it, problems, answers
    27 Eylül/ ...     one PDF per reading note, filed by the day the link was sent ("Geç" notes get no PDF)
    Okunanlar/        drag a PDF here in the Files app = "I read it" (no Shortcut, no app)
    Sorular.txt       "K012 <question>" lines; see questions.py

Rules that keep the owner in control: a PDF is written once and rewritten only when its note changes; a file the owner
moved is never moved back or deleted; the folder is never wiped.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Callable

from caroline.curate import fm_get, fm_set, is_capture, rel, read_log
from caroline.phone_links import MAX_ATTEMPTS as MAX_TRIES, vault_notes
from caroline.words import EN, t, turkish

MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
READ_DIR = "Okunanlar"
Render = Callable[[str, Path], None]


README = """Caroline: telefondan okuma klasörü

00-Durum.pdf   Önce bunu aç. Ne yapmalı, gelen linklerin akıbeti, sorunlar, sorularına cevaplar.
27 Eylül/      O gün gönderdiğin linklerin okuma notları, gün gün. Reklam ve boş içerik PDF olmaz.
Okunanlar/     Okuduğun PDF'i Dosyalar uygulamasında buraya SÜRÜKLE. Okudum işareti bu. Bir daha dokunulmaz.
Sorular.txt    Her satır bir istek. Örnek:  K012 Windows'ta çalışır mı?   ya da   okudum K012
               Cevap bir sonraki 00-Durum.pdf içinde ve notun kendisinde görünür.

PDF adının başındaki K012 gibi kod, o notun kimliğidir.
"""

README_EN = """Caroline: your reading folder

00-Status.pdf   Open this first. What arrived, what became of it, problems, answers to your questions.
27 September/   Reading cards for the links you sent that day. Ads and empty pages get no PDF.
Read/           DRAG a PDF here once you have read it. That marks it as read; it is never touched again.
Questions.txt   One request per line. Example:  K012 does it work on Windows?   or   read K012
                The answer appears on the next 00-Status.pdf and in the note itself.

The code at the start of a PDF name, such as K012, identifies that card.
"""


def out_dir() -> Path:
    default = f"~/Library/Mobile Documents/com~apple~CloudDocs/{t('Brain Okuma Özetleri')}"
    return Path(os.environ.get("CAROLINE_READING_DIR") or default).expanduser()


def digests(store: Path) -> list[Path]:
    d = store / "Reading" / "Digests"
    return sorted(d.glob("*.md")) if d.is_dir() else []


def assign_ids(store: Path) -> int:
    """Stable short codes (K001...) so the owner can refer to a note from the phone."""
    have = [int(m.group(1)) for p in digests(store) if (m := re.match(r"K(\d+)$", fm_get(p.read_text(encoding="utf-8"), "reading_id")))]
    n, fixed = max(have, default=0), 0
    for p in digests(store):
        text = p.read_text(encoding="utf-8")
        if fm_get(text, "decision") and not fm_get(text, "reading_id"):
            n += 1
            p.write_text(fm_set(text, reading_id=f"K{n:03d}"), encoding="utf-8")
            fixed += 1
    return fixed


def safe_title(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|#%&{}$!\'`@+=]', " ", title)).strip()[:70]


def find_pdf(folder: Path, code: str) -> Path | None:
    return next(iter(sorted(folder.rglob(f"{code} *.pdf"))), None) if folder.is_dir() else None


def collect_read_marks(store: Path, folder: Path) -> list[str]:
    """PDFs the owner dragged into Okunanlar/ become read_status: read."""
    marked = []
    for pdf in sorted((folder / t(READ_DIR)).glob("*.pdf")) if (folder / t(READ_DIR)).is_dir() else []:
        code = pdf.name.split(" ", 1)[0]
        for p in digests(store):
            text = p.read_text(encoding="utf-8")
            if fm_get(text, "reading_id") == code and fm_get(text, "read_status") != "read":
                p.write_text(fm_set(text, read_status="read", read_at=dt.datetime.now().isoformat(timespec="seconds")), encoding="utf-8")
                marked.append(code)
    return marked


def status_markdown(store: Path, report: dict | None = None) -> str:
    rows = []
    for p in digests(store):
        text = p.read_text(encoding="utf-8")
        if fm_get(text, "reading_id"):
            rows.append({"id": fm_get(text, "reading_id"), "title": fm_get(text, "title"), "decision": fm_get(text, "decision"), "min": int(fm_get(text, "read_minutes") or 5),
                         "read": fm_get(text, "read_status") == "read", "url": fm_get(text, "source_url"), "topic": fm_get(text, "topic").split("/")[-1]})
    unread = [r for r in rows if not r["read"]]
    counts = Counter(r["decision"] for r in unread)
    lines = ["---", f'title: "{t("Durum")}"', "type: Status", "---", "", f"# {t('Caroline durumu')} — {dt.datetime.now().strftime('%d.%m.%Y %H:%M' if turkish() else '%Y-%m-%d %H:%M')}", "",
             f"**{t('Okunmayı bekleyen')}: {len(unread)}** · " + " · ".join(f"{k}: {v}" for k, v in counts.most_common()) + f" · {t('okunan')}: {len(rows) - len(unread)}", "",
             t("Okudum işareti: PDF'i Dosyalar'da **Okunanlar** klasörüne sürükle. Soru sormak: **Sorular.txt** dosyasına `K012 sorum` yaz."), "",
             f"## {t('Yeni skill taslakları')}", "", f"_{t('Kaynaktan çıkan yöntemler. Senin bir şey yapman gerekmez; ilgili bir işte kullanılıp işe yararsa etkinleşir.')}_", ""]
    drafts = sorted((store / "Skills" / t("Taslak")).glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:5] if (store / "Skills" / t("Taslak")).is_dir() else []
    lines += [f"- {p.stem}" for p in drafts] or [f"- {t('Yeni taslak yok.')}"]
    lines += ["", f"## {t('Son gelen linkler ve akıbetleri')}", "", f"| {t('Durum')} | {t('Konu')} | {t('Başlık')} |", "|---|---|---|"]
    recent = []
    for p in vault_notes(store):
        text = p.read_text(encoding="utf-8", errors="ignore")
        if not is_capture(text):
            continue
        r = rel(store, p)
        if r.startswith(("_to_delete/", "Reports/", "Reading/")):
            continue
        if re.search(r"^fetch_status:\s*failed\s*$", text[:3000], re.M):
            state = f"❌ {MAX_TRIES} {t('denemede alınamadı, linki elle aç')}"
        elif "fetch_status: pending" in text[:3000]:
            state = f"⚠ {t('içerik alınamadı, yeniden denenecek')}"
        elif r.startswith("Archive/EmptyCapture"):
            state = f"🗂 {t('içerik yakalanamadı (arşivde, sen bakacaksın)')}"
        elif r.startswith("Archive/Noise"):
            state = f"🚫 {t('gürültü (arşivde)')}"
        elif not fm_get(text, "enriched_version"):
            state = f"🕓 {t('işleniyor')}"
        elif fm_get(text, "reading_note"):
            state = f"📖 {t('okuma notu hazır')} ({fm_get(text, 'decision')})"
        else:
            state = f"🗂 {t('kayıtlı, okuma notu gerekmedi')}"
        recent.append((fm_get(text, "captured_at"), state, fm_get(text, "topic").split("/")[-1] or "-", (re.search(r"^#\s+(.+)$", text, re.M) or [0, p.stem])[1][:70].replace("|", "/")))
    recent.sort(reverse=True)
    lines += [f"| {s} | {top} | {title} |" for _, s, top, title in recent[:25]]
    problems = [x for x in recent if x[1].startswith(("⚠", "🕓"))]
    lines += ["", f"## {t('Dikkat')}", ""] + ([f"- {x[1]} → {x[3]}" for x in problems[:15]] or [f"- {t('Sorun yok.')}"])
    if report:
        lines += ["", f"_{t('Son kürasyon')}: {report.get('run', '-')}, {t('yeni işlenen')} {report.get('enriched', 0)}, {t('okuma notu')} {report.get('reading', {}).get('written', 0)}._"]
    qa = [e for e in read_log(store) if e.get("event") == "answer"][-8:]
    if qa:
        lines += ["", f"## {t('Sorduklarına cevaplar')}", ""]
        for e in reversed(qa):
            lines += [f"**{e['code']}: {e['question']}**", "", e["answer"], ""]
    return "\n".join(lines) + "\n"


def default_render(md: str, dest: Path) -> None:
    from caroline.render import convert_markdown_to_html
    from playwright.sync_api import sync_playwright

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".md.tmp")
    tmp.write_text(md, encoding="utf-8")
    try:
        html = convert_markdown_to_html(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.pdf(path=str(dest), format="A4", print_background=True, margin={"top": "20mm", "bottom": "20mm", "left": "18mm", "right": "18mm"})
        browser.close()


def day_folder(store: Path, text: str) -> str:
    """The day the link was sent (the source note's captured_at), e.g. "27 Eylül"."""
    src = store / (fm_get(text, "source_note") or "-")
    when = (fm_get(src.read_text(encoding="utf-8"), "captured_at") if src.is_file() else "") or fm_get(text, "created_at")
    try:
        d = dt.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone()
    except ValueError:
        d = dt.datetime.now()
    return f"{d.day} {t(MONTHS[d.month - 1])}"


def sync(store: Path, folder: Path | None = None, render: Render = default_render, report: dict | None = None) -> dict:
    folder = folder or out_dir()
    folder.mkdir(parents=True, exist_ok=True)
    state_file = store / ".curate" / "phone.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
    result = {"ids": assign_ids(store), "read_marked": collect_read_marks(store, folder), "pdfs": 0, "status": False}
    for p in digests(store):
        text = p.read_text(encoding="utf-8")
        code, decision = fm_get(text, "reading_id"), fm_get(text, "decision")
        if not code or not decision or decision in ("Geç", EN["Geç"]):
            continue
        body = re.sub(r"\A---\n.*?\n---\n", "", text, count=1, flags=re.S)
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()  # metadata (read_status, ids) never triggers a rewrite
        existing = find_pdf(folder, code)
        if existing and (state.get(code) == digest or existing.parent.name == t(READ_DIR)):  # a PDF the owner has read, and may have marked up, is never touched
            state.setdefault(code, digest)
            continue
        dest = existing or folder / (t(READ_DIR) if fm_get(text, "read_status") == "read" else day_folder(store, text)) / f"{code} {safe_title(fm_get(text, 'title'))}.pdf"
        if existing:
            existing.unlink()  # iCloud-evicted (dataless) PDFs raise EDEADLK on overwrite; recreate instead
        render(f"---\ntitle: {json.dumps(fm_get(text, 'title'), ensure_ascii=False)}\ntype: Digest\nread_time_minutes: {fm_get(text, 'read_minutes')}\n---\n\n{body}", dest)
        state[code] = digest
        result["pdfs"] += 1
    readme = folder / t("Brain-Okuma-Ozetleri-OKU-BENI.txt")
    guide = README if turkish() else README_EN
    try:
        stale = not readme.is_file() or readme.read_text(encoding="utf-8") != guide
    except OSError:  # iCloud-evicted (dataless): EDEADLK in the background daemon
        stale = True
    if stale:
        readme.unlink(missing_ok=True)
        readme.write_text(guide, encoding="utf-8")
    md = status_markdown(store, report)
    status_digest = hashlib.sha256(re.sub(r"Caroline (?:durumu|status) — [\d. :-]+|^_(?:Son kürasyon|Last run).*$", "", md, flags=re.M).encode("utf-8")).hexdigest()
    if state.get("_status") != status_digest:
        (folder / t("00-Durum.pdf")).unlink(missing_ok=True)  # same dataless EDEADLK guard as above
        render(md, folder / t("00-Durum.pdf"))
        state["_status"] = status_digest
        result["status"] = True
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state), encoding="utf-8")
    return result
