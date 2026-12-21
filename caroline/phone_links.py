"""Import shared phone links into readable Brain notes."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from caroline.words import t as word, turkish


URL_RE = re.compile(r"https?://[^\s<>\])\"'`]+")
YOUTUBE_RE = re.compile(
    r"(?:https?://)?(?:www\.|m\.)?(?:youtube\.com/(?:watch\?.*?v=|shorts/|embed/)|youtu\.be/)([a-zA-Z0-9_-]{11})"
)
TWITTER_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:twitter\.com|x\.com)/([a-zA-Z0-9_]+)/status/(\d+)")
SCRIPTLIKE = {"script", "style", "noscript", "svg", "canvas", "template", "form", "dialog", "iframe"}
NOISE_CLASSES_IDS = re.compile(
    r"(ad[s\-_]|banner|cookie|social-share|newsletter|sidebar|promo|tracking|popup|modal|header-nav|footer-nav)",
    re.IGNORECASE,
)


# installed next to our own Python (pipx does not put it on PATH), else whatever the system has
_BUNDLED_YTDLP = Path(sys.executable).with_name("yt-dlp")
YTDLP = str(_BUNDLED_YTDLP) if _BUNDLED_YTDLP.is_file() else shutil.which("yt-dlp") or "yt-dlp"
MAX_ATTEMPTS = 3
RETRY_AFTER = _dt.timedelta(hours=1)
WALL_TITLE_RE = re.compile(
    r"^\s*(instagram\b|log in|login|sign in|sign up|just a moment|attention required|access denied|verify you are|please wait|"
    r"robot check|are you a human|checking your browser|reddit\s*[-–]\s*(please|verification))", re.I)
WALL_TEXT_RE = re.compile(
    r"Sign up for Instagram|Never miss a post from|Verify you are human|Checking your browser|Enable JavaScript and cookies|"
    r"Please enable JS|Log in to (?:see|continue)|blocked by network security|You've been blocked", re.I)


class CaptureError(RuntimeError):
    """The page could not be captured (login or bot wall, nothing to read). The note stays pending and is retried later."""


def is_wall(title: str, text: str) -> bool:
    """A login wall or bot challenge, judged from the page title and the start of the text (never stored as content)."""
    return bool(WALL_TITLE_RE.search(title or "")) or bool(WALL_TEXT_RE.search((text or "")[:4000]))


@dataclass(frozen=True)
class Article:
    url: str
    final_url: str
    title: str
    description: str
    text: str
    status: str = "full"  # full | partial (something was captured but the substance may be missing)
    reason: str = ""
    media: tuple[str, ...] = ()  # image URLs whose text is read later by media.py


def safe_read_text(path: Path, max_retries: int = 3, retry_delay: float = 0.2) -> str:
    """Safely read text from file with retries and cat fallback to avoid APFS/iCloud deadlock errors."""
    for attempt in range(max_retries):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except OSError:
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                continue
            try:
                res = subprocess.run(["cat", str(path)], capture_output=True, text=True, check=False)
                if res.returncode == 0:
                    return res.stdout
            except Exception:
                pass
            return ""
    return ""


def clean_text(value: str) -> str:
    value = re.sub(r"[ \t\r\f\v]+", " ", value)
    value = re.sub(r"\n\s+", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def extract_urls(source: Path) -> list[str]:
    paths = [source] if source.is_file() else sorted(p for p in source.rglob("*") if p.is_file())
    urls: list[str] = []
    seen: set[str] = set()
    for path in paths:
        if path.name.startswith("."):
            continue
        text = safe_read_text(path)
        for match in URL_RE.findall(text):
            url = match.rstrip(".,;:!?)`'\"")
            if url not in seen:
                seen.add(url)
                urls.append(url)
    return urls


def is_youtube_url(url: str) -> bool:
    return bool(YOUTUBE_RE.search(url))


def extract_youtube_id(url: str) -> str | None:
    match = YOUTUBE_RE.search(url)
    return match.group(1) if match else None


def fetch_youtube(url: str, timeout: int = 20) -> Article:
    video_id = extract_youtube_id(url)
    if not video_id:
        raise ValueError(f"Invalid YouTube URL: {url}")

    # 1. Fetch title via official oEmbed API (channel name is not stored: Rule 7)
    oembed_url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
    req = urllib.request.Request(oembed_url, headers={"User-Agent": "CarolineLinkImporter/1.0"})
    title = f"YouTube Video ({video_id})"
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            title = data.get("title", title)
    except Exception:
        pass

    # 2. Fetch transcript via youtube_transcript_api
    transcript_text = ""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        # youtube-transcript-api >= 1.0: instance API. Turkish/English first, else any language.
        api = YouTubeTranscriptApi()
        try:
            entries = api.fetch(video_id, languages=["tr", "en"])
        except Exception:
            entries = next(iter(api.list(video_id))).fetch()

        raw_lines = [entry.text.strip() for entry in entries if entry.text]
        # Group transcript into readable paragraphs
        paragraphs: list[str] = []
        current_chunk: list[str] = []
        for line in raw_lines:
            current_chunk.append(line)
            if len(" ".join(current_chunk)) > 400:
                paragraphs.append(" ".join(current_chunk))
                current_chunk = []
        if current_chunk:
            paragraphs.append(" ".join(current_chunk))
        transcript_text = "\n\n".join(paragraphs)
    except Exception:
        transcript_text = ""  # the error is never written into the note as if it were content

    description = f"YouTube video. Video ID: {video_id}."  # Rule 7: no channel/creator
    full_text = f"## Video Info\n- URL: {url}\n" + (f"\n## Transcript\n\n{transcript_text}" if transcript_text else "")
    return Article(
        url=url,
        final_url=f"https://www.youtube.com/watch?v={video_id}",
        title=title,
        description=description,
        text=full_text,
        status="full" if transcript_text else "partial",
        reason="" if transcript_text else "transcript_unavailable",
    )


def is_twitter_url(url: str) -> bool:
    return bool(TWITTER_RE.search(url))


def extract_twitter_info(url: str) -> tuple[str, str] | None:
    match = TWITTER_RE.search(url)
    if match:
        return match.group(1), match.group(2)
    return None


def article_markdown(article: dict) -> str:
    """FxTwitter returns a long-form X article as typed blocks; turn them into Markdown."""
    heads = {"header-one": "#", "header-two": "##", "header-three": "###"}
    out: list[str] = []
    for block in (article.get("content") or {}).get("blocks", []):
        text, kind = (block.get("text") or "").strip(), block.get("type", "")
        if not text:
            continue
        if kind in heads:
            out.append(f"{heads[kind]} {text}")
        elif kind == "unordered-list-item":
            out.append(f"- {text}")
        elif kind == "ordered-list-item":
            out.append(f"1. {text}")
        elif kind == "blockquote":
            out.append(f"> {text}")
        elif kind == "code-block":
            out.append(f"```\n{text}\n```")
        else:
            out.append(text)
    return "\n\n".join(out)


def tweet_photos(tweet: dict) -> list[str]:
    media = tweet.get("media") or {}
    return [m["url"] for m in (media.get("photos") or []) if m.get("url")]


def fetch_twitter_thread(url: str, timeout: int = 20) -> Article:
    info = extract_twitter_info(url)
    if not info:
        raise ValueError(f"Invalid Twitter/X URL: {url}")
    username, tweet_id = info

    # Query FxTwitter open API for tweet and thread data
    api_url = f"https://api.fxtwitter.com/{username}/status/{tweet_id}"
    req = urllib.request.Request(
        api_url,
        headers={"User-Agent": "CarolineLinkImporter/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if data.get("code") != 200 or "tweet" not in data:
        err = data.get("message", "Unknown error")
        raise ValueError(f"Failed to fetch tweet from FxTwitter: {err}")

    main_tweet = data["tweet"]

    # Collect thread tweets
    tweets_in_thread: list[dict[str, Any]] = [main_tweet]

    # If tweet is a reply or part of a thread, attempt to fetch parent tweets if any
    current_parent_id = main_tweet.get("replying_to_status")
    parent_limit = 10
    while current_parent_id and parent_limit > 0:
        parent_limit -= 1
        try:
            parent_url = f"https://api.fxtwitter.com/status/{current_parent_id}"
            parent_req = urllib.request.Request(
                parent_url,
                headers={"User-Agent": "CarolineLinkImporter/1.0", "Accept": "application/json"},
            )
            with urllib.request.urlopen(parent_req, timeout=timeout) as p_resp:
                p_data = json.loads(p_resp.read().decode("utf-8"))
                if p_data.get("code") == 200 and "tweet" in p_data:
                    p_tweet = p_data["tweet"]
                    # Insert parent at the beginning
                    tweets_in_thread.insert(0, p_tweet)
                    current_parent_id = p_tweet.get("replying_to_status")
                else:
                    break
        except Exception:
            break

    # Build readable Markdown thread representation
    thread_lines: list[str] = ["## Tweet Thread\n"]  # Rule 7: no creator identity
    total = len(tweets_in_thread)
    for idx, t in enumerate(tweets_in_thread, 1):
        t_text = t.get("text", "").strip()
        thread_lines.append(f"### Tweet {idx}/{total}")
        thread_lines.append(t_text)
        # Media descriptions if any
        media_list = t.get("media", {}).get("all", []) or t.get("media", {}).get("photos", [])
        if media_list:
            for m in media_list:
                m_url = m.get("url")
                if m_url:
                    thread_lines.append(f"![Media]({m_url})")
        thread_lines.append("")

    quote = main_tweet.get("quote") or {}
    if quote.get("text"):  # the substance of a quote tweet lives in the quoted tweet (author stays out: Rule 7)
        thread_lines += [word("### Alıntılanan tweet"), quote["text"].strip(), ""]
    article = main_tweet.get("article") or {}
    body = article_markdown(article)
    if body:
        thread_lines += ["## Makale", "", body, ""]
    photos = tweet_photos(main_tweet) + tweet_photos(quote)

    full_text = "\n\n".join(thread_lines)
    snippet = main_tweet.get("text", "").replace("\n", " ")[:60]
    title = (article.get("title") or "").strip() or (f"{snippet}..." if snippet else word("X gönderisi"))
    description = (article.get("preview_text") or "").strip() or f"Thread of {total} tweet(s)."
    final_url = canonical_x_url(main_tweet.get("url", url))
    substance = len(re.sub(r"!\[[^\]]*\]\([^)]*\)|https?://\S+|#\w+|^#{1,6} .*$", " ", full_text, flags=re.M).strip())
    thin = substance < 80 and not body

    return Article(
        url=url,
        final_url=final_url,
        title=title,
        description=description,
        text=full_text,
        status="partial" if thin else "full",
        reason=("photos_only" if photos else "very_short") if thin else "",
        media=tuple(photos),
    )


def extract_readable_markdown(html_content: str, final_url: str) -> tuple[str, str, str]:
    """Extract clean readable text and metadata, stripping ads, nav, and boilerplate."""
    soup = BeautifulSoup(html_content, "html.parser")

    # Title extraction
    title = ""
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = clean_text(str(og_title["content"]))
    elif soup.title and soup.title.string:
        title = clean_text(soup.title.string)
    if not title:
        title = urllib.parse.urlparse(final_url).netloc

    # Description extraction
    description = ""
    for meta_name in ("description", "og:description", "twitter:description"):
        meta_tag = soup.find("meta", attrs={"name": meta_name}) or soup.find("meta", attrs={"property": meta_name})
        if meta_tag and meta_tag.get("content"):
            description = clean_text(str(meta_tag["content"]))
            break

    # Decompose scripts, styles, forms, navigation, footer, and obvious ad containers
    for tag in soup(list(SCRIPTLIKE)):
        tag.decompose()

    for element in soup.find_all(True):
        if element.attrs is None:  # already removed together with a noisy parent
            continue
        classes = " ".join(element.get("class", []))
        element_id = element.get("id", "")
        identifier = f"{classes} {element_id}"
        if NOISE_CLASSES_IDS.search(identifier):
            element.decompose()

    # Find primary content container
    content_root = soup.find("article") or soup.find("main") or soup.find(attrs={"role": "main"})
    if not content_root:
        # Fallback to body or root
        content_root = soup.body or soup

    # Convert elements to clean Markdown
    markdown_lines: list[str] = []
    for elem in content_root.find_all(["h1", "h2", "h3", "h4", "p", "li", "blockquote", "pre"]):
        text = clean_text(elem.get_text())
        if not text:
            continue
        tag_name = elem.name
        if tag_name == "h1":
            markdown_lines.append(f"# {text}")
        elif tag_name == "h2":
            markdown_lines.append(f"## {text}")
        elif tag_name in {"h3", "h4"}:
            markdown_lines.append(f"### {text}")
        elif tag_name == "li":
            markdown_lines.append(f"- {text}")
        elif tag_name == "blockquote":
            markdown_lines.append(f"> {text}")
        elif tag_name == "pre":
            markdown_lines.append(f"```\n{text}\n```")
        else:
            markdown_lines.append(text)

    clean_md = "\n\n".join(markdown_lines)
    if not clean_md:
        clean_md = clean_text(content_root.get_text())

    return title, description, clean_md


INSTAGRAM_RE = re.compile(r"(?:https?://)?(?:www\.)?instagram\.com/(?:p|reel|reels|tv)/[\w-]+")


def is_instagram_url(url: str) -> bool:
    return bool(INSTAGRAM_RE.search(url))


def fetch_instagram(url: str, timeout: int = 90) -> Article:
    """Instagram HTML needs a login; yt-dlp reads the public caption without one.

    The title comes from the caption, never from the account name (Rule 7).
    """
    clean = INSTAGRAM_RE.search(url).group(0)
    clean = clean if clean.startswith("http") else "https://" + clean
    proc = subprocess.run(
        [YTDLP, "--skip-download", "--ignore-no-formats-error", "--no-warnings", "--dump-json", clean],
        capture_output=True, text=True, timeout=timeout,
    )
    items = [json.loads(line) for line in proc.stdout.splitlines() if line.lstrip().startswith("{")]
    caption = next((i.get("description") for i in items if i.get("description")), "").strip()
    if not caption:
        raise CaptureError(f"no_caption: {proc.stderr.strip()[-160:] or 'empty output'}")
    first_line = next((line.strip() for line in caption.splitlines() if line.strip()), caption)
    title = first_line if len(first_line) <= 90 else first_line[:87].rstrip() + "..."
    thin = len(caption) < 200
    return Article(url=url, final_url=clean, title=title, description=first_line, text=caption,
                   status="partial" if thin else "full", reason="caption_only" if thin else "")


REDDIT_RE = re.compile(r"https?://(?:www\.|old\.|np\.|new\.)?reddit\.com(/r/[\w-]+(?:/(?:comments|s)/[^?#\s]*)?/?)")


def is_reddit_url(url: str) -> bool:
    return bool(REDDIT_RE.match(url))


def fetch_reddit(url: str, timeout: int = 20) -> Article:
    """www.reddit.com and its .json endpoints answer 403; old.reddit.com serves the page as plain HTML."""
    path = REDDIT_RE.match(url).group(1)  # tracking parameters (share_id, utm_*) are dropped here
    request = urllib.request.Request("https://old.reddit.com" + path, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15", "Accept": "text/html"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(2_000_000)
        final_url = response.geturl() if hasattr(response, "geturl") else url
    soup = BeautifulSoup(raw.decode("utf-8", errors="replace"), "html.parser")
    heading = soup.title.string.strip() if soup.title and soup.title.string else ""
    if is_wall(heading, soup.get_text(" ")[:600]) or "whoa there" in soup.get_text(" ")[:800].lower():
        raise CaptureError("reddit_block")
    if "/comments/" in final_url or "/comments/" in path:
        title_el = soup.select_one("a.title")
        if title_el is None:  # a login or "Blocked" interstitial has no post: never store it as a thin post
            raise CaptureError("reddit_block")
        title = clean_text(title_el.get_text()) if title_el else heading
        body = soup.select_one(".expando .usertext-body .md") or soup.select_one("div.entry .usertext-body .md")
        comments = [clean_text(c.get_text()) for c in soup.select(".commentarea .comment .usertext-body .md")[:8]]  # authors stay out: Rule 7
        parts = [f"{word('## Gönderi')}\n\n{clean_text(body.get_text())}" if body and body.get_text().strip() else "", *([word("## Yorumlar") + "\n\n" + "\n\n".join(f"- {c}" for c in comments if c)] if comments else [])]
        text = "\n\n".join(x for x in parts if x)
        thin = len(text) < 80
        return Article(url=url, final_url=final_url, title=title or "Reddit", description=(comments[0] if comments else title)[:200], text=text,
                       status="partial" if thin else "full", reason="link_or_media_post" if thin else "")
    titles = [clean_text(a.get_text()) for a in soup.select("a.title")[:10]]
    if not titles:
        raise CaptureError("reddit_empty_listing")
    return Article(url=url, final_url=final_url, title=f"Reddit {path.strip('/')}", description="Subreddit listing", text=word("## Öne çıkan başlıklar") + "\n\n" + "\n".join(f"- {t}" for t in titles),
                   status="partial", reason="subreddit_listing")


def fetch_article(url: str, timeout: int = 20) -> Article:
    # Check special media handlers
    if is_reddit_url(url):
        return fetch_reddit(url, timeout=timeout)
    if is_youtube_url(url):
        return fetch_youtube(url, timeout=timeout)
    if is_twitter_url(url):
        return fetch_twitter_thread(url, timeout=timeout)
    if is_instagram_url(url):
        return fetch_instagram(url)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X) CarolineLinkImporter/1.0",
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        headers = getattr(response, "headers", None)
        mime = headers.get_content_type() if headers is not None else "text/html"
        charset = (headers.get_content_charset() if headers is not None else None) or "utf-8"
        raw = response.read(2_000_000)
        final_url = response.geturl() if hasattr(response, "geturl") else url

    if mime == "application/pdf" or mime.startswith("image/"):  # decoding these as text would store garbage
        kind = "pdf_asset" if mime == "application/pdf" else "image_asset"
        name = urllib.parse.urlparse(final_url).path.rsplit("/", 1)[-1] or final_url
        return Article(url=url, final_url=final_url, title=name, description=f"{mime} file", text="", status="partial", reason=kind)
    body = raw.decode(charset, errors="replace")
    title, description, text = extract_readable_markdown(body, final_url)
    if is_wall(title, text):
        raise CaptureError("login_or_bot_wall")
    thin = len(text.strip()) < 80
    return Article(url=url, final_url=final_url, title=title, description=description, text=text,
                   status="partial" if thin else "full", reason="very_short" if thin else "")


def summarize(text: str, description: str = "") -> list[str]:
    candidates: list[str] = []
    if description:
        candidates.append(description)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    for sentence in sentences:
        sentence = clean_text(sentence)
        if 80 <= len(sentence) <= 260 and sentence not in candidates:
            candidates.append(sentence)
        if len(candidates) >= 5:
            break
    return candidates[:5]


def slugify(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    return value[:70] or "shared-link"


def note_name(article: Article) -> str:
    digest = hashlib.sha256(article.final_url.encode("utf-8")).hexdigest()[:10]
    return f"{slugify(article.title)}-{digest}.md"


def capture_lines(article: Article) -> str:
    lines = ""
    if article.status != "full":
        lines += f'\ncapture_status: "{article.status}"\ncapture_reason: "{article.reason}"'
    if article.media:  # image URLs whose text media.py reads later
        lines += f"\nmedia_urls: {json.dumps(list(article.media))}"
    return lines


def markdown_note(article: Article, captured_at: str) -> str:
    body = article.text[:15000]
    summary = summarize(article.text, article.description)
    summary_lines = "\n".join(f"- {line}" for line in summary) or "- Summary pending."
    return f"""---
type: Inbox
description: "Shared link captured from phone"
tags: [phone, link, inbox]
source_url: "{article.final_url}"
shared_urls: {json.dumps([article.url])}{capture_lines(article)}
captured_at: "{captured_at}"
---

# {article.title}

Source: [{article.final_url}]({article.final_url})

## Quick summary

{summary_lines}

## Readable text

{body}

## Processing notes

- Imported from phone link inbox.
- Promote to Knowledge or a Project note only after review.
"""


def pending_markdown_note(url: str, captured_at: str, error: str, attempts: int = 1) -> str:
    """Keep a URL in the Brain inbox when fetching its page is unavailable."""
    safe_url = url.replace('"', "%22")
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]
    status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
    return f"""---
type: Inbox
description: "Shared link captured from phone; content fetch {status}"
tags: [phone, link, inbox, pending]
source_url: "{safe_url}"
fetch_status: {status}
fetch_attempts: {attempts}
fetch_last_attempt: "{_dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()}"
fetch_error: {json.dumps(error[:160], ensure_ascii=False)}
captured_at: "{captured_at}"
---

# Shared link pending fetch

Source: [{url}]({url})

## Quick summary

- The URL was captured successfully, but its page could not be fetched yet.
- Retry the local importer when network access is available.

## Processing notes

- Import error: {error}
- Pending capture id: {digest}
"""


def vault_notes(store: Path) -> list[Path]:
    """Every note that can carry a captured link: whole vault, minus hidden dirs and generated Reports."""
    return [
        p for p in store.rglob("*.md")
        if not any(part.startswith(".") for part in p.relative_to(store).parts) and p.relative_to(store).parts[0] != "Reports"
    ]


def ledger_known_urls(store: Path) -> set[str]:
    """URLs as they were SHARED, whose note still exists. A note stores the URL after redirects (Reddit short
    links, YouTube share parameters), so only the ledger knows the original form. Pending notes are not
    'known': they are retried."""
    known: set[str] = set()
    for ledger in (store / "Inbox" / "shared-links.md",):
        if not ledger.is_file():
            continue
        for line in ledger.read_text(encoding="utf-8").splitlines():
            m = re.search(r"`(https?://[^`]+)`.*`([^`]+\.md)`", line)
            target = store / m.group(2) if m else None
            if target and target.is_file() and not m.group(2).startswith("_to_delete/") \
                    and not re.search(r"^fetch_status:\s*pending\s*$", target.read_text(encoding="utf-8", errors="ignore")[:3000], re.M):
                known.add(capture_key(m.group(1)))
    return known


def import_links(source: Path, store: Path, limit: int | None = None) -> dict[str, object]:
    source = source.expanduser().resolve()
    store = store.expanduser().resolve()
    destination = store / "Inbox"
    destination.mkdir(parents=True, exist_ok=True)
    urls = extract_urls(source)
    if limit is not None:
        urls = urls[:limit]
    captured_at = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()
    imported: list[str] = []
    imported_records: list[tuple[str, str, str]] = []

    # One link = one note = one place. A URL already captured ANYWHERE in the vault (promoted,
    # archived, even moved to _to_delete) is never fetched again; only a pending placeholder
    # still sitting in Inbox is retried in place.
    known_urls: set[str] = set()
    pending_notes: dict[str, Path] = {}
    pending_attempts: dict[str, int] = {}
    recent_pending: set[str] = set()  # tried less than RETRY_AFTER ago: leave alone for now
    first_seen: dict[str, str] = {}
    for note in vault_notes(store):
        head = note.read_text(encoding="utf-8", errors="ignore")[:3000]  # frontmatter is at the top
        match = re.search(r'^source_url:\s*"([^"]+)"', head, re.M)
        if not match:
            continue
        key = capture_key(match.group(1))
        shared = re.search(r"^shared_urls:\s*(\[.*\])\s*$", head, re.M)  # URLs as they were shared (before redirects)
        for extra in json.loads(shared.group(1)) if shared else []:
            known_urls.add(capture_key(extra))
        in_inbox = note.parent in (destination, destination / "Links")
        if in_inbox and re.search(r'^fetch_status:\s*pending\s*$', head, re.M):
            pending_notes[key] = note
            att = re.search(r"^fetch_attempts:\s*(\d+)", head, re.M)
            pending_attempts[key] = int(att.group(1)) if att else 1
            cap = re.search(r'^captured_at:\s*"([^"]+)"', head, re.M)
            first_seen[key] = cap.group(1) if cap else captured_at
            last = re.search(r'^fetch_last_attempt:\s*"([^"]+)"', head, re.M)
            try:
                if last and _dt.datetime.now(_dt.timezone.utc) - _dt.datetime.fromisoformat(last.group(1)) < RETRY_AFTER:
                    recent_pending.add(key)
            except ValueError:
                pass
        else:
            known_urls.add(key)
    known_urls |= ledger_known_urls(store)
    skipped: list[str] = []
    failed: list[dict[str, str]] = []
    for url in urls:
        if capture_key(url) in known_urls or capture_key(url) in recent_pending:
            skipped.append(url)
            continue
        try:
            article = fetch_article(url)
            # A successful retry replaces its pending placeholder: the note gets its real name (from the title) and the
            # placeholder "shared-link-<hash>.md" moves to _to_delete/. Writing into the placeholder kept that name forever.
            pending_target = pending_notes.get(capture_key(url))
            target = destination / note_name(article)
            if pending_target is not None or not target.exists():
                target.write_text(markdown_note(article, captured_at), encoding="utf-8")
                if pending_target is not None and pending_target != target:
                    retired = store / "_to_delete" / pending_target.relative_to(store)
                    retired.parent.mkdir(parents=True, exist_ok=True)
                    pending_target.rename(retired)
                    update_ledger_link(store / "Inbox" / "shared-links.md", str(pending_target.relative_to(store)), str(target.relative_to(store)))
                rel_path = str(target.relative_to(store))
                imported.append(rel_path)
                imported_records.append((url, rel_path, captured_at))
        except Exception as exc:  # noqa: BLE001 - batch importer reports per-link failures.
            key = capture_key(url)
            pending_target = pending_notes.get(key)
            attempts = pending_attempts.get(key, 0) + 1
            if pending_target is None:
                digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]
                pending_target = destination / f"shared-link-{digest}.md"
            existed = pending_target.exists()
            pending_target.write_text(  # the attempt counter moves forward; after MAX_ATTEMPTS the note says "failed" and is left alone
                pending_markdown_note(url, first_seen.get(key, captured_at), str(exc), attempts), encoding="utf-8")
            if not existed:
                rel_path = str(pending_target.relative_to(store))
                imported.append(rel_path)
                imported_records.append((url, rel_path, captured_at))
            failed.append({"url": url, "error": str(exc)})
    if imported_records:
        sync_shared_links_ledger(store, source, imported_records)

    return {
        "ok": not failed,
        "source": str(source),
        "destination": str(destination),
        "url_count": len(urls),
        "imported": imported,
        "skipped_existing": len(skipped),
        "failed": failed,
    }


SHARED_LINKS_HEADER = """---
type: Ledger
---

# iPhone Paylaşılan Bağlantılar Defteri (Shared Links Ledger)

Bu dosya, iPhone üzerinden paylaştığınız bağlantıların durumunu, geliş tarihini ve kasanızda nereye işlendiğini takip eder.

> **Nasıl Çalışır?**: iPhone Kısayollar veya Paylaşım sayfası üzerinden yeni bir bağlantı gönderdiğinizde, sistem bağlantıyı otomatik algılar, işler ve aşağıdaki tabloyu günceller. Henüz işlenmemişler `⏳ PENDING`, işlenenler `✅ PROCESSED` olarak işaretlenir.

---

| Durum | Gönderilme Tarihi | İşlenme Tarihi | Paylaşılan Bağlantı | Hedef Not |
|---|---|---|---|---|
"""

SHARED_LINKS_HEADER_EN = """---
type: Ledger
---

# Shared links

Every link sent from the phone, when it arrived and the note it became.

| Status | Sent | Processed | Link | Note |
|---|---|---|---|---|
"""


def sync_shared_links_ledger(
    store: Path, source: Path, processed_items: list[tuple[str, str, str]]
) -> None:
    """Update the one ledger, Inbox/shared-links.md in the vault. The phone sees link status on 00-Durum.pdf, so no
    copies are written into the iCloud inboxes (they were read back as input and hid which file the Shortcut uses)."""
    ledger_files: list[Path] = [store / "Inbox" / "shared-links.md"]

    # De-duplicate paths while preserving resolved locations
    unique_ledgers: list[Path] = []
    seen_paths = set()
    for lp in ledger_files:
        p_resolved = lp.expanduser()
        if p_resolved not in seen_paths:
            seen_paths.add(p_resolved)
            unique_ledgers.append(p_resolved)

    for ledger_path in unique_ledgers:
        try:
            ledger_path.parent.mkdir(parents=True, exist_ok=True)
            if not ledger_path.exists() or not ledger_path.stat().st_size:
                text = SHARED_LINKS_HEADER if turkish() else SHARED_LINKS_HEADER_EN
            else:
                text = safe_read_text(ledger_path)
                if not text.strip():
                    text = SHARED_LINKS_HEADER if turkish() else SHARED_LINKS_HEADER_EN

            lines = text.splitlines()
            new_lines = []
            for line in lines:
                matched = False
                for url, note_path, processed_at in processed_items:
                    if url in line and "PROCESSED" not in line:
                        now_str = processed_at[:16].replace("T", " ")
                        new_lines.append(f"| ✅ PROCESSED | {now_str} | {now_str} | `{url}` | `{note_path}` |")
                        matched = True
                        break
                if not matched:
                    new_lines.append(line)

            existing_text = "\n".join(new_lines)
            for url, note_path, processed_at in processed_items:
                if url not in existing_text:
                    now_str = processed_at[:16].replace("T", " ")
                    new_lines.append(f"| ✅ PROCESSED | {now_str} | {now_str} | `{url}` | `{note_path}` |")

            ledger_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        except Exception:
            pass


X_STATUS_RE = re.compile(r"https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/(?!i/)[A-Za-z0-9_]+/status/(\d+)")


def canonical_x_url(text: str) -> str:
    """x.com/<handle>/status/<id> -> x.com/i/status/<id>: same post, no creator handle (Rule 7)."""
    return X_STATUS_RE.sub(r"https://x.com/i/status/\1", text)


def capture_key(url: str) -> str:
    """Ignore social share tracking. A carousel slide link (img_index) is the same post: the fetch reads every slide."""
    url = url.strip().rstrip("`.,;:!?)'\"")  # older captures kept a trailing backtick
    url = canonical_x_url(url)
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc.lower()
    if host in {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "www.instagram.com", "instagram.com"}:
        query = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(parts.query)
                                      if k not in {"s", "t", "stkn", "igsh", "img_index"} and not k.startswith("utm_")])
        return urllib.parse.urlunsplit((parts.scheme, host, parts.path.rstrip("/") or "/", query, ""))
    return url


def update_ledger_link(ledger_file: Path, old_rel_path: str, new_rel_path: str) -> bool:
    """Update target note path in shared-links.md."""
    if not ledger_file.exists():
        return False
    try:
        content = ledger_file.read_text(encoding="utf-8")
        if old_rel_path in content:
            updated = content.replace(f"`{old_rel_path}`", f"`{new_rel_path}`")
            if updated != content:
                ledger_file.write_text(updated, encoding="utf-8")
                return True
    except Exception:
        pass
    return False


def append_to_category_index(index_file: Path, note_stem: str, category: str) -> None:
    """Appends note reference to the target category index.md."""
    index_file.parent.mkdir(parents=True, exist_ok=True)
    link = f"[[{note_stem}]]"
    if index_file.exists():
        content = index_file.read_text(encoding="utf-8")
        if link not in content:
            updated = content.rstrip() + f"\n- {link}\n"
            index_file.write_text(updated, encoding="utf-8")
    else:
        index_file.write_text(
            f"# {category}\n\n## Entries\n- {link}\n",
            encoding="utf-8",
        )
