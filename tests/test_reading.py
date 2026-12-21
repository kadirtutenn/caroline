import json

from caroline import curate as C
from caroline import reading as R

FILLER = "Bu cümle kaynaktaki somut bir ayrıntıyı anlatır ve okuyucuya öğretir. " * 3
SKILL = "\n\n## Skill taslağı\n**Ad:** git-context\n**Ne zaman kullanılır:** proje bağlamı kaybolunca\n**Adımlar:**\n1. Depoyu aç."


def good_note(title="Frame: ajanlar için ortam", decision="Bilgi"):
    return (f"# {title}\n\n> **Karar: {decision}** · **Süre:** 1 dk\n\n## Nedir?\n{FILLER}\n\n"
            f"## Nasıl çalışır?\n- {FILLER}\n\n## Sana ne katar?\nAjan bağlamı için.\n\n## Bilgi kaydı\n- **Frame**: bağlamı git'te tutar. Ne zaman: uzun projelerde."
            + (SKILL if decision == "Skill taslağı" else "") + "\n")


def vault(tmp_path, extra=None):
    store = tmp_path / "Caroline"
    note = store / "Knowledge/Technical/AI-Agents/a.md"
    note.parent.mkdir(parents=True)
    body = "A readable body about a tool that stores project context in git. " * 30
    note.write_text(f'---\ntype: Knowledge\nsource_url: "https://github.com/x/frame"\ncaptured_at: "t"\ntopic: "Knowledge/Technical/AI-Agents"\nform: "tool"\n'
                    f'entities: ["Frame"]\ntriage_action: "read"\nenriched_version: 1\n---\n\n# Frame\n\n## Readable text\n{body}\n', encoding="utf-8")
    for path, text in (extra or {}).items():
        (store / path).parent.mkdir(parents=True, exist_ok=True)
        (store / path).write_text(text, encoding="utf-8")
    return store, note


def asker(fn):
    def ask(prompt):
        ids = [m for m in json.loads(prompt.split("# Sources\n", 1)[1])["sources"]]
        return "\n".join(f"=== NOTE {s['id']} ===\n{fn(s)}\n=== END ===" for s in ids)
    return ask


def test_reading_note_is_written_with_metadata_and_linked_from_the_source(tmp_path):
    store, note = vault(tmp_path)
    rep = R.generate(store, asker(lambda s: good_note()), "t")
    assert rep["written"] == 1 and rep["failed"] == {}
    digest = store / "Reading/Digests/digest-a.md"
    text = digest.read_text(encoding="utf-8")
    assert C.fm_get(text, "decision") == "Bilgi" and C.fm_get(text, "read_status") == "unread" and C.fm_get(text, "read_minutes") == "1"
    assert C.fm_get(text, "source_note") == "Knowledge/Technical/AI-Agents/a.md" and "## Sana ne katar?" in text
    assert "Bilgi kaydı" not in text  # the card only: extras go where the assistant keeps them
    page = (store / "Knowledge/Technical/AI-Agents/_Bilgi.md").read_text(encoding="utf-8")
    assert "- **Frame**: bağlamı git'te tutar." in page and "[[Knowledge/Technical/AI-Agents/a|kaynak]]" in page
    assert C.fm_get(note.read_text(encoding="utf-8"), "reading_note") == "[[Reading/Digests/digest-a]]"
    assert R.generate(store, asker(lambda s: good_note()), "t")["written"] == 0  # idempotent


def test_invalid_answers_are_never_written(tmp_path):
    store, note = vault(tmp_path)
    for bad in (good_note(decision="Belki"), good_note().replace("## Sana ne katar?", "## Yapılacaklar"), "# short\n\n> **Karar: Bilgi**. x",
                good_note().replace("## Nedir?\n", "## Nedir?\n" + FILLER * 30), good_note(decision="Skill taslağı").replace("**Ad:** git-context", ""), good_note() + "\nYoruma yaz, DM'den atayım."):
        rep = R.generate(store, asker(lambda s, b=bad: b), "t")
        assert rep["written"] == 0 and rep["failed"], bad[:30]
    assert not (store / "Reading/Digests/digest-a.md").exists() and "reading_note" not in note.read_text(encoding="utf-8")


def test_a_legacy_digest_of_the_same_source_is_upgraded_in_place_with_a_backup(tmp_path):
    legacy = '---\ntype: Digest\ncanonical_uri: "https://github.com/x/frame/"\n---\n# Old short card\n'
    store, _ = vault(tmp_path, {"Reading/Digests/digest-old-name.md": legacy})
    rep = R.generate(store, asker(lambda s: good_note()), "run1")
    assert rep["upgraded_legacy"] == 1 and (store / "Reading/Digests/digest-old-name.md").is_file() and not (store / "Reading/Digests/digest-a.md").exists()
    assert "Sana ne katar" in (store / "Reading/Digests/digest-old-name.md").read_text(encoding="utf-8")
    assert "Old short card" in (store / ".curate/backups/run1/Reading/Digests/digest-old-name.md").read_text(encoding="utf-8")


def test_tidy_fixes_the_markdown_slips_seen_in_real_notes_and_is_idempotent():
    raw = ("> **Karar: Dene**. Neden.\n> **Süre:** 1 dk · **Kimin için:** x\n\n## Ne yapmalıyım?\n1. Bir\n2. İki\n3. Üç\n**Denemeden önce kontrol et:** risk\n"
           "**Işe yaradığını nasıl anlarsın:** sonuç\n\n## Önemli ayrıntılar\n| Özellik | Değer |\n|---|---|\n| Model | CUA-S1 |\n| Lisans | Kaynakta yok |\n| Fiyat | Belirtilmemiş |\n")
    out = R.tidy(raw)
    assert "3. Üç\n\n**Denemeden önce kontrol et:**" in out and "risk\n\n**Işe yaradığını" in out
    assert "> **Karar: Dene**. Neden.\n>\n> **Süre:**" in out
    assert "CUA-S1" in out and "Kaynakta yok" not in out and "Belirtilmemiş" not in out
    assert R.tidy(out) == out
    only_gaps = "## Önemli ayrıntılar\n| Özellik | Değer |\n|---|---|\n| Lisans | Kaynakta yok |\n"
    assert "|" not in R.tidy(only_gaps)  # a table with nothing left is dropped whole


def test_repair_tidies_existing_notes_once(tmp_path):
    store, note = vault(tmp_path)
    R.generate(store, asker(lambda s: good_note()), "t")
    digest = store / "Reading/Digests/digest-a.md"
    digest.write_text(digest.read_text(encoding="utf-8") + "\n1. Bir\n**Denemeden önce kontrol et:** risk\n", encoding="utf-8")
    assert R.repair(store) == 1 and R.repair(store) == 0


def test_a_method_becomes_a_skill_draft_once_and_is_never_overwritten(tmp_path):
    store, note = vault(tmp_path)
    R.generate(store, asker(lambda s: good_note(decision="Skill taslağı")), "t")
    draft = store / "Skills/Taslak/git-context.md"
    text = draft.read_text(encoding="utf-8")
    assert C.fm_get(text, "status") == "draft" and "1. Depoyu aç." in text and "henüz denenmedi" in text
    draft.write_text(text + "\nDenendi: işe yaradı.\n", encoding="utf-8")
    R.keep(store, note, "x", R.split_card(good_note(decision="Skill taslağı"))[1])
    assert "Denendi" in draft.read_text(encoding="utf-8")
    assert (store / "Knowledge/Technical/AI-Agents/_Bilgi.md").read_text(encoding="utf-8").count("Frame") == 1  # once per source
