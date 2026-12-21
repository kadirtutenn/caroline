"""Reading cards: a one-minute card for every source judged worth reading, generated automatically.

The same model answer also carries what the assistant keeps, so the owner never has to come back and ask:
    ## Bilgi kaydı     one line per tool/idea  -> <topic folder>/_Bilgi.md   (searchable knowledge, automatic)
    ## Skill taslağı   a repeatable method     -> Skills/Taslak/<name>.md    (draft; active only once it proved itself)
Only the card goes into the digest and the phone PDF. Decisions: Bilgi / Skill taslağı / Geç. Every answer is
validated; a bad one is retried once and otherwise skipped, never written. Legacy digests of the same source are
upgraded in place (old copy backed up).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from pathlib import Path

from caroline import model
from caroline.curate import BEGIN, END, Ask, fm_get, fm_set, facts, rel, shared_of
from caroline.phone_links import capture_key, vault_notes
from caroline.text_rules import detect_noise
from caroline.words import card, t

TEMPLATE = Path(__file__).with_name("reading.md")
DECISIONS = ("Bilgi", "Skill taslağı", "Geç")
REQUIRED = ("## Nedir?", "## Nasıl çalışır?", "## Sana ne katar?")
CARD_WORDS = 260  # 200 asked, some slack; a card is read in about a minute
EXTRA_RE = re.compile(r"\n## (Bilgi kaydı|Skill taslağı)\n")
SOURCE_CHARS, BATCH = 12000, 4
BLOCK_RE = re.compile(r"=== NOTE (n\d+) ===\n(.*?)\n=== END ===", re.S)


def answer_text(raw: str) -> str:
    """Some engines wrap the answer in a JSON envelope; a plain string passes through."""
    try:
        env = json.loads(raw)
        return env["response"] if isinstance(env, dict) and "response" in env else raw
    except json.JSONDecodeError:
        return raw


LABELS = ("Karar kuralı", "İlk 15 dakika", "Denemeden önce kontrol et", "Işe yaradığını nasıl anlarsın")
EMPTY_ROW = re.compile(r"^\|.*\|\s*(Kaynakta yok\.?|Kaynakta belirtilmemiş\.?|Belirtilmemiş\.?|Belirtilmemiş \(.*\)|Yok)\s*\|\s*$", re.I)


def tidy(md: str) -> str:
    """Free, deterministic clean-up of what the model tends to get wrong in Markdown.
    Idempotent: running it on an already tidy note changes nothing."""
    md = re.sub(r"(?<!\n)\n(\*\*(?:%s):\*\*)" % "|".join(LABELS), r"\n\n\1", md)  # a label must not glue onto the list above
    md = re.sub(r"(?m)^(> \*\*Karar:[^\n]*)\n> (\*\*Süre)", r"\1\n>\n> \2", md)  # header lines as separate paragraphs
    lines = md.split("\n")
    out = [ln for ln in lines if not EMPTY_ROW.match(ln.strip())]  # rows that only say "the source does not say"
    if out != lines and not any(ln.strip().startswith("|") and "---" not in ln and "Özellik" not in ln and "Değer" not in ln for ln in out if ln.strip().startswith("|")):
        out = [ln for ln in out if not ln.strip().startswith("|")]  # a table left with only its header carries nothing
    return "\n".join(out)


def repair(store: Path) -> int:
    """Apply tidy() to every reading note written so far."""
    fixed = 0
    for p in sorted((store / "Reading" / "Digests").glob("*.md")) if (store / "Reading/Digests").is_dir() else []:
        text = p.read_text(encoding="utf-8")
        if not fm_get(text, "decision"):
            continue
        head, sep, body = text.partition("\n---\n\n")  # frontmatter ends at the first blank-line-terminated fence
        new = head + sep + tidy(body)
        if new != text:
            p.write_text(new, encoding="utf-8")
            fixed += 1
    return fixed


def needs_reading_note(text: str) -> bool:
    return fm_get(text[:3500], "triage_action") == "read" and bool(fm_get(text[:3500], "enriched_version")) and not fm_get(text[:3500], "reading_note")


def split_card(md: str) -> tuple[str, dict[str, str]]:
    """The card (what the owner reads) and the extras (what the assistant keeps), by section name."""
    parts = EXTRA_RE.split(md)
    return parts[0].rstrip(), {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def decision_of(md: str) -> str:
    m = re.search(r"\*\*Karar:\s*([^*]+?)\*\*", md)
    return m.group(1).strip() if m else ""


def validate(md: str, capture: str) -> list[str]:
    card, extra = split_card(md)
    decision = decision_of(md)
    if decision not in DECISIONS:
        return ["missing or unknown Karar"]
    if decision == "Geç":
        return [] if "## Nedir?" in card else ["missing section '## Nedir?'"]
    errs = [f"missing section {h!r}" for h in REQUIRED if h not in card]
    if len(card.split()) > CARD_WORDS:
        errs.append(f"card too long ({len(card.split())} words)")
    if len(card.split()) < 40:
        errs.append("card too short")
    if not re.search(r"^- \*\*.+?\*\*:", extra.get("Bilgi kaydı", ""), re.M):
        errs.append("missing Bilgi kaydı lines")
    if decision == "Skill taslağı" and not re.search(r"\*\*Ad:\*\*\s*\S", extra.get("Skill taslağı", "")):
        errs.append("Skill taslağı without **Ad:**")
    if detect_noise(md):
        errs.append("creator or marketing noise: " + ", ".join(detect_noise(md)))
    return errs


def loose(url: str) -> str:
    """Same page, written differently (trailing slash, www, scheme, case)."""
    return re.sub(r"^https?://(www\.)?", "", capture_key(url).strip().lower()).rstrip("/")


def digest_index(store: Path) -> dict[str, Path]:
    """Existing digests by the capture key of their source, so an old card is upgraded in place, not duplicated."""
    found: dict[str, Path] = {}
    for p in sorted((store / "Reading" / "Digests").glob("*.md")) if (store / "Reading/Digests").is_dir() else []:
        text = p.read_text(encoding="utf-8", errors="ignore")
        for key in ("canonical_uri", "source_url"):
            url = fm_get(text, key)
            if url.startswith("http"):
                found[loose(url)] = p
    return found


def write_reading_note(store: Path, note: Path, md: str, run: str, target: Path | None) -> Path:
    text = note.read_text(encoding="utf-8")
    title = (re.search(r"^#\s+(.+)$", md, re.M) or [None, note.stem])[1].strip()
    slug = re.sub(r"[^a-z0-9-]+", "-", note.stem.lower()).strip("-")[:80]
    path = target or store / "Reading" / "Digests" / f"digest-{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():  # an upgrade: keep the old card recoverable
        backup = store / ".curate" / "backups" / run / rel(store, path)
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(path.read_bytes())
    decision = decision_of(md)
    md, extra = split_card(md)
    minutes = re.search(r"\*\*Süre:\*\*\s*(\d+)", md)
    head = "\n".join([
        "---", "type: Digest", f"title: {json.dumps(title, ensure_ascii=False)}", f"slug: {path.stem}",
        f"source_url: {json.dumps(fm_get(text, 'source_url'))}", f"source_note: {json.dumps(rel(store, note))}",
        f"topic: {json.dumps(fm_get(text, 'topic'))}", f"form: {json.dumps(fm_get(text, 'form'))}",
        f"decision: {json.dumps(t(decision), ensure_ascii=False)}", f"read_time_minutes: {int(minutes.group(1)) if minutes else max(2, len(md.split()) // 200)}", f"read_minutes: {int(minutes.group(1)) if minutes else max(2, len(md.split()) // 200)}",
        'read_status: "unread"', f"created_at: {dt.datetime.now().isoformat(timespec='seconds')}",
        f"description: {json.dumps(' '.join(re.sub(r'[#>*|]', ' ', md.split('## Nedir?')[-1].split('##')[0]).split())[:600], ensure_ascii=False)}", "---", "", ""])
    path.write_text(head + card(tidy(md)).strip() + "\n", encoding="utf-8")
    note.write_text(fm_set(text, reading_note=f"[[{rel(store, path)[:-3]}]]", decision=t(decision)), encoding="utf-8")
    keep(store, note, title, extra)
    return path


def keep(store: Path, note: Path, title: str, extra: dict[str, str]) -> None:
    """Knowledge lines go to the topic's _Bilgi.md (once per source); a method goes to Skills/Taslak/ as a draft."""
    link = f"[[{rel(store, note)[:-3]}|{t('kaynak')}]]"
    lines = [f"{card(ln)} ({link})" for ln in extra.get("Bilgi kaydı", "").splitlines() if ln.startswith("- **")]
    topic = fm_get(note.read_text(encoding="utf-8"), "topic") or "Inbox/Review"
    page = store / topic / t("_Bilgi.md")
    old = page.read_text(encoding="utf-8") if page.is_file() else f"---\ntype: Facts\n---\n\n# {topic.split('/')[-1]}: {t('bilinenler')}\n\n{t('Okunan kaynaklardan otomatik çıkarılır. Her satırın sonunda kaynağı var.')}\n"
    if lines and link not in old:
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(old.rstrip() + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    draft = extra.get("Skill taslağı", "")
    name = re.search(r"\*\*Ad:\*\*\s*([a-z0-9-]+)", draft)
    if name:
        path = store / "Skills" / t("Taslak") / f"{name.group(1)[:60]}.md"
        if not path.exists():  # an existing draft may already carry test notes: never overwrite it
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"---\ntype: SkillDraft\nstatus: draft\nsource_note: {json.dumps(rel(store, note))}\ncreated_at: {dt.date.today()}\n---\n\n"
                            f"# {name.group(1)}\n\n{t('Kaynak')}: {title} ({link})\n\n{card(draft)}\n\n"
                            f"> {t('Taslak: kaynağın iddiası, henüz denenmedi. Gerçek bir işte kullanılıp işe yararsa etkinleşir.')}\n", encoding="utf-8")


def generate(store: Path, ask: Ask, run: str, limit: int | None = None) -> dict:
    """Write a reading note for every `read` note that has none. Returns counts and failures."""
    index = digest_index(store)
    def wanted(p: Path) -> bool:
        text = p.read_text(encoding="utf-8", errors="ignore")
        if fm_get(text[:3500], "reading_note"):
            return False
        # every `read` note, plus any source that already had a hand-made digest (the owner valued it)
        return needs_reading_note(text) or any(loose(u) in index for u in [fm_get(text, "source_url"), *shared_of(text)] if u)

    todo = [p for p in sorted(vault_notes(store)) if not rel(store, p).startswith(("Reading/", "Archive/", "_to_delete/")) and wanted(p)][:limit]
    made, upgraded, failed = [], 0, {}
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        items = {}
        for j, p in enumerate(chunk):
            text = p.read_text(encoding="utf-8")
            f = facts(text)
            body = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), "", f["text"], flags=re.S)
            items[f"n{j}"] = {"title": f["title"], "topic": fm_get(text, "topic"), "form": fm_get(text, "form"),
                              "entities": json.loads(fm_get(text, "entities") or "[]"), "capture": f["capture"], "text": body[:SOURCE_CHARS]}
        pending = dict(items)
        for _attempt in range(2):
            if not pending:
                break
            prompt = TEMPLATE.read_text(encoding="utf-8").replace("{{LANG}}", model.language()) + "\n\n# Sources\n" + json.dumps({"sources": [{"id": k, **v} for k, v in pending.items()]}, ensure_ascii=False)
            try:
                answer = answer_text(ask(prompt))
            except (ValueError, subprocess.SubprocessError) as exc:
                failed.update({rel(store, chunk[int(k[1:])]): [str(exc)] for k in pending})
                continue
            blocks = dict(BLOCK_RE.findall(answer))
            for key in list(pending):
                errs = validate(blocks[key], pending[key]["capture"]) if key in blocks else ["missing from answer"]
                note = chunk[int(key[1:])]
                if errs:
                    failed[rel(store, note)] = errs
                    continue
                failed.pop(rel(store, note), None)
                text = note.read_text(encoding="utf-8")
                key_url = loose(fm_get(text, "source_url"))
                old = next((index[k] for k in [key_url, *[loose(u) for u in shared_of(text)]] if k in index), None)
                path = write_reading_note(store, note, blocks[key], run, old)
                upgraded += bool(old)
                made.append(rel(store, path))
                del pending[key]
    return {"written": len(made), "upgraded_legacy": upgraded, "failed": failed, "files": made}
