import json
import shutil
from pathlib import Path

from caroline import curate as C
from caroline import topics as T

MUSIC = {"id": "Knowledge/Music", "definition": "Music, albums, instruments and concerts.", "include": ["albums"],
         "exclude": [{"when": "a film soundtrack", "goto": "Hobbies/Cinema", "back_when": "a note about an album or band"}],
         "examples": ["Album one", "Concert two"]}


def note(url, title, body="A readable body about the subject that is long enough to count as real content. " * 3, captured="2026-09-29T10:00:00+00:00"):
    return f'---\ntype: Inbox\ndescription: "Shared link captured from phone"\ntags: [phone, link, inbox]\nsource_url: "{url}"\ncaptured_at: "{captured}"\n---\n\n# {title}\n\nSource: {url}\n\n## Readable text\n{body}\n'


def vault(tmp_path, notes: dict[str, str]) -> Path:
    store = tmp_path / "Caroline"
    for path, text in notes.items():
        (store / path).parent.mkdir(parents=True, exist_ok=True)
        (store / path).write_text(text, encoding="utf-8")
    return store


def fake(topic_for, action="read", confidence="high"):
    def ask(prompt):
        if "Draft ONE new topic" in prompt:
            return json.dumps({"topic": MUSIC})
        batch = json.loads(prompt.split("# Batch\n", 1)[1])
        rows = []
        for n in batch["notes"]:
            topic = topic_for(n["title"])
            rows.append({"id": n["id"], "topic": topic, "form": "tool", "action": action, "confidence": confidence, "summary": "Bu araç açık kaynaktır ve şu işi yapar: " + n["title"],
                         "key_points": ["nokta bir"], "entities": ["Foo"], "answers": ["Nedir?"], "secondary_topics": [],
                         "proposed_topic": "Music" if topic == "Inbox/Review" else ""})
        return json.dumps({"results": rows})
    return ask


ROUTE = lambda t: "Hobbies/Cinema" if "film" in t else "Knowledge/Technical/Dev-Tools"


def test_dedupe_enrich_route_and_idempotence(tmp_path):
    store = vault(tmp_path, {
        "Inbox/a.md": note("https://x.com/i/status/1", "A useful tool"),
        "Ideas/a.md": note("https://x.com/i/status/1?s=20", "A useful tool"),  # same link, older copy
        "Inbox/b.md": note("https://x.com/i/status/2", "A great film"),
        "Inbox/index.md": "# Inbox\n- [[a]]\n- [[b]]\n",
    })
    rep = C.run(store, fake(ROUTE))
    assert rep["duplicates"] == 1 and rep["enriched"] == 2 and rep["failed"] == {}
    twin = store / ".trash/duplicates/a.md"
    assert twin.is_file() and C.fm_get(twin.read_text(encoding="utf-8"), "duplicate_of") == "Inbox/a.md"  # the older Ideas copy lost
    moved = store / "Knowledge/Technical/Dev-Tools/a.md"
    text = moved.read_text(encoding="utf-8")
    assert "## Özet" in text and C.fm_get(text, "topic") == "Knowledge/Technical/Dev-Tools" and C.fm_get(text, "enriched_version") == "1"
    assert (store / "Hobbies/Cinema/b.md").is_file() and not (store / "Inbox/b.md").exists()
    assert "[[b]]" not in (store / "Inbox/index.md").read_text(encoding="utf-8")
    assert list((store / ".curate/backups").rglob("b.md"))  # backed up before the move
    assert C.run(store, fake(ROUTE))["to_enrich"] == 0  # idempotent
    assert len(C.read_golden(store)) == 2


def test_invalid_model_answer_is_rejected_and_note_stays(tmp_path):
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "A useful tool")})
    rep = C.run(store, fake(lambda t: "Made/Up/Topic"))
    assert rep["enriched"] == 0 and list(rep["failed"].values())[0][0].startswith("topic 'Made/Up/Topic'")
    assert (store / "Inbox/a.md").is_file() and "enriched_version" not in (store / "Inbox/a.md").read_text(encoding="utf-8")


def test_noise_goes_to_archive_not_deleted(tmp_path):
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "Buy my course", body="Comment X and I DM you. " * 20)})
    C.run(store, fake(ROUTE, action="noise"))
    assert (store / "Archive/Noise/a.md").is_file()


def test_login_wall_is_empty_capture(tmp_path):
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "Never miss a post from someone", body="Sign up for Instagram to stay in the loop.")})
    C.run(store, fake(ROUTE, action="noise"))
    assert (store / "Archive/EmptyCapture/a.md").is_file()


def test_taxonomy_problem_blocks_the_run(tmp_path):
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "tool")})
    bad = T.load_topics()
    bad["topics"][0]["exclude"] = []
    (store / "Taxonomy").mkdir()
    (store / "Taxonomy/topics.json").write_text(json.dumps(bad), encoding="utf-8")
    rep = C.run(store, fake(ROUTE))
    assert rep["ok"] is False and rep["stage"] == "taxonomy check" and (store / "Inbox/a.md").is_file()


def test_owner_correction_becomes_a_human_label(tmp_path):
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "A useful tool")})
    C.run(store, fake(ROUTE))
    (store / "Knowledge/Design").mkdir(parents=True)
    shutil.move(store / "Knowledge/Technical/Dev-Tools/a.md", store / "Knowledge/Design/a.md")  # the owner disagrees
    rep = C.run(store, fake(ROUTE))
    assert rep["corrections"] == 1
    human = [r for r in C.read_golden(store) if r["source"] == "human"]
    assert human and human[0]["topic"] == "Knowledge/Design"
    assert C.fm_get((store / "Knowledge/Design/a.md").read_text(encoding="utf-8"), "topic") == "Knowledge/Design"
    assert "Confirmed by the owner for Knowledge/Design" in C.learned_block(store, T.load_topics(store))


def unfit(tmp_path, n=5):
    return vault(tmp_path, {f"Inbox/m{i}.md": note(f"https://x.com/i/status/{i}", f"Album number {i}") for i in range(n)})


def test_new_topic_is_added_automatically_when_every_gate_passes(tmp_path):
    store2 = unfit(tmp_path)

    def routed(prompt):  # a model that files albums under Music once Music exists in the prompt
        if "Draft ONE new topic" in prompt:
            return json.dumps({"topic": MUSIC})
        has_music = "### Knowledge/Music" in prompt
        return fake(lambda t: "Knowledge/Music" if has_music else "Inbox/Review")(prompt)

    out = C.run(store2, routed)
    assert out["proposal"]["status"] == "accepted", out["proposal"]
    tax = T.load_topics(store2)
    assert tax["version"] == 2 and "Knowledge/Music" in T.topic_ids(tax) and T.check(tax) == []
    cinema = next(t for t in tax["topics"] if t["id"] == "Hobbies/Cinema")
    assert any(e["goto"] == "Knowledge/Music" for e in cinema["exclude"])  # boundary is two-sided
    assert (store2 / "Taxonomy/history/topics-v1.json").is_file()
    assert len(list((store2 / "Knowledge/Music").glob("m*.md"))) == 5
    assert "restored v1" in C.rollback(store2) and T.load_topics(store2)["version"] == 1


def test_proposal_is_rejected_when_the_gate_fails(tmp_path):
    store = unfit(tmp_path)
    out = C.run(store, fake(lambda t: "Inbox/Review"))  # the model never routes anything to the new topic
    assert out["proposal"]["status"] == "gate_failed"
    assert T.load_topics(store)["version"] == 1 and not (store / "Taxonomy/history").exists()


def test_hand_written_note_never_loses_to_a_raw_capture(tmp_path):
    curated = note("https://x.com/i/status/1", "Curated digest").replace('description: "Shared link captured from phone"', 'description: "My own analysis of the idea"')
    store = vault(tmp_path, {"Ideas/curated.md": curated, "Inbox/raw.md": note("https://x.com/i/status/1", "Raw copy")})
    assert C.dedupe(store, "t") == [] and (store / "Ideas/curated.md").is_file() and (store / "Inbox/raw.md").is_file()


def test_duplicates_with_the_same_filename_do_not_collide(tmp_path):
    same = "https://x.com/i/status/1"
    store = vault(tmp_path, {"Hobbies/x.md": note(same, "Keep me"), "Ideas/x.md": note(same + "?s=1", "old A"), "Inbox/x.md": note(same + "?s=2", "old B")})
    assert len(C.dedupe(store, "t")) == 2
    assert len(list((store / ".trash/duplicates").glob("x*.md"))) == 2 and (store / "Hobbies/x.md").is_file()



def test_watcher_runs_the_curator(tmp_path, monkeypatch):
    from caroline import watcher

    monkeypatch.setattr("caroline.pipeline.run", lambda store: {"ok": True, "enriched": 3, "duplicates": 0})
    monkeypatch.setattr(watcher, "candidate_link_inboxes", lambda *a: [])
    monkeypatch.setattr(watcher, "candidate_file_inboxes", lambda *a: [])
    out = watcher.run_once(tmp_path / "store")
    assert out["curate"]["enriched"] == 3 and out["ok"] is True


def test_a_model_outage_never_breaks_the_import_pipeline(tmp_path, monkeypatch):
    from caroline import watcher

    def boom(store):
        raise RuntimeError("agy signed out")

    monkeypatch.setattr("caroline.pipeline.run", boom)
    monkeypatch.setattr(watcher, "candidate_link_inboxes", lambda *a: [])
    monkeypatch.setattr(watcher, "candidate_file_inboxes", lambda *a: [])
    out = watcher.run_once(tmp_path / "store")
    assert out["ok"] is True and out["curate"]["skipped"] == "agy signed out"


def test_metadata_lists_never_repeat_a_value(tmp_path):
    """Regression: 'JEV' and 'Jev' became the tag 'jev' twice, the search index rejected the chunk and its
    whole refresh rolled back, so search went blind to every new note."""
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "A useful tool")})

    def ask(prompt):
        batch = json.loads(prompt.split("# Batch\n", 1)[1])
        return json.dumps({"results": [{"id": n["id"], "topic": "Knowledge/Technical/Dev-Tools", "form": "tool", "action": "read", "confidence": "high", "summary": "x" * 60,
                                        "key_points": [], "entities": ["JEV", "Jev", "jev"], "answers": [], "secondary_topics": ["Hobbies/Games", "Hobbies/Games"], "proposed_topic": ""} for n in batch["notes"]]})

    C.run(store, ask)
    text = (store / "Knowledge/Technical/Dev-Tools/a.md").read_text(encoding="utf-8")
    assert json.loads(C.fm_get(text, "tags")) == ["dev-tools", "tool", "jev"] and json.loads(C.fm_get(text, "entities")) == ["JEV"]
    assert json.loads(C.fm_get(text, "secondary_topics")) == ["Hobbies/Games"]
    broken = C.fm_set(text, tags=["a", "a", "b"])  # a note damaged by an older run
    (store / "Knowledge/Technical/Dev-Tools/a.md").write_text(broken, encoding="utf-8")
    assert C.repair_lists(store) == 1 and json.loads(C.fm_get((store / "Knowledge/Technical/Dev-Tools/a.md").read_text(encoding="utf-8"), "tags")) == ["a", "b"]


def test_description_carries_the_whole_summary_because_search_only_shows_that(tmp_path):
    store = vault(tmp_path, {"Inbox/a.md": note("https://x.com/i/status/1", "A useful tool")})
    C.run(store, fake(ROUTE))
    path = store / "Knowledge/Technical/Dev-Tools/a.md"
    text = path.read_text(encoding="utf-8")
    summary = C.fm_get(text, "description")
    assert summary.startswith("Bu araç açık kaynaktır ve şu işi yapar") and len(summary) > 40
    path.write_text(C.fm_set(text, description="Shared link captured from phone"), encoding="utf-8")  # an old note
    assert C.sync_descriptions(store) == 1 and C.fm_get(path.read_text(encoding="utf-8"), "description") == summary


def test_ledger_rows_follow_the_live_note_and_trash_is_hidden_from_search(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    url = "https://x.com/i/status/1"
    store = vault(tmp_path, {"Inbox/a.md": note(url, "Keep"), "Ideas/a.md": note(url + "?s=1", "Old copy")})
    ledger = store / "Inbox" / "shared-links.md"
    ledger.write_text(f"| ✅ PROCESSED | t | t | `{url}` | `_to_delete/duplicates/a.md` |\n| ✅ PROCESSED | t | t | `https://x.com/i/status/8` | `Gone/missing.md` |\n| ✅ PROCESSED | t | t | `https://reddit.com/odd-variant` | `Old/Folder/a.md` |\n", encoding="utf-8")
    rep = C.run(store, fake(ROUTE))
    assert rep["duplicates"] == 1
    row = ledger.read_text(encoding="utf-8").splitlines()[0]
    assert "Knowledge/Technical/Dev-Tools/a.md" in row and "_to_delete" not in row
    assert "Gone/missing.md" in ledger.read_text(encoding="utf-8")  # unknown links are left alone, never invented
    assert "`Old/Folder/a.md`" not in ledger.read_text(encoding="utf-8")  # same filename, different URL spelling: still re-pointed
    assert all(".trash" not in str(p) for p in C.vault_notes(store))  # the search index skips dot-directories too


def test_a_second_curation_changes_nothing_the_watcher_polls(tmp_path, monkeypatch):
    """The always-on watcher polls Inbox/ and the iCloud ledger every 15 s. If a curation run rewrote either
    while nothing changed, the watcher would see a 'change' and run again, forever."""
    from caroline import watcher

    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    icloud = home / "Library/Mobile Documents/com~apple~CloudDocs/Brain-Link-Inbox"
    icloud.mkdir(parents=True)
    url = "https://x.com/i/status/1"
    store = vault(tmp_path, {"Inbox/a.md": note(url, "A useful tool"), "Ideas/a.md": note(url + "?s=1", "Old copy")})
    row = f"| ✅ PROCESSED | t | t | `{url}` | `Inbox/a.md` |\n"
    (icloud / "shared-links.md").write_text(row, encoding="utf-8")
    (store / "Inbox" / "shared-links.md").write_text(row, encoding="utf-8")
    C.run(store, fake(ROUTE))  # the real work happens here
    watched = [store / "Inbox", icloud]
    before = watcher.snapshot(watched)
    rep = C.run(store, fake(ROUTE))
    assert rep["enriched"] == 0 and rep["duplicates"] == 0 and rep["ledger_rows_fixed"] == 0
    assert watcher.snapshot(watched) == before


def test_an_unreviewed_reimport_never_beats_the_note_the_owner_will_review(tmp_path):
    """Regression: the re-imported Inbox copy got enriched, outranked the Archive original, and the original was trashed."""
    url = "https://x.com/i/status/1"
    reimport = C.fm_set(note(url, "Same post"), enriched_version=1)  # even fully enriched
    store = vault(tmp_path, {"Archive/EmptyCapture/a.md": note(url, "Same post"), "Inbox/a.md": reimport})
    C.dedupe(store, "t")
    assert (store / "Archive/EmptyCapture/a.md").is_file() and not (store / "Inbox/a.md").exists()


def test_repeated_losers_with_the_same_name_never_abort_the_run(tmp_path):
    url = "https://x.com/i/status/1"
    store = vault(tmp_path, {"Archive/x.md": note(url, "Keep")})
    trash = store / ".trash/duplicates"
    trash.mkdir(parents=True)
    for name in ("x.md", "x--Inbox.md", "x--Inbox-2.md"):
        (trash / name).write_text("old", encoding="utf-8")
    (store / "Inbox").mkdir()
    (store / "Inbox/x.md").write_text(note(url + "?s=1", "again"), encoding="utf-8")
    C.dedupe(store, "t")
    assert (trash / "x--Inbox-3.md").is_file() and (store / "Archive/x.md").is_file()


def test_a_note_remembers_the_url_as_it_was_shared_and_survives_redirects(tmp_path, monkeypatch):
    from caroline.phone_links import Article, import_links

    store = tmp_path / "Brain"
    source = tmp_path / "links.txt"
    source.write_text("https://share.example/short\n", encoding="utf-8")
    fetched = []

    def fake_fetch(url):
        fetched.append(url)
        return Article(url=url, final_url="https://long.example/article?ref=1", title="T", description="d", text="A long enough story about a redirect.")

    monkeypatch.setattr("caroline.phone_links.fetch_article", fake_fetch)
    import_links(source, store)
    (note_path,) = [p for p in (store / "Inbox").glob("*.md") if p.name != "shared-links.md"]
    text = note_path.read_text(encoding="utf-8")
    assert C.shared_of(text) == ["https://share.example/short"]
    dest = store / "Knowledge"
    dest.mkdir()
    note_path.rename(dest / note_path.name)  # promoted away from Inbox, no ledger involved
    import_links(source, store)
    assert fetched == ["https://share.example/short"]  # the second import knew the shared form from the note itself


def test_ledger_urls_are_written_into_old_notes_once_and_never_again(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    store = vault(tmp_path, {"Knowledge/a.md": note("https://long.example/a", "Old note")})
    (store / "Inbox").mkdir()
    ledger = store / "Inbox" / "shared-links.md"
    ledger.write_text("| ✅ PROCESSED | t | t | `https://share.example/s` | `Knowledge/a.md` |\n", encoding="utf-8")
    assert C.sync_ledger(store) >= 1
    assert C.shared_of((store / "Knowledge/a.md").read_text(encoding="utf-8")) == ["https://share.example/s"]
    from caroline import watcher
    before = watcher.snapshot([store / "Inbox", store / "Knowledge"])
    assert C.sync_ledger(store) == 0 and watcher.snapshot([store / "Inbox", store / "Knowledge"]) == before


def test_failed_fetches_are_not_enriched_and_partial_captures_reach_the_model_as_captions(tmp_path):
    failed = note("https://x.com/i/status/1", "Shared link pending fetch").replace("captured_at:", 'fetch_status: failed\ncaptured_at:')
    partial = C.fm_set(note("https://x.com/i/status/2", "Thin reel", body="Long enough body about a reel and its caption " * 20), capture_status="partial", capture_reason="caption_only")
    store = vault(tmp_path, {"Inbox/f.md": failed, "Inbox/p.md": partial})
    seen = []

    def spy(prompt):
        seen.append(prompt)
        return fake(ROUTE)(prompt)

    rep = C.run(store, spy)
    assert rep["to_enrich"] == 1 and (store / "Inbox/f.md").is_file() and "enriched_version" not in (store / "Inbox/f.md").read_text(encoding="utf-8")
    assert '"capture": "caption"' in seen[0]  # a long body, but the importer said the substance may be in media
