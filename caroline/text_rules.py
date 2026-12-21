"""Two small text checks shared by the curator and the reading cards."""

from __future__ import annotations

import re
import urllib.parse

NOISE_PHRASES = (  # marketing talk that must never survive into a reading card (Turkish and English)
    "abone ol",
    "abone olun",
    "takip et",
    "takip edin",
    "beğenmeyi unutma",
    "yoruma yaz",
    "yorumlara yaz",
    "yorum yaz",
    "dm'den",
    "dm at",
    "dm'e",
    "linki profilde",
    "link profilde",
    "link bio",
    "link in bio",
    "profildeki link",
    "kaydet ve paylaş",
    "kaydetmeyi unutma",
    "save this post",
    "save for later",
    "follow for more",
    "follow me",
    "like and subscribe",
    "comment below",
    "comment \"",
    "drop a comment",
    "smash that",
    "sınırlı süre",
    "limited time",
    "kaçırma",
    "don't miss",
)


def normalize(text: str) -> str:
    """Lowercase for matching; folds Turkish dotted/dotless i so both spellings match."""
    return text.replace("İ", "i").replace("I", "i").lower().replace("\u0307", "").replace("ı", "i")


NOISE = [(p, re.compile(r"(?<!\w)" + re.escape(normalize(p)))) for p in NOISE_PHRASES]


def detect_noise(text: str) -> list[str]:
    haystack = normalize(text)
    return [phrase for phrase, pattern in NOISE if pattern.search(haystack)]


def domain_of(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host
