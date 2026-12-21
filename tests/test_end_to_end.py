"""One link in, everything out: note, reading card, knowledge line, skill draft and PDFs, through the real CLI and a fake AI."""

import plistlib
import sys

from caroline import cli, phone, service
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


def test_a_shared_link_becomes_a_note_a_card_knowledge_and_a_skill_draft(tmp_path, monkeypatch):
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

    folder = store / "Knowledge/Technical/AI-Agents"
    assert list(folder.glob("plan-files-*.md")) and "**Plan file**" in (folder / "_Bilgi.md").read_text(encoding="utf-8")
    assert "1. Read the plan." in (store / "Skills/Taslak/resume-from-plan.md").read_text(encoding="utf-8")
    assert list((store / "Reading/Digests").glob("*.md"))
    assert (tmp_path / "phone/00-Durum.pdf").is_file() and list((tmp_path / "phone").glob("*/K001 *.pdf"))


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
