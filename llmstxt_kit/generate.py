"""Generate llms.txt, llms-full.txt and Markdown mirrors from a static site."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .extract import Page, extract

SKIP_BASENAMES = {"404.html", "500.html", "offline.html"}


@dataclass
class SiteConfig:
    root: str
    base_url: str
    name: str = ""
    summary: str = ""
    facts: str = ""
    skip: tuple[str, ...] = ()


def discover(root: str, skip: tuple[str, ...] = ()) -> list[str]:
    """Find HTML files worth publishing, in a stable order."""
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "node_modules"))]
        for fn in filenames:
            if not fn.endswith((".html", ".htm")):
                continue
            if fn in SKIP_BASENAMES:
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), root)
            if any(part in rel for part in skip):
                continue
            found.append(rel)
    return sorted(found)


def url_for(rel: str, base_url: str) -> str:
    """Map a file path to its clean public URL."""
    path = rel.replace(os.sep, "/")
    for ext in (".html", ".htm"):
        if path.endswith(ext):
            path = path[: -len(ext)]
            break
    if path == "index":
        path = ""
    elif path.endswith("/index"):
        path = path[: -len("index")]
    return f"{base_url.rstrip('/')}/{path}"


def md_path_for(rel: str) -> str:
    """Where the Markdown mirror of a page lives."""
    path = rel.replace(os.sep, "/")
    for ext in (".html", ".htm"):
        if path.endswith(ext):
            return path[: -len(ext)] + ".md"
    return path + ".md"


def load_pages(cfg: SiteConfig) -> list[Page]:
    pages: list[Page] = []
    for rel in discover(cfg.root, cfg.skip):
        with open(os.path.join(cfg.root, rel), encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        pages.append(extract(src, rel, base_url=cfg.base_url))
    return pages


def render_page_markdown(page: Page, cfg: SiteConfig) -> str:
    url = url_for(page.path, cfg.base_url)
    head = [f"# {page.title or page.path}", ""]
    if page.description:
        head += [f"> {page.description}", ""]
    head += [f"*Source: {url}*", ""]
    return "\n".join(head) + page.markdown.lstrip("\n") + "\n"


def _weight(page: Page, cfg: SiteConfig) -> tuple[int, str]:
    """Home first, then shallow pages, then everything else alphabetically."""
    path = page.path.replace(os.sep, "/")
    depth = path.count("/")
    is_home = path in ("index.html", "index.htm")
    return (0 if is_home else depth + 1, path)


def render_llms_txt(pages: list[Page], cfg: SiteConfig) -> str:
    out = [f"# {cfg.name or cfg.base_url}", ""]
    if cfg.summary:
        out += [f"> {cfg.summary}", ""]
    if cfg.facts:
        out += [cfg.facts.rstrip(), ""]

    out += ["## Pages", ""]
    for page in sorted(pages, key=lambda p: _weight(p, cfg)):
        md_url = f"{cfg.base_url.rstrip('/')}/{md_path_for(page.path)}"
        note = page.description or (page.markdown[:140].replace("\n", " ").strip() + "…")
        out.append(f"- [{page.title or page.path}]({md_url}): {note}")
    out += [
        "",
        "## Optional",
        "",
        (f"- [Full text of every page in one file]({cfg.base_url.rstrip('/')}/llms-full.txt): "
         "complete Markdown corpus"),
        "",
    ]
    return "\n".join(out)


def render_llms_full(pages: list[Page], cfg: SiteConfig) -> str:
    out = [f"# {cfg.name or cfg.base_url} — full content", ""]
    if cfg.summary:
        out += [f"> {cfg.summary}", ""]
    out += [f"Canonical site: {cfg.base_url.rstrip('/')}/", "", "---", ""]
    if cfg.facts:
        out += [cfg.facts.rstrip(), "", "---", ""]
    for page in sorted(pages, key=lambda p: _weight(p, cfg)):
        out.append(render_page_markdown(page, cfg).rstrip())
        out += ["", "---", ""]
    return "\n".join(out).rstrip() + "\n"


def write_all(cfg: SiteConfig, dry_run: bool = False) -> dict[str, int]:
    """Write mirrors + llms.txt + llms-full.txt. Returns a small summary."""
    pages = load_pages(cfg)
    written = 0

    for page in pages:
        target = os.path.join(cfg.root, md_path_for(page.path))
        body = render_page_markdown(page, cfg)
        if not dry_run:
            os.makedirs(os.path.dirname(target) or cfg.root, exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(body)
        written += 1

    if not dry_run:
        with open(os.path.join(cfg.root, "llms.txt"), "w", encoding="utf-8") as fh:
            fh.write(render_llms_txt(pages, cfg))
        with open(os.path.join(cfg.root, "llms-full.txt"), "w", encoding="utf-8") as fh:
            fh.write(render_llms_full(pages, cfg))

    return {
        "pages": len(pages),
        "mirrors": written,
        "words": sum(p.word_count for p in pages),
    }
