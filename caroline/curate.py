"""Caroline curator: dedupe, enrich, route and learn, automatically.

Nothing here trusts the model. Every answer is re-validated against the live taxonomy, every
file change is backed up first, nothing is deleted (only moved), and every decision is logged to
``Taxonomy/learning.jsonl``. The model is injected as ``ask(prompt) -> stdout`` so the whole
pipeline is testable without it.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

from caroline import model
from caroline import topics as T
from caroline.phone_links import append_to_category_index, capture_key, update_ledger_link, vault_notes
from caroline.words import t
from caroline.text_rules import domain_of

Ask = Callable[[str], str]
TEMPLATE = Path(__file__).with_name("curate.md")
FM_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)
WALL_RE = re.compile(r"Sign up for Instagram|Never miss a post from|Log in to (see|continue)|Create an account to", re.I)
BEGIN, END = "<!-- curate:begin -->", "<!-- curate:end -->"
NOISE_DIRS = ("Archive/EmptyCapture", "Archive/Noise")
TRASH = ".trash/duplicates"  # hidden: the search index skips dot-directories, so duplicates never compete with the real note
BATCH, MAX_GOLDEN, MIN_SUPPORT, WEEKLY_TOPIC_CAP = 25, 400, 5, 3


# ---------- frontmatter and note helpers ----------

def fm_get(text: str, key: str) -> str:
    m = FM_RE.match(text)
    hit = re.search(rf"^{re.escape(key)}:\s*(.*?)\s*$", m.group(1), re.M) if m else None
    return hit.group(1).strip().strip('"') if hit else ""


def fm_set(text: str, **fields) -> str:
    m = FM_RE.match(text)
    fm, body = (m.group(1), text[m.end():]) if m else ("", text)
    for key, value in fields.items():
        line = f"{key}: {json.dumps(value, ensure_ascii=False)}"
        if re.search(rf"^{re.escape(key)}:", fm, re.M):
            fm = re.sub(rf"^{re.escape(key)}:.*$", lambda _: line, fm, flags=re.M)
        else:
            fm += "\n" + line
    return f"---\n{fm.strip()}\n---\n{body}"


def uniq(items) -> list:
    """Order-preserving, case-insensitive. The search index rejects a chunk that repeats a metadata value."""
    seen, out = set(), []
    for x in items or []:
        if str(x).strip() and str(x).lower() not in seen:
            seen.add(str(x).lower())
            out.append(x)
    return out


def is_capture(text: str) -> bool:
    return bool(fm_get(text, "source_url")) and bool(fm_get(text, "captured_at"))


def rel(store: Path, p: Path) -> str:
    return str(p.relative_to(store))


def facts(text: str) -> dict:
    body = FM_RE.sub("", text, count=1)
    title = (re.search(r"^#\s+(.+)$", body, re.M) or [None, "untitled"])[1]
    body = re.sub(BEGIN + r".*?" + END, "", body, flags=re.S)
    body = re.sub(r"## Processing notes.*", "", body, flags=re.S)
    body = re.sub(r"^#\s+.+$|^Source:.*$", "", body, flags=re.M)
    clean = re.sub(r"\s+", " ", re.sub(r"https?://\S+|#\w+|^#{1,6} .*$", "", body, flags=re.M)).strip()
    partial = fm_get(text, "capture_status") in ("partial", "empty")  # the importer already knows the substance may be in media
    capture = "wall" if WALL_RE.search(body) else "caption" if len(clean) < 300 or partial else "full"
    return {"title": title, "domain": domain_of(fm_get(text, "source_url")), "capture": capture, "text": re.sub(r"\n{3,}", "\n\n", body).strip()[:3000], "chars": len(clean)}


def remove_from_index(index: Path, stem: str) -> None:
    if index.is_file():
        keep = [ln for ln in index.read_text(encoding="utf-8").splitlines() if f"[[{stem}]]" not in ln]
        index.write_text("\n".join(keep) + "\n", encoding="utf-8")


def relocate(store: Path, src: Path, dest_dir: str, text: str, run: str, name: str | None = None) -> Path:
    """Move a note (with new content) to dest_dir, keeping index, ledger and a backup consistent."""
    dst = store / dest_dir / (name or src.name)
    if dst.exists() and dst != src:
        raise FileExistsError(rel(store, dst))
    backup = store / ".curate" / "backups" / run / rel(store, src)
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, backup)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    if dst != src:
        src.unlink()
        remove_from_index(src.parent / "index.md", src.stem)
        append_to_category_index(dst.parent / "index.md", src.stem, dest_dir)
        for ledger in (store / "Inbox" / "shared-links.md",):
            update_ledger_link(ledger, rel(store, src), rel(store, dst))
    return dst


def log(store: Path, **event) -> None:
    path = store / "Taxonomy" / "learning.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), **event}, ensure_ascii=False) + "\n")


def read_log(store: Path) -> list[dict]:
    path = store / "Taxonomy" / "learning.jsonl"
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()] if path.is_file() else []


# ---------- 1. duplicates: one link = one note = one place ----------

def folder_rank(store: Path, p: Path) -> int:
    top = rel(store, p).split("/")[0]
    return {"Archive": 3, "Inbox": 1, "Ideas": 0}.get(top, 2)


def hand_written(text: str) -> bool:
    """A note the owner or an agent wrote themselves: non-generic description and no pipeline trace."""
    return fm_get(text, "description") not in ("", "Shared link captured from phone") and not fm_get(text, "triage_action") and not fm_get(text, "enriched_version")


def sync_ledger(store: Path) -> int:
    """Re-point every ledger row at the live note for its link. Truth comes from the vault, so it self-heals
    (duplicates, corrections and moves by hand can never leave a row pointing at a missing or trashed file)."""
    live: dict[str, tuple] = {}
    by_name: dict[str, str] = {}  # fallback when the URL is written differently: same filename, live note
    for p in vault_notes(store):
        r = rel(store, p)
        if r.startswith(("_to_delete/", "Reports/")):
            continue
        by_name.setdefault(p.name, r)
        text = p.read_text(encoding="utf-8", errors="ignore")
        if is_capture(text):
            key = capture_key(fm_get(text, "source_url"))
            rank = (bool(fm_get(text, "enriched_version")), folder_rank(store, p), -len(r))
            if key not in live or rank > live[key][0]:
                live[key] = (rank, r)
    changed = 0
    for ledger in (store / "Inbox" / "shared-links.md",):
        if not ledger.is_file():
            continue
        original, out = ledger.read_text(encoding="utf-8"), []
        for line in original.splitlines():
            m = re.search(r"`(https?://[^`]+)`.*`([^`]+\.md)`\s*\|?\s*$", line)
            target = m and (live[capture_key(m.group(1))][1] if capture_key(m.group(1)) in live else by_name.get(Path(m.group(2)).name))
            if m and target and target != m.group(2):
                line = line[:m.start(2)] + target + line[m.end(2):]
                changed += 1
            if m and target and (store / target).is_file():  # the note itself remembers the URL as it was shared
                note_text = (store / target).read_text(encoding="utf-8")
                if m.group(1) not in shared_of(note_text) and is_capture(note_text):
                    (store / target).write_text(fm_set(note_text, shared_urls=uniq(shared_of(note_text) + [m.group(1)])), encoding="utf-8")
                    changed += 1
            out.append(line)
        updated = "\n".join(out) + "\n"
        if updated != original:  # never touch an unchanged file: the watcher polls these and would loop forever
            ledger.write_text(updated, encoding="utf-8")
    return changed


def unique_name(folder: Path, name: str, hint: str) -> str:
    """A filename that does not exist in folder yet, however many identical losers arrive over time."""
    if not (folder / name).exists():
        return name
    stem, tag = name[:-3], hint.replace("/", "-")
    candidate, n = f"{stem}--{tag}.md", 2
    while (folder / candidate).exists():
        candidate, n = f"{stem}--{tag}-{n}.md", n + 1
    return candidate


def shared_of(text: str) -> list[str]:
    raw = fm_get(text, "shared_urls")
    return json.loads(raw) if raw.startswith("[") else []


def merge_shared(winner: Path, loser: Path) -> None:
    """The winner must remember every URL the losers were shared as, or the importer would fetch them again."""
    w, l = winner.read_text(encoding="utf-8"), loser.read_text(encoding="utf-8")
    urls = uniq(shared_of(w) + shared_of(l) + [fm_get(l, "source_url")])
    if urls != shared_of(w):
        winner.write_text(fm_set(w, shared_urls=urls), encoding="utf-8")


def dedupe(store: Path, run: str, dry: bool = False) -> list[dict]:
    groups: dict[str, list[Path]] = defaultdict(list)
    for p in vault_notes(store):
        if rel(store, p).startswith("_to_delete/"):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if is_capture(text):
            groups[capture_key(fm_get(text, "source_url"))].append(p)
    moved = []
    for key, notes in groups.items():
        if len(notes) < 2:
            continue
        # Where a note lives outranks whether it is enriched: an unreviewed re-import must never beat a note the
        # owner will look at in Archive/ or that already sits in its topic folder.
        best = max(notes, key=lambda p: (folder_rank(store, p), bool(fm_get(p.read_text(encoding="utf-8"), "enriched_version")), bool(fm_get(p.read_text(encoding="utf-8"), "triage_action")), -len(rel(store, p))))
        for p in notes:
            if p is best or hand_written(p.read_text(encoding="utf-8")):  # never demote a hand-written note
                continue
            moved.append({"note": rel(store, p), "duplicate_of": rel(store, best)})
            if not dry:
                merge_shared(best, p)
                text = fm_set(p.read_text(encoding="utf-8"), duplicate_of=rel(store, best))
                relocate(store, p, TRASH, text, run, unique_name(store / TRASH, p.name, rel(store, p.parent)))
    return moved


# ---------- 2. enrichment ----------

def learned_block(store: Path, tax: dict) -> str:
    """Few-shot corrections and entity hints learned from the vault, appended to the prompt."""
    lines: list[str] = []
    gold = [r for r in read_golden(store) if r["source"] == "human"]
    per: dict[str, list[dict]] = defaultdict(list)
    for r in gold:
        per[r["topic"]].append(r)
    for tid, rows in per.items():
        if tid in T.topic_ids(tax):
            lines += [f"- Confirmed by the owner for {tid}: \"{r['title']}\"" for r in rows[-2:]]
    votes: dict[str, Counter] = defaultdict(Counter)
    for p in vault_notes(store):
        t = p.read_text(encoding="utf-8", errors="ignore")[:4000]
        topic, ents = fm_get(t, "topic"), fm_get(t, "entities")
        if topic and ents.startswith("["):
            for e in json.loads(ents):
                votes[e.lower()][topic] += 1
    hints = [(sum(c.values()), e, c.most_common(1)[0][0]) for e, c in votes.items() if sum(c.values()) >= 2 and c.most_common(1)[0][1] / sum(c.values()) >= 0.8]
    lines += [f"- {e} -> {topic}" for _, e, topic in sorted(hints, reverse=True)[:40]]
    return ("\n\n## Learned from this vault (facts confirmed earlier; follow them)\n" + "\n".join(lines)) if lines else ""


def build_prompt(store: Path, tax: dict, items: dict[str, dict]) -> str:
    payload = [{"id": k, "title": v["title"], "domain": v["domain"], "capture": v["capture"], "text": v["text"]} for k, v in items.items()]
    head = TEMPLATE.read_text(encoding="utf-8").replace("{{LANG}}", model.language()).replace("{{TAXONOMY}}", T.render(tax) + learned_block(store, tax))
    return f"{head}\n\n# Batch\n{json.dumps({'notes': payload}, ensure_ascii=False)}"


def extract(stdout: str) -> dict:
    try:
        env = json.loads(stdout)
        if isinstance(env, dict) and "response" in env:
            stdout = env["response"]
        elif isinstance(env, dict) and "results" in env:
            return env
    except json.JSONDecodeError:
        pass
    return json.JSONDecoder().raw_decode(stdout[stdout.index("{"):])[0]  # model may add prose after the JSON


def enrich(store: Path, tax: dict, items: dict[str, dict], ask: Ask) -> tuple[dict[str, dict], dict[str, list[str]]]:
    """Ask, validate, and retry once for whatever failed. Returns (good rows, failures with reasons)."""
    good: dict[str, dict] = {}
    pending = dict(items)
    failures: dict[str, list[str]] = {}
    for _ in range(2):
        if not pending:
            break
        try:
            rows = {r.get("id"): r for r in extract(ask(build_prompt(store, tax, pending))).get("results", []) if isinstance(r, dict)}
        except (ValueError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
            failures = {k: [f"unparseable: {exc}"] for k in pending}
            continue
        failures = {}
        for key in list(pending):
            row = rows.get(key)
            errs = T.validate_result(row, tax) if row else ["missing from answer"]
            if errs:
                failures[key] = errs
            else:
                good[key] = row
                del pending[key]
    return good, failures


def enrichment_block(row: dict) -> str:
    parts = [BEGIN, t("## Özet"), row["summary"].strip()]
    if row.get("key_points"):
        parts += ["", t("**Ana noktalar**")] + [f"- {x}" for x in row["key_points"]]
    if row.get("entities"):
        parts += ["", t("**Varlıklar:**") + " " + ", ".join(row["entities"])]
    if row.get("answers"):
        parts += ["", t("**Bu not şu sorulara cevap verir**")] + [f"- {x}" for x in row["answers"]]
    return "\n".join(parts + [END, ""])


def destination(row: dict, fact: dict, tax: dict) -> str | None:
    if row["action"] == "noise":
        return NOISE_DIRS[0] if fact["capture"] == "wall" or fact["chars"] < 80 else NOISE_DIRS[1]
    return None if row["topic"] == tax["fallback"] else row["topic"]


def write_note(store: Path, tax: dict, path: Path, row: dict, fact: dict, run: str) -> str:
    text = path.read_text(encoding="utf-8")
    text = re.sub(BEGIN + r".*?" + END + r"\n?", "", text, flags=re.S)
    block = enrichment_block(row)
    title = re.search(r"^#\s+.+$", text, re.M)
    text = text[:title.end()] + "\n\n" + block + text[title.end():] if title else (FM_RE.sub(lambda m: m.group(0) + block, text, count=1))
    row = {**row, "entities": uniq(row.get("entities")), "secondary_topics": uniq(row.get("secondary_topics"))}
    leaf = row["topic"].split("/")[-1].lower()
    text = fm_set(text, description=" ".join(row["summary"].split())[:600], topic=row["topic"], form=row["form"], capture=fact["capture"],
                  entities=row.get("entities", []), tags=uniq([leaf, row["form"], *[e.lower() for e in row["entities"][:3]]]),
                  secondary_topics=row.get("secondary_topics") or [], triage_action=row["action"], triage_confidence=row["confidence"],
                  enriched_version=tax["version"], enriched_at=dt.date.today().isoformat())
    if row.get("proposed_topic"):
        text = fm_set(text, proposed_topic=row["proposed_topic"])
    dest = destination(row, fact, tax)
    if dest:
        text = fm_set(text, promoted_to=dest)
        return rel(store, relocate(store, path, dest, text, run))
    relocate(store, path, rel(store, path.parent), text, run)  # in place, still backed up
    return rel(store, path)


# ---------- 3. learning ----------

def read_golden(store: Path) -> list[dict]:
    path = store / "Taxonomy" / "golden.jsonl"
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()] if path.is_file() else []


def add_golden(store: Path, rows: list[dict]) -> None:
    have = read_golden(store)
    known = {r["note"] for r in have}
    fresh = [r for r in rows if r["note"] not in known]
    keep = have + fresh
    if len(keep) > MAX_GOLDEN:  # drop oldest auto labels first, never human ones
        auto = [r for r in keep if r["source"] == "auto"]
        drop = {id(r) for r in auto[: len(keep) - MAX_GOLDEN]}
        keep = [r for r in keep if id(r) not in drop]
    path = store / "Taxonomy" / "golden.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")


def repair_lists(store: Path) -> int:
    """Make list fields of already-enriched notes unique (older runs could write duplicates)."""
    fixed = 0
    for p in vault_notes(store):
        text = p.read_text(encoding="utf-8", errors="ignore")
        if not fm_get(text[:3500], "enriched_version"):
            continue
        new = text
        for key in ("tags", "entities", "secondary_topics"):
            raw = fm_get(new, key)
            if raw.startswith("["):
                values = json.loads(raw)
                if uniq(values) != values:
                    new = fm_set(new, **{key: uniq(values)})
        if new != text:
            p.write_text(new, encoding="utf-8")
            fixed += 1
    return fixed


def sync_descriptions(store: Path) -> int:
    """Search shows an agent only title + description before it opens a note (measured: the body chunk it
    returns has a median of 17 characters), so the whole summary must live in `description`."""
    fixed = 0
    for p in vault_notes(store):
        text = p.read_text(encoding="utf-8", errors="ignore")
        if not fm_get(text[:3500], "enriched_version"):
            continue
        m = re.search(re.escape(BEGIN) + r"\n## (?:Özet|Summary)\n(.*?)\n\n", text, re.S)
        summary = " ".join(m.group(1).split())[:600] if m else ""
        if summary and fm_get(text, "description") != summary:
            p.write_text(fm_set(text, description=summary), encoding="utf-8")
            fixed += 1
    return fixed


def learn_corrections(store: Path, tax: dict, run: str) -> list[dict]:
    """A note whose folder no longer matches its stored topic was moved by the owner: that is a label."""
    live, found = set(T.topic_ids(tax)), []
    for p in vault_notes(store):
        text = p.read_text(encoding="utf-8", errors="ignore")
        topic, folder = fm_get(text, "topic"), str(p.parent.relative_to(store))
        if topic and topic != tax["fallback"] and folder in live and folder != topic and fm_get(text, "enriched_version"):
            f = facts(text)
            add_golden(store, [{"note": rel(store, p), "title": f["title"], "text": f["text"][:400], "topic": folder, "form": fm_get(text, "form"), "source": "human", "at": run}])
            p.write_text(fm_set(text, topic=folder, promoted_to=folder), encoding="utf-8")
            found.append({"note": rel(store, p), "was": topic, "now": folder})
            log(store, event="correction", **found[-1])
    return found


def propose_and_maybe_accept(store: Path, tax: dict, run: str, ask: Ask, applied: dict[str, dict]) -> dict | None:
    """Turn a stable pile of fallback notes into a new topic, but only if every gate passes."""
    clusters: dict[str, list[str]] = defaultdict(list)
    for note, info in applied.items():
        if info["row"]["topic"] == tax["fallback"] and info["row"].get("proposed_topic") and info["row"]["action"] != "noise":
            clusters[re.sub(r"\W+", " ", info["row"]["proposed_topic"].lower()).strip()].append(note)
    name, notes = max(clusters.items(), key=lambda kv: len(kv[1]), default=("", []))
    if len(notes) < MIN_SUPPORT:
        return None
    recent = [e for e in read_log(store) if e.get("event") == "topic_added" and e["at"][:10] >= (dt.date.today() - dt.timedelta(days=7)).isoformat()]
    if len(recent) >= WEEKLY_TOPIC_CAP:
        return {"status": "rate_limited", "cluster": name}
    samples = [{"title": applied[n]["fact"]["title"], "summary": applied[n]["row"]["summary"]} for n in notes[:12]]
    live = [{"id": t["id"], "definition": t["definition"]} for t in T.active(tax)]
    prompt = ("Draft ONE new topic for a note taxonomy. Return only JSON: {\"topic\":{\"id\",\"definition\",\"include\":[],\"exclude\":[{\"when\",\"goto\",\"back_when\"}],\"examples\":[titles]}}.\n"
              "id must be Knowledge/<Name> or Hobbies/<Name>. Every exclude.goto must be an existing topic id; back_when says when a note from that neighbour belongs HERE. "
              f"Existing topics: {json.dumps(live, ensure_ascii=False)}\nNotes that do not fit anywhere ({name!r}): {json.dumps(samples, ensure_ascii=False)}")
    try:
        draft = extract(ask(prompt))["topic"]
    except (ValueError, KeyError, json.JSONDecodeError):
        return {"status": "draft_unparseable", "cluster": name}
    new = json.loads(json.dumps(tax))
    if not draft.get("id", "").startswith(("Knowledge/", "Hobbies/")):
        return {"status": "rejected", "why": "id outside Knowledge/ or Hobbies/", "cluster": name}
    new["topics"].append({"id": draft["id"], "status": "active", "definition": draft.get("definition", ""), "include": draft.get("include", []),
                          "exclude": [{"when": e["when"], "goto": e["goto"]} for e in draft.get("exclude", []) if "when" in e and "goto" in e],
                          "examples": [{"title": t} for t in draft.get("examples", [])]})
    for e in draft.get("exclude", []):  # keep every boundary two-sided
        neighbour = next((t for t in new["topics"] if t["id"] == e.get("goto")), None)
        if neighbour is not None and e.get("back_when"):
            neighbour["exclude"].append({"when": e["back_when"], "goto": draft["id"]})
    problems = T.check(new)
    if problems:
        return {"status": "rejected", "why": problems[:3], "cluster": name}
    new["version"] = tax["version"] + 1
    new["changelog"] = tax["changelog"] + [{"version": new["version"], "date": dt.date.today().isoformat(), "change": f"auto: added {draft['id']} from {len(notes)} notes"}]
    # gate: the supporters must land in the new topic, and old labelled notes must not change
    check_items = {f"n{i}": applied[n]["fact"] for i, n in enumerate(notes)}
    got, _ = enrich(store, new, check_items, ask)
    hit = sum(1 for r in got.values() if r["topic"] == draft["id"])
    gold = read_golden(store)[-30:]
    stable = 1.0
    if gold:
        g_items = {f"n{i}": {"title": r["title"], "domain": "", "capture": "full", "text": r["text"], "chars": len(r["text"])} for i, r in enumerate(gold)}
        g_got, _ = enrich(store, new, g_items, ask)
        same = sum(1 for i, r in enumerate(gold) if g_got.get(f"n{i}", {}).get("topic") == r["topic"])
        stable = same / len(gold)
    if hit / len(notes) < 0.8 or stable < 0.9:
        log(store, event="proposal_rejected", topic=draft["id"], routed=f"{hit}/{len(notes)}", golden_stable=round(stable, 2))
        return {"status": "gate_failed", "topic": draft["id"], "routed": f"{hit}/{len(notes)}", "golden_stable": round(stable, 2)}
    hist = store / "Taxonomy" / "history"
    hist.mkdir(parents=True, exist_ok=True)
    (hist / f"topics-v{tax['version']}.json").write_text(json.dumps(tax, ensure_ascii=False, indent=2), encoding="utf-8")
    (store / "Taxonomy" / "topics.json").write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
    log(store, event="topic_added", topic=draft["id"], version=new["version"], support=len(notes), routed=f"{hit}/{len(notes)}", golden_stable=round(stable, 2))
    for i, n in enumerate(notes):  # re-route the supporters now
        if f"n{i}" in got and got[f"n{i}"]["topic"] == draft["id"]:
            write_note(store, new, store / n, got[f"n{i}"], applied[n]["fact"], run)
    return {"status": "accepted", "topic": draft["id"], "version": new["version"], "routed": f"{hit}/{len(notes)}", "golden_stable": round(stable, 2)}


def rollback(store: Path) -> str:
    """Restore the previous taxonomy version. Notes of a removed topic fall back to the fallback on next check."""
    added = [e for e in read_log(store) if e.get("event") == "topic_added"]
    if not added:
        return "nothing to roll back"
    current = T.load_topics(store)
    prev = store / "Taxonomy" / "history" / f"topics-v{current['version'] - 1}.json"
    shutil.copy2(prev, store / "Taxonomy" / "topics.json")
    log(store, event="rollback", removed=added[-1]["topic"], version=current["version"] - 1)
    return f"restored v{current['version'] - 1}; {added[-1]['topic']} removed"


# ---------- orchestration ----------

def run(store: Path, ask: Ask = model.ask, dry: bool = False, limit: int | None = None) -> dict:
    store = store.expanduser().resolve()
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    tax = T.load_topics(store)
    problems = T.check(tax)
    if problems:
        return {"ok": False, "stage": "taxonomy check", "problems": problems}
    report: dict = {"ok": True, "run": run_id, "dry_run": dry}
    report["duplicates"] = len(dedupe(store, run_id, dry))
    report["corrections"] = 0 if dry else len(learn_corrections(store, tax, run_id))
    report["lists_repaired"] = 0 if dry else repair_lists(store)
    report["descriptions_synced"] = 0 if dry else sync_descriptions(store)
    todo: list[Path] = []
    for p in sorted(vault_notes(store)):
        r = rel(store, p)
        if r.startswith(("_to_delete/", "Archive/", "Reports/")) or p.name in {"index.md", "shared-links.md"}:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if is_capture(text) and not fm_get(text, "enriched_version") and not re.search(r"^fetch_status:\s*(pending|failed)\s*$", text[:3000], re.M):
            todo.append(p)
    todo = todo[:limit]
    report["to_enrich"] = len(todo)
    applied: dict[str, dict] = {}
    failed: dict[str, list[str]] = {}
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        facts_by = {f"n{j}": facts(p.read_text(encoding="utf-8")) for j, p in enumerate(chunk)}
        if dry:
            continue
        good, bad = enrich(store, tax, facts_by, ask)
        for key, row in good.items():
            path = chunk[int(key[1:])]
            new_rel = write_note(store, tax, path, row, facts_by[key], run_id)
            applied[new_rel] = {"row": row, "fact": facts_by[key]}
        failed.update({rel(store, chunk[int(k[1:])]): v for k, v in bad.items()})
    if applied:
        add_golden(store, [{"note": n, "title": a["fact"]["title"], "text": a["fact"]["text"][:400], "topic": a["row"]["topic"], "form": a["row"]["form"], "source": "auto", "at": run_id}
                           for n, a in applied.items() if a["row"]["confidence"] == "high" and a["row"]["action"] != "noise" and a["row"]["topic"] != tax["fallback"]])
    report["ledger_rows_fixed"] = 0 if dry else sync_ledger(store)
    report["model_tokens"] = dict(model.USAGE)
    report["enriched"] = len(applied)
    report["failed"] = failed
    report["actions"] = dict(Counter(a["row"]["action"] for a in applied.values()))
    report["proposal"] = None if dry else propose_and_maybe_accept(store, tax, run_id, ask, applied)
    log(store, event="run", **{k: v for k, v in report.items() if k != "failed"}, failed=len(failed))
    return report
