"""One link in, everything out: note, reading card, knowledge line, skill draft and PDFs, through the real CLI and a fake AI."""

import plistlib
import re
import sys
from pathlib import Path

from caroline import cli, phone, questions, service, words
from caroline.phone_links import Article
from caroline.render import convert_markdown_to_html

FAKE_AI = '''
import json, sys
p = sys.stdin.read()
if "# Batch\\n" in p:
    notes = json.loads(p.split("# Batch\\n", 1)[1])["notes"]
    print(json.dumps({"results": [{"id": n["id"], "topic": "Knowledge/Technical/AI-Agents", "form": "guide", "action": "read", "confidence": "high",
          "summary": "A method for keeping project context in git so agents can resume work.", "key_points": ["commit the plan"], "entities": ["Git"],
          "answers": ["How do agents resume?"], "secondary_topics": [], "proposed_topic": ""} for n in notes]}))
else:
    for s in json.loads(p.split("# Sources\\n", 1)[1])["sources"]:
        words = "Agents read the plan file and continue from the last finished step. " * 4
        print(f"=== NOTE {s['id']} ===\\n# Plan file: resumable work\\n\\n> **Karar: Skill taslağı** · **Süre:** 1 dk\\n\\n## Nedir?\\n{words}\\n\\n## Nasıl çalışır?\\n- Commit it.\\n\\n"
              "## Sana ne katar?\\nLong tasks.\\n\\n## Bilgi kaydı\\n- **Plan file**: keeps state. Ne zaman: long tasks.\\n\\n"
              "## Skill taslağı\\n**Ad:** resume-from-plan\\n**Ne zaman kullanılır:** long tasks\\n**Adımlar:**\\n1. Read the plan.\\n=== END ===")
'''


def share_one_link(tmp_path, monkeypatch):
    ai = tmp_path / "ai.py"
    ai.write_text(FAKE_AI, encoding="utf-8")
    monkeypatch.setenv("CAROLINE_MODEL_CMD", f"{sys.executable} {ai}")
    monkeypatch.setenv("CAROLINE_READING_DIR", str(tmp_path / "phone"))
    monkeypatch.setattr("caroline.phone_links.fetch_article", lambda url: Article(url, url, "Plan files", "", "Keep a plan file in git and commit it after every step. " * 20))
    monkeypatch.setattr("caroline.pipeline.run.__defaults__", tuple(
        (lambda md, dest: (dest.parent.mkdir(parents=True, exist_ok=True), dest.write_text(md, encoding="utf-8"))) if d is phone.default_render else d
        for d in __import__("caroline.pipeline", fromlist=["run"]).run.__defaults__))
    inbox, store = tmp_path / "links", tmp_path / "vault"
    inbox.mkdir()
    (inbox / "links.txt").write_text("https://example.test/plan\n", encoding="utf-8")
    assert cli.main(["--store", str(store), "run", "--link-inbox", str(inbox)]) == 0
    return store, tmp_path / "phone", inbox


def test_a_shared_link_becomes_a_note_a_card_knowledge_and_a_skill_draft(tmp_path, monkeypatch):
    store, folder, _ = share_one_link(tmp_path, monkeypatch)
    topic = store / "Knowledge/Technical/AI-Agents"
    assert list(topic.glob("plan-files-*.md")) and "**Plan file**" in (topic / "_Bilgi.md").read_text(encoding="utf-8")
    assert "1. Read the plan." in (store / "Skills/Taslak/resume-from-plan.md").read_text(encoding="utf-8")
    assert "## Nedir?" in next((store / "Reading/Digests").glob("*.md")).read_text(encoding="utf-8")
    assert (folder / "00-Durum.pdf").is_file() and list(folder.glob("*/K001 *.pdf"))


def test_english_output_has_no_turkish_left_in_it(tmp_path, monkeypatch):
    monkeypatch.setenv("CAROLINE_LANG", "English")
    store, folder, inbox = share_one_link(tmp_path, monkeypatch)
    (folder / "Questions.txt").write_text("K999 is it there?\nread K001\n", encoding="utf-8")
    assert cli.main(["--store", str(store), "run", "--link-inbox", str(inbox)]) == 0

    topic = store / "Knowledge/Technical/AI-Agents"
    assert "When: long tasks" in (topic / "_Facts.md").read_text(encoding="utf-8")
    assert "**Name:** resume-from-plan" in (store / "Skills/Drafts/resume-from-plan.md").read_text(encoding="utf-8")
    assert "**Decision: Skill draft**" in next(folder.glob("*/K001 *.pdf")).read_text(encoding="utf-8")
    assert "No reading card has this code" in (folder / "00-Status.pdf").read_text(encoding="utf-8")
    assert 'read_status: "read"' in next((store / "Reading/Digests").glob("*.md")).read_text(encoding="utf-8")
    turkish = re.compile(r"[çğışöüÇĞİŞÖÜ]|Karar|Bilgi|Taslak|Okunan|Sorular|Durum|Nedir|kaynak|okuma")
    for root in (store, folder):
        for path in (p for p in root.rglob("*") if p.is_file()):
            assert not turkish.search(str(path.relative_to(root))), path
            assert not turkish.search(path.read_text(encoding="utf-8")), (path, turkish.search(path.read_text(encoding="utf-8")))


def test_every_file_in_the_vault_says_what_type_it_is(tmp_path, monkeypatch):
    store, _, _ = share_one_link(tmp_path, monkeypatch)
    files = [p for p in store.rglob("*.md") if ".curate" not in p.parts and p.name != "index.md"]
    types = {re.match(r"---\n(?:.*\n)*?type: (\w+)\n(?:.*\n)*?---\n", p.read_text(encoding="utf-8"))[1] for p in files}
    assert types == {"Inbox", "Digest", "Facts", "SkillDraft", "Ledger"}


def test_every_word_the_code_asks_for_has_a_translation(monkeypatch):
    source = "\n".join(p.read_text(encoding="utf-8") for p in Path(words.__file__).parent.glob("*.py"))
    asked = {m[2] for m in re.finditer(r"""\b(?:t|word)\((["'])((?:\\.|(?!\1).)+)\1\)""", source)}
    assert len(asked) > 40 and not {a.replace("\\'", "'") for a in asked} - words.EN.keys()
    assert set(phone.MONTHS) | {phone.READ_DIR, questions.HEADER} <= words.EN.keys()


def test_html_from_a_web_page_never_runs_in_the_pdf_renderer(tmp_path):
    note = tmp_path / "n.md"
    note.write_text('---\ntitle: "<script>x</script>"\n---\n\n# T\n\n<script>alert(1)</script>\n\n![x](https://tracker.example/p.png)\n', encoding="utf-8")
    html = convert_markdown_to_html(note)
    assert "<script" not in html and "<img" not in html


def test_the_background_service_carries_path_and_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("CAROLINE_LANG", "English")
    data = plistlib.loads(plistlib.dumps(service.payload(tmp_path, ["--interval", "15"])))
    assert data["EnvironmentVariables"]["CAROLINE_LANG"] == "English" and data["EnvironmentVariables"]["PATH"]
    assert data["ProgramArguments"][-3:] == ["watch", "--interval", "15"]
