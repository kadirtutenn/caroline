"""Markdown note -> the HTML that becomes a phone PDF."""

from __future__ import annotations

import html
from pathlib import Path

import markdown_it

from caroline.words import t

CSS_STYLE = """
@page {
  size: A4;
  margin: 20mm 18mm 20mm 18mm;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: #1a1a1a;
  line-height: 1.65;
  font-size: 11pt;
  margin: 0;
  padding: 0;
}

h1 {
  font-size: 20pt;
  line-height: 1.25;
  color: #0f172a;
  margin-top: 0;
  margin-bottom: 6px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

h2 {
  font-size: 14pt;
  color: #1e293b;
  margin-top: 24px;
  margin-bottom: 8px;
  border-bottom: 1px solid #e2e8f0;
  padding-bottom: 4px;
  font-weight: 600;
}

h3 {
  font-size: 12pt;
  color: #334155;
  margin-top: 18px;
  margin-bottom: 6px;
  font-weight: 600;
}

p {
  margin-top: 0;
  margin-bottom: 12px;
}

strong {
  color: #0f172a;
}

blockquote {
  margin: 16px 0;
  padding: 10px 16px;
  background-color: #f8fafc;
  border-left: 4px solid #3b82f6;
  color: #334155;
  font-style: italic;
  border-radius: 0 6px 6px 0;
}

code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 9.5pt;
  background-color: #f1f5f9;
  padding: 2px 5px;
  border-radius: 4px;
  color: #0f172a;
}

pre {
  background-color: #0f172a;
  color: #f8fafc;
  padding: 12px 16px;
  border-radius: 6px;
  overflow-x: auto;
  font-size: 9pt;
  line-height: 1.5;
}

pre code {
  background-color: transparent;
  color: inherit;
  padding: 0;
}

.meta-box {
  background-color: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 24px;
  font-size: 9.5pt;
  color: #64748b;
  display: flex;
  justify-content: space-between;
}

.meta-box span {
  font-weight: 500;
}

.meta-badge {
  background: #e0f2fe;
  color: #0369a1;
  padding: 2px 8px;
  border-radius: 12px;
  font-weight: 600;
}

table {
  width: 100%;
  border-collapse: collapse;
  margin: 16px 0;
  font-size: 10pt;
}

th, td {
  border: 1px solid #e2e8f0;
  padding: 8px 12px;
  text-align: left;
}

th {
  background-color: #f1f5f9;
  font-weight: 600;
  color: #1e293b;
}

hr {
  border: none;
  border-top: 1px solid #e2e8f0;
  margin: 24px 0;
}

ul, ol {
  margin-top: 0;
  margin-bottom: 12px;
  padding-left: 20px;
}

li {
  margin-bottom: 4px;
}
"""


def extract_frontmatter(content: str) -> tuple[dict[str, str], str]:
    meta = {}
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            raw_meta = parts[1]
            body = parts[2].strip()
            for line in raw_meta.splitlines():
                line = line.strip()
                if ":" in line and not line.startswith("-"):
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, body


def convert_markdown_to_html(md_path: Path) -> str:
    """Raw HTML in a note is escaped: the text comes from web pages and must never run in the renderer."""
    meta, body = extract_frontmatter(md_path.read_text(encoding="utf-8", errors="ignore"))
    title = html.escape(meta.get("title", md_path.stem))
    category, badge = f"Caroline • {t('Okuma kartı')}", f"~{html.escape(meta.get('read_time_minutes') or '1')} {t('dk')}"
    if meta.get("type") == "Status":
        category, badge = f"Caroline • {t('Durum sayfası')}", t("güncel")
    rendered = markdown_it.MarkdownIt("commonmark", {"html": False}).enable("table").disable("image").render(body)
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{title}</title><style>{CSS_STYLE}</style></head>
<body>
  <div class="meta-box"><div><strong>{category}</strong></div><div><span class="meta-badge">{badge}</span></div></div>
  {rendered}
</body></html>
"""
