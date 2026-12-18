"""Turn an HTML page into clean Markdown an LLM can actually read."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

BLOCK_TAGS = ("script", "style", "noscript", "svg", "template", "iframe")
BOILERPLATE_SELECTORS = ("nav", "header", "footer", "aside")


@dataclass
class Page:
    """A single extracted page."""

    path: str
    title: str = ""
    description: str = ""
    lang: str = ""
    canonical: str = ""
    markdown: str = ""
    headings: list[tuple[int, str]] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    jsonld: list[str] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return len(self.markdown.split())


def _strip_blocks(src: str) -> str:
    for tag in BLOCK_TAGS:
        src = re.sub(rf"<{tag}\b[^>]*>.*?</{tag}>", " ", src, flags=re.DOTALL | re.IGNORECASE)
    return src


def _drop_boilerplate(src: str) -> str:
    """Remove nav/header/footer/aside so the model sees content, not chrome."""
    for tag in BOILERPLATE_SELECTORS:
        src = re.sub(rf"<{tag}\b[^>]*>.*?</{tag}>", " ", src, flags=re.DOTALL | re.IGNORECASE)
    return src


def _main_region(src: str) -> str:
    """Prefer <main> or <article> when the page marks one."""
    for tag in ("main", "article"):
        m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", src, flags=re.DOTALL | re.IGNORECASE)
        if m and len(m.group(1)) > 200:
            return m.group(1)
    return src


def inline_to_md(fragment: str, base_url: str = "") -> str:
    """Convert inline HTML (bold, links, code) to Markdown and flatten whitespace."""
    s = fragment
    s = re.sub(r"<(strong|b)\b[^>]*>(.*?)</\1>", r"**\2**", s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<(em|i)\b[^>]*>(.*?)</\1>", r"*\2*", s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<code\b[^>]*>(.*?)</code>", r"`\1`", s, flags=re.DOTALL | re.IGNORECASE)

    def _link(m: re.Match[str]) -> str:
        href, text = m.group(1), re.sub(r"<[^>]+>", "", m.group(2))
        text = html.unescape(text).strip()
        if not text:
            return ""
        if base_url and href.startswith("/"):
            href = base_url.rstrip("/") + href
        return f"[{text}]({href})"

    s = re.sub(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", _link, s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _table_to_md(match: re.Match[str], base_url: str) -> str:
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", match.group(0), flags=re.DOTALL | re.IGNORECASE)
    out: list[str] = []
    header_done = False
    for row in rows:
        cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, flags=re.DOTALL | re.IGNORECASE)
        cells = [inline_to_md(c, base_url) for c in cells]
        if not cells:
            continue
        out.append("| " + " | ".join(cells) + " |")
        if not header_done:
            out.append("|" + "|".join([" --- "] * len(cells)) + "|")
            header_done = True
    return "\n\n" + "\n".join(out) + "\n\n" if out else ""


def html_to_markdown(src: str, base_url: str = "", keep_chrome: bool = False) -> str:
    """Convert a full HTML document to readable Markdown."""
    s = _strip_blocks(src)
    s = _main_region(s)
    if not keep_chrome:
        s = _drop_boilerplate(s)

    s = re.sub(r"<table\b.*?</table>", lambda m: _table_to_md(m, base_url), s, flags=re.DOTALL | re.IGNORECASE)

    for level in range(1, 7):
        s = re.sub(
            rf"<h{level}\b[^>]*>(.*?)</h{level}>",
            lambda m, lv=level: f"\n\n{'#' * lv} {inline_to_md(m.group(1), base_url)}\n\n",
            s,
            flags=re.DOTALL | re.IGNORECASE,
        )

    s = re.sub(
        r"<blockquote\b[^>]*>(.*?)</blockquote>",
        lambda m: "\n\n> " + inline_to_md(m.group(1), base_url) + "\n\n",
        s,
        flags=re.DOTALL | re.IGNORECASE,
    )
    s = re.sub(
        r"<li\b[^>]*>(.*?)</li>",
        lambda m: "\n- " + inline_to_md(m.group(1), base_url),
        s,
        flags=re.DOTALL | re.IGNORECASE,
    )
    s = re.sub(r"</?(ul|ol)\b[^>]*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(
        r"<p\b[^>]*>(.*?)</p>",
        lambda m: "\n\n" + inline_to_md(m.group(1), base_url) + "\n\n",
        s,
        flags=re.DOTALL | re.IGNORECASE,
    )
    s = re.sub(
        r"<(summary|dt)\b[^>]*>(.*?)</\1>",
        lambda m: "\n\n**" + inline_to_md(m.group(2), base_url) + "**\n\n",
        s,
        flags=re.DOTALL | re.IGNORECASE,
    )

    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)

    # Markdown is indentation sensitive; HTML source indentation would become code blocks.
    s = "\n".join(line.strip() for line in s.split("\n"))
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def _meta(src: str, name: str, attr: str = "name") -> str:
    m = re.search(
        rf"<meta\b[^>]*{attr}=[\"']{re.escape(name)}[\"'][^>]*content=[\"']([^\"']*)[\"']",
        src,
        flags=re.IGNORECASE,
    )
    if not m:
        m = re.search(
            rf"<meta\b[^>]*content=[\"']([^\"']*)[\"'][^>]*{attr}=[\"']{re.escape(name)}[\"']",
            src,
            flags=re.IGNORECASE,
        )
    return html.unescape(m.group(1)).strip() if m else ""


def extract(src: str, path: str, base_url: str = "") -> Page:
    """Parse one HTML document into a Page."""
    page = Page(path=path)

    m = re.search(r"<title[^>]*>(.*?)</title>", src, flags=re.DOTALL | re.IGNORECASE)
    page.title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    page.description = _meta(src, "description") or _meta(src, "og:description", "property")

    m = re.search(r"<html\b[^>]*\blang=[\"']([^\"']+)[\"']", src, flags=re.IGNORECASE)
    page.lang = m.group(1) if m else ""

    m = re.search(r"<link\b[^>]*rel=[\"']canonical[\"'][^>]*href=[\"']([^\"']+)[\"']", src, flags=re.IGNORECASE)
    page.canonical = m.group(1) if m else ""

    page.headings = [
        (int(lv), inline_to_md(txt))
        for lv, txt in re.findall(r"<h([1-6])\b[^>]*>(.*?)</h\1>", src, flags=re.DOTALL | re.IGNORECASE)
    ]
    page.links = re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"']", src, flags=re.IGNORECASE)
    page.jsonld = re.findall(
        r"<script\b[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
        src,
        flags=re.DOTALL | re.IGNORECASE,
    )
    page.markdown = html_to_markdown(src, base_url=base_url)
    return page
