"""Command line interface for llms-txt-kit."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .audit import run as run_audit
from .crawlers import check as check_crawlers
from .crawlers import summarize
from .generate import SiteConfig, load_pages, render_llms_full, render_llms_txt, write_all

GREEN, YELLOW, RED, DIM, RESET = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[0m"


def _colour(enabled: bool):
    if enabled and sys.stdout.isatty():
        return GREEN, YELLOW, RED, DIM, RESET
    return "", "", "", "", ""


def _read_facts(path: str | None) -> str:
    if not path:
        return ""
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def cmd_generate(args: argparse.Namespace) -> int:
    cfg = SiteConfig(
        root=args.root,
        base_url=args.base_url,
        name=args.name,
        summary=args.summary,
        facts=_read_facts(args.facts),
        skip=tuple(args.skip or ()),
    )
    if args.stdout:
        pages = load_pages(cfg)
        sys.stdout.write(render_llms_full(pages, cfg) if args.full else render_llms_txt(pages, cfg))
        return 0

    stats = write_all(cfg, dry_run=args.dry_run)
    verb = "would write" if args.dry_run else "wrote"
    print(f"{verb} {stats['mirrors']} Markdown mirrors from {stats['pages']} pages "
          f"({stats['words']:,} words)")
    if not args.dry_run:
        print(f"{verb} {os.path.join(args.root, 'llms.txt')}")
        print(f"{verb} {os.path.join(args.root, 'llms-full.txt')}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    cfg = SiteConfig(root=args.root, base_url=args.base_url, skip=tuple(args.skip or ()))
    findings = run_audit(cfg)

    if args.json:
        print(json.dumps([f.__dict__ for f in findings], indent=2))
    else:
        g, y, r, d, z = _colour(not args.no_colour)
        icons = {"error": f"{r}error{z}", "warn": f"{y} warn{z}", "info": f"{d} info{z}"}
        for f in findings:
            if args.errors_only and f.level != "error":
                continue
            print(f"{icons[f.level]}  {f.page}\n        {f.code}: {f.message}")
        counts = {lv: len([f for f in findings if f.level == lv]) for lv in ("error", "warn", "info")}
        if not findings:
            print(f"{g}no issues found{z}")
        else:
            print(f"\n{counts['error']} errors, {counts['warn']} warnings, {counts['info']} notes")

    return 1 if any(f.level == "error" for f in findings) else 0


def cmd_crawlers(args: argparse.Namespace) -> int:
    results = check_crawlers(args.url, timeout=args.timeout)
    g, _y, r, d, z = _colour(not args.no_colour)

    if args.json:
        print(json.dumps([res.__dict__ for res in results], indent=2))
    else:
        print(f"Requesting {args.url} as each known AI crawler\n")
        print(f"{'CRAWLER':<22} {'CATEGORY':<10} {'STATUS':<8} WHY IT MATTERS")
        for res in results:
            status = f"{g}{res.status}{z}" if res.ok else f"{r}{res.status or 'ERR'}{z}"
            print(f"{res.name:<22} {res.category:<10} {status:<17} {res.reason}")
        s = summarize(results)
        print()
        if s["blocked"]:
            print(
                f"{r}{s['blocked']} of {s['total']} blocked{z} "
                f"(search: {s['blocked_search']}, training: {s['blocked_training']}, "
                f"user-triggered: {s['blocked_user']})"
            )
            print(
                f"{d}robots.txt is advisory. A 403 here usually means your CDN or WAF is "
                f"enforcing its own AI-bot policy.{z}"
            )
        else:
            print(f"{g}all {s['total']} crawlers can reach this URL{z}")

    return 1 if (args.strict and any(not res.ok for res in results)) else 0


def build_parser() -> argparse.ArgumentParser:
    invoked = Path(sys.argv[0]).name or "ai-crawler-check"
    p = argparse.ArgumentParser(
        prog=invoked,
        description="Check whether AI crawlers can reach your site, and generate the "
                    "llms.txt and Markdown layer they read once they can.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="write llms.txt, llms-full.txt and .md mirrors")
    gen.add_argument("root", help="directory containing the built static site")
    gen.add_argument("--base-url", required=True, help="public base URL, e.g. https://example.com")
    gen.add_argument("--name", default="", help="site name for the llms.txt heading")
    gen.add_argument("--summary", default="", help="one-paragraph summary for the blockquote")
    gen.add_argument("--facts", help="path to a Markdown file of canonical facts to embed")
    gen.add_argument("--skip", nargs="*", help="path fragments to exclude")
    gen.add_argument("--dry-run", action="store_true", help="report without writing")
    gen.add_argument("--stdout", action="store_true", help="print llms.txt instead of writing")
    gen.add_argument("--full", action="store_true", help="with --stdout, print llms-full.txt")
    gen.set_defaults(func=cmd_generate)

    aud = sub.add_parser("audit", help="find issues that keep a site out of search and AI answers")
    aud.add_argument("root", help="directory containing the built static site")
    aud.add_argument("--base-url", required=True, help="public base URL")
    aud.add_argument("--skip", nargs="*", help="path fragments to exclude")
    aud.add_argument("--json", action="store_true", help="machine-readable output")
    aud.add_argument("--errors-only", action="store_true", help="hide warnings and notes")
    aud.add_argument("--no-colour", action="store_true")
    aud.set_defaults(func=cmd_audit)

    cra = sub.add_parser("crawlers", help="check whether AI crawlers can reach a live URL")
    cra.add_argument("url", help="a live URL, e.g. https://example.com/")
    cra.add_argument("--timeout", type=float, default=20.0)
    cra.add_argument("--json", action="store_true")
    cra.add_argument("--strict", action="store_true", help="exit non-zero if any crawler is blocked")
    cra.add_argument("--no-colour", action="store_true")
    cra.set_defaults(func=cmd_crawlers)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
