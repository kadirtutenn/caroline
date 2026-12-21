import json
import shutil
from pathlib import Path

import pytest

from caroline import curate as C
from caroline import media as M


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(M, "SLEEP", 0)


def note(url, title="T", body="", extra=""):
    return f'---\ntype: Inbox\ndescription: "Shared link captured from phone"\nsource_url: "{url}"\nshared_urls: ["{url}"]\n{extra}captured_at: "t"\n---\n\n# {title}\n\n## Readable text\n{body}\n\n## Processing notes\n- x\n'


def vault(tmp_path, files):
    store = tmp_path / "Caroline"
    for path, text in files.items():
        (store / path).parent.mkdir(parents=True, exist_ok=True)
        (store / path).write_text(text, encoding="utf-8")
    return store


def fake_collector(files=("slide1.jpg", "slide2.jpg"), error=""):
    def collect(url, media_urls, folder):
        folder.mkdir(parents=True, exist_ok=True)
        paths = []
        for name in (files if not error else ()):
            (folder / name).write_bytes(b"\xff\xd8\xff" + b"0" * 2000)
            paths.append(folder / name)
        return M.Collected(files=paths, kind="carousel", error=error)
    return collect


def fake_ask(text_for):
    seen = []

    def ask(prompt, folder):
        seen.append(prompt)
        files = [f.strip() for f in prompt.split("aç (komut çalıştırma, yalnızca dosyaları görüntüle veya dinle): ", 1)[1].split(".\n", 1)[0].split(",")]
        rows = [{"file": f, "has_text": bool(text_for(f)), "text": text_for(f)} for f in files]
        return json.dumps({"response": json.dumps({"files": rows})})

    ask.seen = seen
    return ask


LONG = "Netryx Astra bir fotoğrafın nerede çekildiğini bulur. FaceCheck.ID yüz fotoğrafından kişiyi arar. Robin karanlık ağ için bir OSINT aracıdır. " * 2


def test_recovered_text_goes_into_the_note_and_the_note_returns_to_inbox(tmp_path):
    enriched = note("https://www.instagram.com/p/AAA/", "Bilmeniz gereken web siteleri!", extra='enriched_version: 1\ntopic: "Inbox/Review"\ntriage_action: "noise"\n') + f"\n{C.BEGIN}\n## Özet\nİçerik yok.\n{C.END}\n"
    store = vault(tmp_path, {"Archive/EmptyCapture/a.md": enriched})
    ask = fake_ask(lambda f: LONG + " Made by @creator_name" if f.endswith("slide1.jpg") else "")
    stats = M.recover(store, ask=ask, collector=fake_collector(), run="r1")
    assert stats["recovered"] == 1 and stats["candidates"] == 1
    moved = store / "Inbox/a.md"
    text = moved.read_text(encoding="utf-8")
    assert not (store / "Archive/EmptyCapture/a.md").exists()
    assert "## Görsellerden okunan metin" in text and "Netryx Astra" in text and "@creator_name" not in text  # Rule 7
    assert C.fm_get(text, "capture_status") == "full" and C.fm_get(text, "media_status") == "read"
    for stale in ("enriched_version", "triage_action", "topic"):
        assert f"\n{stale}:" not in text.split("---")[1]  # the empty-post analysis is discarded
    assert C.BEGIN not in text  # so curate enriches it again from the real content
    assert (store / "Assets/a/slide1.jpg").is_file() and not list((store / "Assets/a").glob("*.mp3"))


def test_the_prompt_names_every_file_explicitly_never_a_folder_or_glob(tmp_path):
    store = vault(tmp_path, {"Archive/EmptyCapture/a.md": note("https://www.instagram.com/p/A/"), "Archive/EmptyCapture/b.md": note("https://www.instagram.com/p/B/")})
    ask = fake_ask(lambda f: "")
    M.recover(store, ask=ask, collector=fake_collector(("slide1.jpg", "audio.mp3")), run="r", per_call=2)
    (prompt,) = ask.seen  # two notes share one call
    assert "n0/slide1.jpg" in prompt and "n0/audio.mp3" in prompt and "n1/slide1.jpg" in prompt and "*" not in prompt
    assert "ORİJİNAL DİLİNDE" in prompt and "ASLA yazı uydurma" in prompt


def test_unreadable_media_is_marked_and_not_retried_and_a_dead_link_is_recorded(tmp_path):
    store = vault(tmp_path, {"Archive/EmptyCapture/a.md": note("https://www.instagram.com/p/A/"), "Archive/EmptyCapture/b.md": note("https://www.instagram.com/p/B/")})
    calls = {"n": 0}

    def collector(url, media_urls, folder):
        calls["n"] += 1
        return fake_collector(error="no_media_found")(url, media_urls, folder) if url.endswith("/B/") else fake_collector()(url, media_urls, folder)

    stats = M.recover(store, ask=fake_ask(lambda f: ""), collector=collector, run="r")  # slides with no text
    assert stats["unreadable"] == 1 and stats["no_media"] == 1 and stats["recovered"] == 0
    assert (store / "Archive/EmptyCapture/a.md").is_file()  # still archived: nothing was recovered
    assert C.fm_get((store / "Archive/EmptyCapture/a.md").read_text(encoding="utf-8"), "media_status") == "unreadable"
    assert C.fm_get((store / "Archive/EmptyCapture/b.md").read_text(encoding="utf-8"), "media_status") == "no_media"
    assert M.recover(store, ask=fake_ask(lambda f: ""), collector=collector, run="r2")["candidates"] == 0 and calls["n"] == 2  # each is tried once


def test_only_notes_that_can_gain_from_media_are_candidates(tmp_path):
    files = {"Inbox/full.md": note("https://x.com/i/status/1", body="Plenty of real text. " * 30),
             "Inbox/thin.md": note("https://www.instagram.com/reel/T/", extra='capture_status: "partial"\ncapture_reason: "caption_only"\n'),
             "Inbox/x.md": note("https://x.com/a/status/2", extra='capture_status: "partial"\ncapture_reason: "photos_only"\nmedia_urls: ["https://pbs.twimg.com/a.jpg"]\n'),
             "Inbox/failed.md": note("https://www.instagram.com/p/F/", extra="fetch_status: failed\n"),
             "Archive/EmptyCapture/e.md": note("https://www.instagram.com/p/E/")}
    store = vault(tmp_path, files)
    assert sorted(p.name for p in M.candidates(store)) == ["e.md", "thin.md", "x.md"]


def test_photo_urls_and_carousel_slides_are_collected(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "ytdlp_json", lambda url: [{"description": "cap", "thumbnails": [{"url": "u1", "width": 100, "height": 100}, {"url": "u2", "width": 900, "height": 900}]},
                                                       {"thumbnails": [{"url": "u3"}]}, {"thumbnail": "u4"}])
    fetched = []

    def fake_dl(url, dest):
        fetched.append(url)
        dest.write_bytes(b"\xff\xd8\xffx")
        return url != "u4"  # one dead image does not lose the rest

    monkeypatch.setattr(M, "download_image", fake_dl)
    got = M.collect("https://www.instagram.com/p/ABC/?img_index=2", ["p1"], tmp_path / "w")
    assert got.kind == "carousel" and got.caption == "cap" and fetched[0] == "u2"  # the largest thumbnail is used
    assert [f.name for f in got.files] == ["slide1.jpg", "slide2.jpg", "photo1.jpg"]
    assert M.collect("https://example.test/none", [], tmp_path / "w2").error == "no_media_found"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_a_real_video_becomes_audio_and_frames_and_the_video_is_dropped(tmp_path):
    import subprocess

    video = tmp_path / "v.mp4"
    subprocess.run([M.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=6:size=320x240:rate=10", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)], check=True)
    files = M.video_to_media(video, tmp_path)
    names = sorted(f.name for f in files)
    assert "audio.mp3" in names and len([n for n in names if n.startswith("frame")]) == M.MAX_FRAMES
    assert all(f.stat().st_size > 1000 for f in files)


def test_reel_download_lets_videos_with_unknown_duration_through(monkeypatch, tmp_path):
    """Regression: `duration<=900` skipped every Instagram reel ("does not pass filter") because no duration is known before download."""
    seen = []

    def fake_run(args, **kw):
        seen.append(args)
        if args[0] == M.YTDLP and "-o" in args:
            Path(args[args.index("-o") + 1].replace("%(ext)s", "mp4")).write_bytes(b"video")
        return type("P", (), {"stdout": "", "stderr": "", "returncode": 0})()

    monkeypatch.setattr(M.subprocess, "run", fake_run)
    monkeypatch.setattr(M, "ytdlp_json", lambda url: [{"description": "a reel", "thumbnails": []}])
    monkeypatch.setattr(M, "video_to_media", lambda video, out: [out / "audio.mp3", out / "frame1.jpg"])
    got = M.collect("https://www.instagram.com/reel/R/?stkn=x", [], tmp_path / "w")
    (dl,) = [a for a in seen if "--match-filter" in a]
    assert dl[dl.index("--match-filter") + 1] == "duration<=?900" and "stkn" not in dl[-1]
    assert got.kind == "reel" and [f.name for f in got.files] == ["audio.mp3", "frame1.jpg"]
    assert not list((tmp_path / "w").glob("video.*"))  # the video itself is dropped


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_webp_slides_are_converted_to_jpeg(monkeypatch, tmp_path):
    import subprocess

    webp = tmp_path / "s.webp"
    r = subprocess.run([M.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=200x200:duration=1", "-frames:v", "1", str(webp)], capture_output=True)
    if r.returncode or not webp.is_file():
        pytest.skip("ffmpeg has no webp encoder")

    class Resp:
        def read(self, n):
            return webp.read_bytes()

    monkeypatch.setattr(M.urllib.request, "urlopen", lambda req, timeout=30: Resp())
    dest = tmp_path / "slide1.jpg"
    assert M.download_image("https://cdn.example/x.webp", dest)
    assert dest.read_bytes()[:3] == b"\xff\xd8\xff" and not list(tmp_path.glob("*.webp.*"))


def test_x_notes_without_stored_photos_ask_fxtwitter_again(monkeypatch, tmp_path):
    from caroline.phone_links import Article

    monkeypatch.setattr(M, "fetch_twitter_thread", lambda url: Article(url, url, "t", "", "x", media=("https://pbs.twimg.com/a.jpg",)))
    monkeypatch.setattr(M, "download_image", lambda u, dest: (dest.write_bytes(b"\xff\xd8\xffx"), True)[1])
    got = M.collect("https://x.com/i/status/1234567890123456789?s=12", [], tmp_path / "w")
    assert [f.name for f in got.files] == ["photo1.jpg"] and got.kind == "photos"


def test_shared_screenshot_becomes_a_note_media_reads(tmp_path):
    from caroline import watcher

    src, store = tmp_path / "inbox", tmp_path / "vault"
    src.mkdir()
    (store / "Inbox").mkdir(parents=True)
    (src / "IMG 01.png").write_bytes(b"\x89PNG" + b"x" * 600)
    assert watcher.import_files(src, store)["imported"] == ["Inbox/screenshot-img-01.md"]
    assert watcher.import_files(src, store)["imported"] == []  # the Assets copy marks it done, even after the note moves
    note = store / "Inbox" / "screenshot-img-01.md"
    assert M.candidates(store) == [note]
    urls = json.loads(M.C.fm_get(note.read_text(), "media_urls"))
    got = M.collect(M.C.fm_get(note.read_text(), "source_url"), urls, tmp_path / "w")  # file:// goes through the normal download path
    assert [f.name for f in got.files] == ["photo1.jpg"] and not got.error
