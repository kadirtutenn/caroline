"""Living topic taxonomy for Caroline: plain data plus a gap checker.

The code never hard-codes a topic. State lives in the vault (``Taxonomy/topics.json``);
``topics.seed.json`` ships as the starting point. Adding a topic is a data edit, and
``check`` refuses a taxonomy that would leave gaps: a missing boundary, a one-sided
boundary, a dangling reference, too few examples.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

SEED = Path(__file__).with_name("topics.seed.json")
ID_RE = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$")
MIN_EXAMPLES = 2
ACTIONS = ("read", "archive", "noise")
CONFIDENCE = ("high", "medium", "low")


def load_topics(store: Path | None = None) -> dict:
    """The vault's own taxonomy if it exists, else the shipped seed."""
    own = store / "Taxonomy" / "topics.json" if store else None
    return json.loads((own if own and own.is_file() else SEED).read_text(encoding="utf-8"))


def active(tax: dict) -> list[dict]:
    return [t for t in tax["topics"] if t.get("status", "active") == "active"]


def topic_ids(tax: dict) -> list[str]:
    return [t["id"] for t in active(tax)]


def check(tax: dict, store: Path | None = None) -> list[str]:
    """Every problem that would let a note fall through a gap. Empty list = sound."""
    errs: list[str] = []
    if not isinstance(tax.get("version"), int):
        errs.append("version must be an integer")
    if not tax.get("forms"):
        errs.append("forms must not be empty")
    if not tax.get("rules"):
        errs.append("rules must not be empty")
    ids = [t.get("id", "") for t in tax.get("topics", [])]
    for dup in {i for i in ids if ids.count(i) > 1}:
        errs.append(f"duplicate topic id: {dup}")
    for i in ids:
        if not ID_RE.match(i) or i.startswith("_"):
            errs.append(f"unsafe or malformed topic id: {i!r}")
    live = set(topic_ids(tax))
    if tax.get("fallback") in live or not tax.get("fallback"):
        errs.append("fallback must be set and must not be a normal topic")
    excludes: dict[str, set[str]] = {}
    for t in tax["topics"]:
        tid = t["id"]
        if t.get("status", "active") == "deprecated":
            if t.get("merged_into") not in live:
                errs.append(f"{tid}: deprecated topic needs merged_into pointing at an active topic")
            continue
        if len(t.get("definition", "")) < 20:
            errs.append(f"{tid}: definition missing or too short")
        if not t.get("include"):
            errs.append(f"{tid}: needs at least one include rule")
        if not t.get("exclude"):
            errs.append(f"{tid}: has no boundary (exclude) with a neighbour, so overlaps are undefined")
        if len([e for e in t.get("examples", []) if e.get("title")]) < MIN_EXAMPLES:
            errs.append(f"{tid}: needs at least {MIN_EXAMPLES} examples")
        excludes[tid] = set()
        for e in t.get("exclude", []):
            goto = e.get("goto")
            if not e.get("when"):
                errs.append(f"{tid}: an exclude rule has no 'when'")
            if goto == tid:
                errs.append(f"{tid}: exclude points at itself")
            elif goto not in live:
                errs.append(f"{tid}: exclude points at unknown or inactive topic {goto!r}")
            else:
                excludes[tid].add(goto)
    for a, targets in excludes.items():  # a boundary must be documented from both sides
        for b in targets:
            if a not in excludes.get(b, set()):
                errs.append(f"one-sided boundary: {a} sends notes to {b}, but {b} never says when to send them back")
    if store:
        known = live | {t["id"] for t in tax["topics"]} | {tax.get("fallback")}
        for note in store.rglob("*.md"):
            if any(p.startswith(".") for p in note.relative_to(store).parts):
                continue
            m = re.search(r'^topic:\s*"?([^"\n]+)"?\s*$', note.read_text(encoding="utf-8", errors="ignore")[:3000], re.M)
            if m and m.group(1) not in known:
                errs.append(f"{note.relative_to(store)}: topic {m.group(1)!r} is not in the taxonomy")
    return errs


def render(tax: dict) -> str:
    """The routing section of the model prompt, generated from data (never hand-edited)."""
    out = ["## Topics (closed list: use exactly one id, never invent one)"]
    for t in active(tax):
        out += ["", f"### {t['id']}", f"Definition: {t['definition']}", "Belongs here:"]
        out += [f"- {x}" for x in t["include"]]
        out += ["Does NOT belong (send elsewhere):"]
        out += [f"- {e['when']} -> {e['goto']}" for e in t["exclude"]]
        out += ["Examples:"] + [f"- {e['title']}" for e in t["examples"]]
    out += ["", f"### {tax['fallback']} (fallback)", "Use when no topic fits or the text is too thin to tell. Never guess a topic to avoid it.",
            "", "## Forms (metadata, never a folder)", ", ".join(tax["forms"]), "", "## Routing rules, in order"]
    out += [f"{i}. {r}" for i, r in enumerate(tax["rules"], 1)]
    return "\n".join(out)


def json_schema(tax: dict) -> str:
    """Enrichment output schema, enum built from the live taxonomy. Advisory: agy does not
    enforce it (it happily returned an out-of-enum value), so results are re-validated."""
    topics = topic_ids(tax) + [tax["fallback"]]
    text = {"type": "string"}
    schema = {
        "type": "object",
        "properties": {
            "id": text, "topic": {"type": "string", "enum": topics}, "form": {"type": "string", "enum": tax["forms"]},
            "action": {"type": "string", "enum": list(ACTIONS)}, "confidence": {"type": "string", "enum": list(CONFIDENCE)},
            "summary": text, "key_points": {"type": "array", "items": text}, "entities": {"type": "array", "items": text},
            "answers": {"type": "array", "items": text}, "secondary_topics": {"type": "array", "items": {"type": "string", "enum": topics}},
            "proposed_topic": text,
        },
        "required": ["id", "topic", "form", "action", "confidence", "summary"],
    }
    return json.dumps({"type": "object", "properties": {"results": {"type": "array", "items": schema}}, "required": ["results"]}, ensure_ascii=False)


def validate_result(row: dict, tax: dict) -> list[str]:
    """Re-check one model answer against the live taxonomy. The model is never trusted."""
    errs = []
    if row.get("topic") not in topic_ids(tax) + [tax["fallback"]]:
        errs.append(f"topic {row.get('topic')!r} is not in the taxonomy")
    if row.get("form") not in tax["forms"]:
        errs.append(f"form {row.get('form')!r} is not allowed")
    if row.get("action") not in ACTIONS:
        errs.append(f"action {row.get('action')!r} is not allowed")
    if row.get("confidence") not in CONFIDENCE:
        errs.append(f"confidence {row.get('confidence')!r} is not allowed")
    for s in row.get("secondary_topics") or []:
        if s not in topic_ids(tax):
            errs.append(f"secondary topic {s!r} is not in the taxonomy")
    if row.get("topic") == tax["fallback"] and not row.get("proposed_topic") and row.get("action") != "noise":
        errs.append("fallback topic needs a proposed_topic")
    if len(row.get("summary", "")) < 40 and row.get("action") != "noise":
        errs.append("summary missing or too short")
    return errs
