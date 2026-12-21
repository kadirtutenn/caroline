import io
import re
import json
import urllib.request
from pathlib import Path

from caroline.phone_links import (
    Article,
    extract_readable_markdown,
    extract_urls,
    fetch_article,
    fetch_twitter_thread,
    fetch_youtube,
    import_links,
    is_twitter_url,
    is_youtube_url,
)


def test_extract_urls_deduplicates_files(tmp_path: Path) -> None:
    source = tmp_path / "inbox"
    source.mkdir()
    (source / "a.txt").write_text("https://example.test/a\nhttps://example.test/a\n", encoding="utf-8")
    (source / "b.md").write_text("see https://example.test/b.", encoding="utf-8")

    assert extract_urls(source) == ["https://example.test/a", "https://example.test/b"]


def test_import_links_writes_readable_note(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "links.txt"
    source.write_text("https://example.test/story\n", encoding="utf-8")
    store = tmp_path / "Brain"
    store.mkdir()

    def fake_fetch(url: str) -> Article:
        return Article(
            url=url,
            final_url=url,
            title="Useful Story",
            description="A compact description.",
            text=(
                "This article explains why shared links should become readable "
                "notes before review. The original source stays attached."
            ),
        )

    monkeypatch.setattr("caroline.phone_links.fetch_article", fake_fetch)
    import_links(source, store)

    notes = [p for p in (store / "Inbox").glob("*.md") if p.name != "shared-links.md"]
    assert len(notes) == 1
    content = notes[0].read_text(encoding="utf-8")
    assert "source_url: \"https://example.test/story\"" in content
    assert "## Quick summary" in content
    assert "## Readable text" in content


def test_extract_readable_markdown_cleans_noise() -> None:
    html = """
    <html>
      <head><title>Clean Post Title</title></head>
      <body>
        <nav>Home | About | Contact</nav>
        <div class="ad-banner">Annoying Ad Content</div>
        <div id="sidebar-promo">Subscribe to Newsletter!</div>
        <article>
          <h1>Main Article Headline</h1>
          <p>This is the first real paragraph of the story.</p>
          <div class="social-share">Share on Facebook</div>
          <h2>Key Takeaways</h2>
          <ul>
            <li>Takeaway item one</li>
            <li>Takeaway item two</li>
          </ul>
        </article>
        <footer>Copyright 2026. All rights reserved.</footer>
      </body>
    </html>
    """
    title, desc, md = extract_readable_markdown(html, "https://example.test/post")
    assert title == "Clean Post Title"
    assert "Annoying Ad Content" not in md
    assert "Subscribe to Newsletter" not in md
    assert "Home | About" not in md
    assert "Copyright 2026" not in md
    assert "# Main Article Headline" in md
    assert "This is the first real paragraph" in md
    assert "## Key Takeaways" in md
    assert "- Takeaway item one" in md


def test_youtube_detection_and_transcript(monkeypatch) -> None:
    yt_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert is_youtube_url(yt_url) is True
    assert is_youtube_url("https://youtu.be/dQw4w9WgXcQ") is True
    assert is_youtube_url("https://example.com") is False

    # Mock oEmbed response
    def fake_urlopen(req, timeout=20):
        url_str = req.full_url if hasattr(req, "full_url") else str(req)
        if "oembed" in url_str:
            data = json.dumps({"title": "Never Gonna Give You Up", "author_name": "Rick Astley"}).encode("utf-8")
            return io.BytesIO(data)
        raise ValueError(f"Unexpected url: {url_str}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    # Mock YouTubeTranscriptApi
    from types import SimpleNamespace

    class FakeTranscriptApi:  # youtube-transcript-api >= 1.0 instance API
        def fetch(self, video_id, languages=None):
            return [
                SimpleNamespace(text="We're no strangers to love", start=0.0, duration=3.0),
                SimpleNamespace(text="You know the rules and so do I", start=3.5, duration=3.0),
            ]

    import sys
    fake_module = type(sys)("youtube_transcript_api")
    fake_module.YouTubeTranscriptApi = FakeTranscriptApi
    monkeypatch.setitem(sys.modules, "youtube_transcript_api", fake_module)

    article = fetch_youtube(yt_url)
    assert article.title == "Never Gonna Give You Up"
    assert "Rick Astley" not in article.description + article.text  # Rule 7
    assert "We're no strangers to love You know the rules and so do I" in article.text


def test_twitter_thread_capture(monkeypatch) -> None:
    tweet_url = "https://x.com/techwriter/status/123456789"
    assert is_twitter_url(tweet_url) is True
    assert is_twitter_url("https://twitter.com/foo/status/98765") is True

    # Mock FxTwitter responses
    def fake_urlopen(req, timeout=20):
        url_str = req.full_url if hasattr(req, "full_url") else str(req)
        if "status/123456789" in url_str:
            data = {
                "code": 200,
                "tweet": {
                    "id": "123456789",
                    "text": "1/2 This is the start of an important thread on local PKM systems.",
                    "url": tweet_url,
                    "author": {"name": "Tech Writer", "screen_name": "techwriter"},
                    "replying_to_status": None,
                },
            }
            return io.BytesIO(json.dumps(data).encode("utf-8"))
        raise ValueError(f"Unexpected url: {url_str}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    article = fetch_twitter_thread(tweet_url)
    assert "techwriter" not in article.title and "Tech Writer" not in article.text  # Rule 7
    assert article.title.startswith("1/2 This is the start")
    assert "1/2 This is the start" in article.text
    assert "### Tweet 1/1\n" in article.text




def test_browser_reviewed_link_is_not_refetched(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "links.txt"
    source.write_text("https://x.com/person/status/123?s=12\n")
    store = tmp_path / "Brain"
    folder = store / "Inbox/Links"
    folder.mkdir(parents=True)
    note = folder / "reviewed.md"
    original = '---\nsource_url: "https://x.com/person/status/123"\n---\n# Reviewed\n'
    note.write_text(original)

    def fail_fetch(url):
        raise AssertionError("Reviewed content must not be fetched again")

    monkeypatch.setattr("caroline.phone_links.fetch_article", fail_fetch)
    result = import_links(source, store)
    assert result["ok"] and result["skipped_existing"] == 1
    assert note.read_text() == original




def test_pipeline_reports_import_failure(tmp_path: Path, monkeypatch) -> None:
    from caroline.watcher import run_once

    source = tmp_path / "incoming"
    source.mkdir()
    monkeypatch.setattr("caroline.watcher.import_links", lambda *args: {"ok": False, "failed": ["unreadable"]})
    assert run_once(tmp_path / "store", source, None)["ok"] is False


def backdate_pending(store: Path, hours: int = 2) -> None:
    import datetime as dt

    for note in (store / "Inbox").glob("shared-link-*.md"):
        text = note.read_text(encoding="utf-8")
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).replace(microsecond=0).isoformat()
        note.write_text(re.sub(r'fetch_last_attempt: "[^"]+"', f'fetch_last_attempt: "{old}"', text), encoding="utf-8")


def test_import_links_preserves_url_when_fetch_fails(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "links.txt"
    source.write_text("https://example.test/unavailable\n", encoding="utf-8")
    store = tmp_path / "Brain"
    store.mkdir()

    def fail_fetch(url: str) -> Article:
        raise OSError("network unavailable")

    monkeypatch.setattr("caroline.phone_links.fetch_article", fail_fetch)
    result = import_links(source, store)

    assert result["ok"] is False
    assert result["imported"]
    note = next((store / "Inbox").glob("shared-link-*.md"))
    content = note.read_text(encoding="utf-8")
    assert 'source_url: "https://example.test/unavailable"' in content
    assert "fetch_status: pending" in content


def test_pending_capture_can_be_retried(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "links.txt"
    source.write_text("https://example.test/retry\n", encoding="utf-8")
    store = tmp_path / "Brain"
    store.mkdir()
    monkeypatch.setattr(
        "caroline.phone_links.fetch_article",
        lambda url: (_ for _ in ()).throw(OSError("offline")),
    )
    import_links(source, store)
    backdate_pending(store)  # a retry is only made an hour after the last attempt

    monkeypatch.setattr(
        "caroline.phone_links.fetch_article",
        lambda url: Article(url, url, "Retry succeeded", "", "A readable article body."),
    )
    result = import_links(source, store)
    assert result["imported"]
    assert result["skipped_existing"] == 0
    # The pending placeholder is replaced in place: one note, real content, no duplicate.
    notes = [p for p in (store / "Inbox").glob("*.md") if p.name != "shared-links.md"]
    assert len(notes) == 1
    text = notes[0].read_text(encoding="utf-8")
    assert "Retry succeeded" in text and "fetch_status: pending" not in text
    # regression: the note used to keep the placeholder name "shared-link-<hash>.md" forever
    assert notes[0].name.startswith("retry-succeeded-") and len(list((store / "_to_delete/Inbox").glob("shared-link-*.md"))) == 1
    assert notes[0].name in (store / "Inbox/shared-links.md").read_text(encoding="utf-8")


def test_instagram_caption_via_ytdlp(monkeypatch) -> None:
    import json as _json
    import subprocess as _sp

    payload = {"description": "Breedr hayvancılık platformu 3 milyon dolar yatırım aldı.\nDetaylar...", "uploader": "someone"}

    def fake_run(cmd, **kwargs):
        assert "--ignore-no-formats-error" in cmd and cmd[-1] == "https://www.instagram.com/p/AbC-12"
        return _sp.CompletedProcess(cmd, 0, stdout=_json.dumps(payload) + "\n", stderr="")

    monkeypatch.setattr("caroline.phone_links.subprocess.run", fake_run)
    article = fetch_article("https://www.instagram.com/p/AbC-12/?img_index=1&stkn=x")
    assert article.title.startswith("Breedr hayvancılık")
    assert "someone" not in article.title
    assert "Detaylar" in article.text


def test_instagram_without_caption_stays_pending(monkeypatch) -> None:
    import subprocess as _sp

    import pytest

    from caroline.phone_links import fetch_instagram

    monkeypatch.setattr(
        "caroline.phone_links.subprocess.run",
        lambda cmd, **kw: _sp.CompletedProcess(cmd, 1, stdout="", stderr="ERROR: login required"),
    )
    with pytest.raises(RuntimeError, match="login required"):
        fetch_instagram("https://www.instagram.com/reel/XyZ/")




def test_nested_noise_containers_do_not_crash() -> None:
    from caroline.phone_links import extract_readable_markdown

    html_doc = (
        "<html><body><div class='sidebar'><div class='promo'><span id='ads-1'>x</span></div></div>"
        "<article><h1>Başlık</h1><p>Gerçek içerik burada ve yeterince uzun bir paragraf.</p></article></body></html>"
    )
    title, _, text = extract_readable_markdown(html_doc, "https://example.org/a")
    assert "Gerçek içerik" in text and "promo" not in text


def test_import_skips_links_already_captured_anywhere_in_vault(tmp_path: Path, monkeypatch) -> None:
    """Regression: a promoted note left Inbox, so the next import recreated it (211 duplicates)."""
    store = tmp_path / "Brain"
    homes = {"Knowledge/Technical": "https://x.com/i/status/1", "Archive/EmptyCapture": "https://x.com/i/status/2", "_to_delete": "https://x.com/i/status/3"}
    for folder, url in homes.items():
        (store / folder).mkdir(parents=True)
        # legacy capture: trailing backtick and a share token in source_url
        (store / folder / "old.md").write_text(f'---\nsource_url: "{url}?s=20`"\n---\n# old\n', encoding="utf-8")
    source = tmp_path / "links.txt"
    source.write_text("\n".join(homes.values()) + "\nhttps://x.com/i/status/4\n", encoding="utf-8")
    fetched: list[str] = []

    def fake_fetch(url: str) -> Article:
        fetched.append(url)
        return Article(url=url, final_url=url, title="New", description="d", text="A new story worth keeping in the vault.")

    monkeypatch.setattr("caroline.phone_links.fetch_article", fake_fetch)
    result = import_links(source, store)

    assert fetched == ["https://x.com/i/status/4"]  # the three known links were never fetched again
    assert result["skipped_existing"] == 3
    assert len([p for p in (store / "Inbox").glob("*.md") if p.name != "shared-links.md"]) == 1


def test_import_recognises_links_shared_in_a_form_the_note_no_longer_stores(tmp_path: Path, monkeypatch) -> None:
    """Regression: a note keeps the URL after redirects, the inbox keeps the shared one, so short links
    and share-parameter variants were fetched and re-imported on every watcher run."""
    store = tmp_path / "Brain"
    (store / "Archive" / "EmptyCapture").mkdir(parents=True)
    (store / "Archive/EmptyCapture/reddit.md").write_text(
        '---\nsource_url: "https://www.reddit.com/r/codex/comments/abc1/comment/def2/?context=3"\ncaptured_at: "t"\n---\n# r\n', encoding="utf-8")
    shared = ["https://www.reddit.com/r/codex/s/AbCdEfGhIj", "https://youtube.com/watch?v=abc&si=TRACK"]
    (store / "Inbox").mkdir()
    (store / "Inbox" / "shared-links.md").write_text(
        f"| ✅ PROCESSED | t | t | `{shared[0]}` | `Archive/EmptyCapture/reddit.md` |\n| ✅ PROCESSED | t | t | `{shared[1]}` | `Gone/never-existed.md` |\n", encoding="utf-8")
    source = tmp_path / "links.txt"
    source.write_text("\n".join(shared) + "\nhttps://example.test/new\n", encoding="utf-8")
    fetched: list[str] = []

    def fake_fetch(url: str) -> Article:
        fetched.append(url)
        return Article(url=url, final_url=url, title="T", description="d", text="A new story that is long enough to keep.")

    monkeypatch.setattr("caroline.phone_links.fetch_article", fake_fetch)
    result = import_links(source, store)
    assert "https://www.reddit.com/r/codex/s/AbCdEfGhIj" not in fetched  # known through the ledger
    assert "https://youtube.com/watch?v=abc&si=TRACK" in fetched  # its note is gone, so it is fetched again
    assert result["skipped_existing"] == 1


def test_a_missing_transcript_is_a_partial_capture_not_error_text_in_the_note(monkeypatch) -> None:
    def fake_urlopen(req, timeout=20):
        return io.BytesIO(json.dumps({"title": "A Talk"}).encode("utf-8"))

    class NoTranscript:
        def fetch(self, video_id, languages=None):
            raise RuntimeError("Subtitles are disabled for this video")

        def list(self, video_id):
            raise RuntimeError("Subtitles are disabled for this video")

    import sys
    fake_module = type(sys)("youtube_transcript_api")
    fake_module.YouTubeTranscriptApi = NoTranscript
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setitem(sys.modules, "youtube_transcript_api", fake_module)
    article = fetch_youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert article.status == "partial" and article.reason == "transcript_unavailable"
    assert "Subtitles" not in article.text and "alinamadi" not in article.text
    from caroline.phone_links import markdown_note
    note = markdown_note(article, "t")
    assert 'capture_status: "partial"' in note and 'capture_reason: "transcript_unavailable"' in note


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, mime: str):
        super().__init__(body)
        import email.message

        self.headers = email.message.Message()
        self.headers["Content-Type"] = mime

    def geturl(self):
        return "https://example.test/file"


def test_walls_pdfs_and_images_are_never_stored_as_page_content(monkeypatch) -> None:
    from caroline.phone_links import CaptureError, is_wall

    assert is_wall("Just a moment...", "") and is_wall("", "Never miss a post from someone. Sign up for Instagram") and not is_wall("A guide", "Real text about things.")
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=20: FakeResponse(b"<html><head><title>Just a moment...</title></head><body><p>Checking your browser</p></body></html>", "text/html; charset=utf-8"))
    try:
        fetch_article("https://example.test/wall")
        raise AssertionError("a wall must raise")
    except CaptureError as exc:
        assert "wall" in str(exc)
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=20: FakeResponse(b"%PDF-1.7 \x00\x01 binary", "application/pdf"))
    pdf = fetch_article("https://example.test/file.pdf")
    assert pdf.status == "partial" and pdf.reason == "pdf_asset" and pdf.text == ""
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=20: FakeResponse(b"\x89PNG binary", "image/png"))
    assert fetch_article("https://example.test/a.png").reason == "image_asset"


def test_a_failing_link_is_retried_at_most_max_attempts_times_and_then_left_alone(tmp_path: Path, monkeypatch) -> None:
    from caroline.phone_links import MAX_ATTEMPTS

    source = tmp_path / "links.txt"
    source.write_text("https://example.test/never\n", encoding="utf-8")
    store = tmp_path / "Brain"
    store.mkdir()
    calls = []

    def fail(url):
        calls.append(url)
        raise OSError("still offline")

    monkeypatch.setattr("caroline.phone_links.fetch_article", fail)
    import_links(source, store)
    import_links(source, store)  # within the hour: not retried
    assert len(calls) == 1
    for _ in range(MAX_ATTEMPTS + 2):
        backdate_pending(store)
        import_links(source, store)
    note = next((store / "Inbox").glob("shared-link-*.md")).read_text(encoding="utf-8")
    assert "fetch_status: failed" in note and f"fetch_attempts: {MAX_ATTEMPTS}" in note
    assert len(calls) == MAX_ATTEMPTS  # after that the link is never fetched again


def test_x_article_quote_and_photos_are_captured(monkeypatch) -> None:
    def fake_urlopen(req, timeout=20):
        data = {"code": 200, "tweet": {
            "id": "1", "text": "this is an incredible app...", "url": "https://x.com/a/status/1", "author": {"name": "Somebody", "screen_name": "somebody"},
            "quote": {"text": "I built whattheport to see which local servers are running and kill them.", "author": {"name": "Other"},
                      "media": {"photos": [{"url": "https://pbs.twimg.com/q1.jpg"}]}},
            "article": {"title": "Building a Harness", "preview_text": "Agents run in a loop.",
                        "content": {"blocks": [{"type": "header-two", "text": "Why loops"}, {"type": "unstyled", "text": "An LLM decides, a tool runs."}, {"type": "atomic", "text": ""}]}},
            "media": {"photos": [{"url": "https://pbs.twimg.com/p1.jpg"}]},
        }}
        return io.BytesIO(json.dumps(data).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    a = fetch_twitter_thread("https://x.com/a/status/1")
    assert "I built whattheport" in a.text and "## Why loops" in a.text and "An LLM decides, a tool runs." in a.text
    assert a.title == "Building a Harness" and a.description == "Agents run in a loop."
    assert a.media == ("https://pbs.twimg.com/p1.jpg", "https://pbs.twimg.com/q1.jpg")
    assert "Somebody" not in a.text and "Other" not in a.text and a.status == "full"  # Rule 7


def test_an_image_only_tweet_is_partial_and_keeps_its_photo_urls(monkeypatch) -> None:
    def fake_urlopen(req, timeout=20):
        return io.BytesIO(json.dumps({"code": 200, "tweet": {"id": "2", "text": "look", "url": "https://x.com/a/status/2", "media": {"photos": [{"url": "https://pbs.twimg.com/x.jpg"}]}}}).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    a = fetch_twitter_thread("https://x.com/a/status/2")
    assert a.status == "partial" and a.reason == "photos_only" and a.media == ("https://pbs.twimg.com/x.jpg",)


REDDIT_POST = b"""<html><head><title>codex: some post - reddit</title></head><body>
<a class="title" href="/x">Anthropic hackathon winner open-sourced his agent harness</a>
<div class="expando"><div class="usertext-body"><div class="md"><p>Here is the repo and how it works: it loops, calls tools, and keeps a plan file.</p></div></div></div>
<div class="commentarea"><div class="comment"><div class="usertext-body"><div class="md"><p>Tried it, the plan file idea is great.</p></div></div></div></div>
</body></html>"""


def test_reddit_is_read_from_old_reddit_without_tracking_params(monkeypatch) -> None:
    from caroline.phone_links import is_reddit_url

    seen = []

    def fake(req, timeout=20):
        seen.append(req.full_url)
        return FakeResponse(REDDIT_POST, "text/html; charset=utf-8")

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert is_reddit_url("https://www.reddit.com/r/codex/comments/abc1/title/?share_id=abc&utm_source=share")
    a = fetch_article("https://www.reddit.com/r/codex/comments/abc1/title/?share_id=abc&utm_source=share")
    assert seen == ["https://old.reddit.com/r/codex/comments/abc1/title/"]  # tracking parameters dropped, old.reddit used
    assert a.title.startswith("Anthropic hackathon") and "keeps a plan file" in a.text and "plan file idea is great" in a.text
    assert a.status == "full"


def test_reddit_block_pages_are_not_stored(monkeypatch) -> None:
    from caroline.phone_links import CaptureError, fetch_reddit

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=20: FakeResponse(b"<html><head><title>whoa there, pardner!</title></head><body>Whoa there! You've been blocked by network security.</body></html>", "text/html"))
    try:
        fetch_reddit("https://www.reddit.com/r/codex/comments/1/x/")
        raise AssertionError("must raise")
    except CaptureError as exc:
        assert "reddit_block" in str(exc)


def test_reddit_login_interstitial_is_a_block_not_a_thin_post(monkeypatch) -> None:
    """Regression: a "Welcome to Reddit" page (no post on it) was stored as a partial post with 0 characters."""
    from caroline.phone_links import CaptureError, fetch_reddit

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=20: FakeResponse(b"<html><head><title>Welcome to Reddit</title></head><body>Log in</body></html>", "text/html"))
    try:
        fetch_reddit("https://www.reddit.com/r/codex/comments/1/x/")
        raise AssertionError("must raise")
    except CaptureError as exc:
        assert "reddit_block" in str(exc)


def test_carousel_slides_share_one_capture_key():
    from caroline.phone_links import capture_key
    # One post = one note: any slide link (img_index) or trailing slash maps to the same key.
    keys = {capture_key(u) for u in ("https://www.instagram.com/p/AbCdEfGhIjK",
                                     "https://www.instagram.com/p/AbCdEfGhIjK/?img_index=5&stkn=x",
                                     "https://www.instagram.com/p/AbCdEfGhIjK/?img_index=6&stkn=y")}
    assert keys == {"https://www.instagram.com/p/AbCdEfGhIjK"}


def test_nudge_icloud_downloads_each_inbox_and_survives_missing_brctl(monkeypatch, tmp_path):
    from caroline import watcher
    calls = []
    monkeypatch.setattr(watcher.subprocess, "run", lambda cmd, **k: calls.append(cmd))
    watcher.nudge_icloud([tmp_path / "a", tmp_path / "b"])
    assert calls == [["brctl", "download", str(tmp_path / "a")], ["brctl", "download", str(tmp_path / "b")]]

    def boom(*a, **k):
        raise FileNotFoundError("brctl")
    monkeypatch.setattr(watcher.subprocess, "run", boom)
    watcher.nudge_icloud([tmp_path / "a"])  # must not raise
