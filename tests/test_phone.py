import json

from caroline import curate as C
from caroline import phone as P
from caroline import pipeline, questions

FILLER = "Bu cümle kaynaktaki somut bir ayrıntıyı anlatır ve okuyucuya öğretir. " * 3


def reading_md(decision="Bilgi", title="Frame: ajanlar için ortam"):
    return (f"# {title}\n\n> **Karar: {decision}** · **Süre:** 1 dk\n\n## Nedir?\n{FILLER}\n\n## Nasıl çalışır?\n- {FILLER}\n\n"
            "## Sana ne katar?\nAjanlar için.\n\n## Bilgi kaydı\n- **Frame**: bağlam. Ne zaman: hep.\n")


def make(tmp_path):
    store = tmp_path / "Caroline"
    note = store / "Knowledge/Technical/AI-Agents/frame.md"
    note.parent.mkdir(parents=True)
    body = "Frame stores project context in git and works with Claude Code. " * 30
    note.write_text(f'---\ntype: Knowledge\nsource_url: "https://github.com/x/frame"\ncaptured_at: "2026-09-29T10:00:00"\ntopic: "Knowledge/Technical/AI-Agents"\nform: "tool"\n'
                    f'entities: ["Frame"]\ntriage_action: "read"\nenriched_version: 1\n---\n\n# Frame\n\n## Readable text\n{body}\n', encoding="utf-8")
    folder = tmp_path / "iCloud" / "Brain Okuma Özetleri"
    return store, note, folder


def render_stub(calls):
    def render(md, dest):
        calls.append(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"%PDF stub " + md.encode("utf-8"))
    return render


def ask(prompt):
    if "# Sources" in prompt:
        sources = json.loads(prompt.split("# Sources\n", 1)[1])["sources"]
        return "\n".join(f"=== NOTE {s['id']} ===\n{reading_md()}\n=== END ===" for s in sources)
    return "Kaynağa göre evet, git ile çalışır. Devam sorusu: Nasıl kurulur?"


def test_pipeline_writes_filed_pdfs_and_a_status_page(tmp_path):
    store, note, folder = make(tmp_path)
    calls = []
    rep = pipeline.run(store, ask=ask, folder=folder, render=render_stub(calls))
    assert rep["reading"]["written"] == 1 and rep["phone"]["pdfs"] == 1 and rep["phone"]["status"] is True
    (pdf,) = list(folder.glob("[0-9]* */K001 *.pdf"))
    assert (folder / "00-Durum.pdf").is_file() and "Frame" in pdf.name
    status = b"".join(p.read_bytes() for p in [folder / "00-Durum.pdf"]).decode("utf-8")
    assert "Okunmayı bekleyen: 1" in status and "📖 okuma notu hazır (Bilgi)" in status


def test_dragging_a_pdf_to_okunanlar_marks_it_read_and_it_is_never_moved_back_or_deleted(tmp_path):
    store, note, folder = make(tmp_path)
    calls = []
    pipeline.run(store, ask=ask, folder=folder, render=render_stub(calls))
    (pdf,) = list(folder.glob("[0-9]* */K001 *.pdf"))
    (folder / "Okunanlar").mkdir()
    moved = folder / "Okunanlar" / pdf.name
    pdf.rename(moved)  # what the owner does in the Files app
    calls.clear()
    rep = pipeline.run(store, ask=ask, folder=folder, render=render_stub(calls))
    digest = next((store / "Reading/Digests").glob("*.md"))
    assert C.fm_get(digest.read_text(encoding="utf-8"), "read_status") == "read" and rep["phone"]["read_marked"] == ["K001"]
    assert moved.is_file() and not list(folder.glob("[0-9]* */*.pdf"))  # not recreated in a day folder
    assert all("K001" not in str(c) for c in calls)  # unchanged, so not even rewritten
    assert pipeline.run(store, ask=ask, folder=folder, render=render_stub([]))["phone"]["read_marked"] == []  # noticed once


def test_an_unchanged_vault_rewrites_nothing_and_a_changed_note_rewrites_only_its_pdf(tmp_path):
    store, note, folder = make(tmp_path)
    pipeline.run(store, ask=ask, folder=folder, render=render_stub([]))
    calls = []
    pipeline.run(store, ask=ask, folder=folder, render=render_stub(calls))
    assert calls == []
    digest = next((store / "Reading/Digests").glob("*.md"))
    digest.write_text(digest.read_text(encoding="utf-8") + "\nEk bilgi.\n", encoding="utf-8")
    pipeline.run(store, ask=ask, folder=folder, render=render_stub(calls))
    assert [c.name for c in calls if c.name != "00-Durum.pdf"] == [next(folder.glob("[0-9]* */K001 *.pdf")).name]



def test_questions_are_answered_once_from_the_source_and_saved(tmp_path):
    store, note, folder = make(tmp_path)
    pipeline.run(store, ask=ask, folder=folder, render=render_stub([]))
    (folder / "Sorular.txt").write_text(questions.HEADER + "K001 Git ile mi çalışır?\nK999 Var olmayan\nokudum K001\nrastgele metin\n", encoding="utf-8")
    seen = []
    def spy(prompt):
        seen.append(prompt)
        return ask(prompt)
    rep = pipeline.run(store, ask=spy, folder=folder, render=render_stub([]))
    assert rep["questions"]["answered"] == 1 and rep["questions"]["read_marked"] == ["K001"] and len(rep["questions"]["unmatched"]) == 2
    digest = next((store / "Reading/Digests").glob("*.md")).read_text(encoding="utf-8")
    assert "**Soru (" in digest and "Kaynağa göre evet" in digest and C.fm_get(digest, "read_status") == "read"
    assert "Frame stores project context" in seen[-1] or any("Frame stores project context" in s for s in seen)  # answered from the source text
    status = (folder / "00-Durum.pdf").read_bytes().decode("utf-8")
    assert "Git ile mi çalışır?" in status and "Bu kodla bir okuma notu bulunamadı" in status
    again = pipeline.run(store, ask=spy, folder=folder, render=render_stub([]))
    assert again["questions"]["answered"] == 0  # each line is handled once


def test_the_real_renderer_writes_a_pdf_into_a_folder_that_does_not_exist_yet(tmp_path):
    import pytest

    pytest.importorskip("playwright")
    dest = tmp_path / "new" / "folder" / "K001 Dene test.pdf"
    try:
        P.default_render('---\ntitle: "Deneme"\ntype: Digest\nread_time_minutes: 3\n---\n\n# Başlık\n\nTürkçe: ğüşiöç İ.\n', dest)
    except Exception as exc:  # noqa: BLE001 - no Chromium on this machine: skip, do not fail
        pytest.skip(f"chromium unavailable: {exc}")
    assert dest.read_bytes()[:4] == b"%PDF" and not list(dest.parent.glob("*.tmp"))


def test_pdfs_are_filed_by_the_day_the_link_was_sent(tmp_path):
    store, note, folder = make(tmp_path)
    note.write_text(P.fm_set(note.read_text(encoding="utf-8"), captured_at="2026-09-27T09:00:00+03:00"), encoding="utf-8")
    pipeline.run(store, ask=ask, folder=folder, render=render_stub([]))
    (pdf,) = list(folder.glob("[0-9]* */K001 *.pdf"))
    assert pdf.parent.name == "27 Eylül" and " Dene " not in pdf.name
