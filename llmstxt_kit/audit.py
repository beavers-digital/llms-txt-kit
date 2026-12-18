"""Audit a static site for the things that quietly keep it out of search and AI answers."""

from __future__ import annotations

import json
import os
import re
from itertools import pairwise
from dataclasses import dataclass

from .extract import Page
from .generate import SiteConfig, load_pages, url_for

TITLE_MAX = 62
DESC_MIN = 110
DESC_MAX = 165


@dataclass
class Finding:
    level: str  # "error" | "warn" | "info"
    page: str
    code: str
    message: str


def _check_meta(pages: list[Page]) -> list[Finding]:
    out: list[Finding] = []
    titles: dict[str, list[str]] = {}
    descs: dict[str, list[str]] = {}

    for p in pages:
        if not p.title:
            out.append(Finding("error", p.path, "title-missing", "no <title>"))
        elif len(p.title) > TITLE_MAX:
            out.append(
                Finding("warn", p.path, "title-long", f"title is {len(p.title)} chars (>{TITLE_MAX})")
            )
        if not p.description:
            out.append(Finding("error", p.path, "desc-missing", "no meta description"))
        elif not DESC_MIN <= len(p.description) <= DESC_MAX:
            out.append(
                Finding(
                    "warn",
                    p.path,
                    "desc-length",
                    f"description is {len(p.description)} chars (want {DESC_MIN}-{DESC_MAX})",
                )
            )
        if p.title:
            titles.setdefault(p.title, []).append(p.path)
        if p.description:
            descs.setdefault(p.description, []).append(p.path)

    for title, paths in titles.items():
        if len(paths) > 1:
            out.append(
                Finding("error", ", ".join(paths), "title-duplicate", f"duplicate title: {title!r}")
            )
    for paths in descs.values():
        if len(paths) > 1:
            out.append(
                Finding("warn", ", ".join(paths), "desc-duplicate", "duplicate meta description")
            )
    return out


def _check_headings(pages: list[Page]) -> list[Finding]:
    out: list[Finding] = []
    for p in pages:
        h1s = [t for lv, t in p.headings if lv == 1]
        if not h1s:
            out.append(Finding("error", p.path, "h1-missing", "no <h1>"))
        elif len(h1s) > 1:
            out.append(Finding("warn", p.path, "h1-multiple", f"{len(h1s)} <h1> elements"))
        levels = [lv for lv, _ in p.headings]
        for prev, cur in pairwise(levels):
            if cur - prev > 1:
                out.append(
                    Finding("info", p.path, "heading-jump", f"heading jumps h{prev} -> h{cur}")
                )
                break
    return out


def _check_canonical(pages: list[Page], cfg: SiteConfig) -> list[Finding]:
    out: list[Finding] = []
    for p in pages:
        if not p.canonical:
            out.append(Finding("error", p.path, "canonical-missing", "no rel=canonical"))
            continue
        expected = url_for(p.path, cfg.base_url)
        if p.canonical.rstrip("/") != expected.rstrip("/"):
            out.append(
                Finding(
                    "warn",
                    p.path,
                    "canonical-mismatch",
                    f"canonical points to {p.canonical}, expected {expected}",
                )
            )
    return out


def _check_jsonld(pages: list[Page]) -> list[Finding]:
    out: list[Finding] = []
    for p in pages:
        if not p.jsonld:
            out.append(Finding("info", p.path, "jsonld-missing", "no JSON-LD structured data"))
        for i, block in enumerate(p.jsonld):
            try:
                json.loads(block)
            except json.JSONDecodeError as exc:
                out.append(
                    Finding("error", p.path, "jsonld-invalid", f"block {i}: {exc.msg} at line {exc.lineno}")
                )
    return out


def _check_hreflang(cfg: SiteConfig, pages: list[Page]) -> list[Finding]:
    """hreflang must be reciprocal; a one-way declaration is ignored entirely."""
    out: list[Finding] = []
    declared: dict[str, dict[str, str]] = {}

    for p in pages:
        with open(os.path.join(cfg.root, p.path), encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        pairs = re.findall(
            r"<link\b[^>]*hreflang=[\"']([^\"']+)[\"'][^>]*href=[\"']([^\"']+)[\"']", src, flags=re.IGNORECASE
        )
        if pairs:
            declared[url_for(p.path, cfg.base_url).rstrip("/")] = {
                lang: href.rstrip("/") for lang, href in pairs
            }

    for page_url, langs in declared.items():
        if not any(href == page_url for href in langs.values()):
            out.append(
                Finding("error", page_url, "hreflang-no-self", "page does not reference itself in hreflang")
            )
        for lang, href in langs.items():
            if lang == "x-default":
                continue
            other = declared.get(href)
            if other is None:
                continue
            if page_url not in other.values():
                out.append(
                    Finding(
                        "error",
                        page_url,
                        "hreflang-not-reciprocal",
                        f"{href} does not point back (lang={lang})",
                    )
                )
    return out


def _check_links(cfg: SiteConfig, pages: list[Page]) -> list[Finding]:
    out: list[Finding] = []
    existing: set[str] = set()
    for dirpath, _dirnames, filenames in os.walk(cfg.root):
        for fn in filenames:
            rel = os.path.relpath(os.path.join(dirpath, fn), cfg.root).replace(os.sep, "/")
            existing.add("/" + rel)
            if rel.endswith(".html"):
                clean = "/" + rel[: -len(".html")]
                existing.add(clean.replace("/index", "") or "/")
    existing.add("/")

    for p in pages:
        for href in set(p.links):
            if not href.startswith("/") or href.startswith("//"):
                continue
            target = href.split("#")[0].split("?")[0].rstrip("/") or "/"
            if target not in existing and href not in existing:
                out.append(Finding("error", p.path, "link-broken", f"internal link 404: {href}"))
    return out


def _check_robots(cfg: SiteConfig) -> list[Finding]:
    out: list[Finding] = []
    robots = os.path.join(cfg.root, "robots.txt")
    if not os.path.exists(robots):
        out.append(Finding("warn", "robots.txt", "robots-missing", "no robots.txt"))
        return out
    with open(robots, encoding="utf-8", errors="replace") as fh:
        body = fh.read()
    if "Sitemap:" not in body:
        out.append(Finding("warn", "robots.txt", "robots-no-sitemap", "robots.txt has no Sitemap line"))
    if "llms.txt" not in body:
        out.append(
            Finding("info", "robots.txt", "robots-no-llms", "robots.txt does not mention llms.txt")
        )
    return out


def run(cfg: SiteConfig) -> list[Finding]:
    pages = load_pages(cfg)
    findings: list[Finding] = []
    findings += _check_meta(pages)
    findings += _check_headings(pages)
    findings += _check_canonical(pages, cfg)
    findings += _check_jsonld(pages)
    findings += _check_hreflang(cfg, pages)
    findings += _check_links(cfg, pages)
    findings += _check_robots(cfg)
    rank = {"error": 0, "warn": 1, "info": 2}
    return sorted(findings, key=lambda f: (rank[f.level], f.code, f.page))
