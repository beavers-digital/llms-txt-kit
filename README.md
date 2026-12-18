# llms-txt-kit

[![PyPI](https://img.shields.io/pypi/v/ai-crawler-check)](https://pypi.org/project/ai-crawler-check/)
[![Python](https://img.shields.io/pypi/pyversions/ai-crawler-check)](https://pypi.org/project/ai-crawler-check/)
[![CI](https://github.com/beavers-digital/llms-txt-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/beavers-digital/llms-txt-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Make a static site readable by AI assistants — and find out whether they can reach it at all.**

Generates [`llms.txt`](https://llmstxt.org/), `llms-full.txt` and clean Markdown mirrors
for any static site. Then audits the site for the things that quietly keep it out of
search results and AI answers.

No dependencies. Python 3.10+. One file in, one command out.

```bash
pip install ai-crawler-check

ai-crawler-check crawlers https://example.com/          # who can actually reach you
ai-crawler-check audit    ./public --base-url https://example.com
ai-crawler-check generate ./public --base-url https://example.com
```

> The PyPI package is `ai-crawler-check`; the repository keeps the name `llms-txt-kit`.
> Both `ai-crawler-check` and `llms-txt-kit` are installed as commands and do the same thing.

---

## Why this exists

Large language models do not parse your CSS grid. When ChatGPT, Claude, Perplexity or
Gemini look at a page, they want text with structure. Most sites hand them a wall of
navigation, cookie banners and framework markup, and the useful part gets lost.

`llms.txt` is a convention for fixing that: a Markdown index at the root of your domain
that tells an assistant what the site is and where the real content lives. This tool
produces that file, plus a `.md` mirror of every page, from HTML you already built.

The second half is the part people miss. **Your `robots.txt` is advisory. Your CDN is not.**
Cloudflare, in particular, ships an AI-crawler policy that can return `403` to bots your
own `robots.txt` explicitly allows — and it will prepend its own rules to the `robots.txt`
you serve. You can do everything right on the page and still be invisible.

`llms-txt-kit crawlers` requests your URL once per known AI user-agent and tells you
exactly who gets in.

---

## Commands

### `generate` — build the AI-readable layer

```bash
ai-crawler-check generate ./public \
  --base-url https://example.com \
  --name "Example Studio" \
  --summary "Portland web studio. Custom sites from \$300, delivered in days." \
  --facts ./facts.md \
  --skip es/ drafts/
```

Writes:

| File | What it is |
| --- | --- |
| `llms.txt` | Markdown index: name, summary, canonical facts, link to every page |
| `llms-full.txt` | The whole site as one Markdown document, for a single fetch |
| `<page>.md` | A clean Markdown mirror next to every HTML page |

`--facts` embeds a Markdown file verbatim near the top of both outputs. This is the single
highest-leverage flag: it is where you put the details you want quoted correctly — legal
name, address, phone, prices, what is and is not included. Models reach for concrete,
specific text and skip vague marketing copy.

Useful flags: `--dry-run` to preview, `--stdout` to pipe `llms.txt` somewhere else,
`--stdout --full` for `llms-full.txt`.

### `audit` — find what is holding the site back

```bash
ai-crawler-check audit ./public --base-url https://example.com
```

Checks every page for:

- missing or duplicate `<title>` and `<meta name="description">`, and lengths that get truncated
- missing `<h1>`, multiple `<h1>`, heading levels that skip
- missing `rel=canonical`, or a canonical pointing at the wrong URL
- **invalid JSON-LD** — structured data that does not parse is structured data Google ignores
- **non-reciprocal `hreflang`** — if page A declares B but B does not declare A, search engines
  discard the relationship entirely. This is the most common multilingual bug and it is silent.
- broken internal links
- `robots.txt` with no `Sitemap:` line, or no pointer to `llms.txt`

Exits non-zero when it finds an error, so it works in CI. Add `--json` for machine output
or `--errors-only` to quiet the warnings.

### `crawlers` — can AI actually read your site?

```bash
ai-crawler-check crawlers https://example.com/ --strict
```

```
CRAWLER                CATEGORY   STATUS   WHY IT MATTERS
GPTBot                 training   403      OpenAI model knowledge of your brand
OAI-SearchBot          search     200      ChatGPT Search index
ClaudeBot              training   403      Anthropic model knowledge
PerplexityBot          search     403      Perplexity index
Google-Extended        training   403      Gemini grounding and AI Overviews
Googlebot              search     200      classic Google Search
...

8 of 15 blocked (search: 2, training: 5, user-triggered: 1)
robots.txt is advisory. A 403 here usually means your CDN or WAF is enforcing its own AI-bot policy.
```

Crawlers are grouped by what blocking them actually costs you:

- **search** — you disappear from ChatGPT Search, Perplexity, Copilot, Google
- **training** — models never learn your brand exists, so they never recommend it unprompted
- **user** — someone explicitly asks an assistant to open your page and it cannot

`--strict` exits non-zero if anything is blocked, which makes it a usable uptime check.

---

## A real example

This tool was extracted from the work on [beavers.digital](https://beavers.digital).
Live output: [`beavers.digital/llms.txt`](https://beavers.digital/llms.txt) ·
[`llms-full.txt`](https://beavers.digital/llms-full.txt) ·
[`faq.md`](https://beavers.digital/faq.md)

On the first run against that site, `crawlers` reported **GPTBot, ClaudeBot and
PerplexityBot returning 403** while `robots.txt` said `Allow: /`. The cause was a CDN-level
AI-bot setting, not anything in the site. Nothing on the page could have revealed that.

`audit` on the same codebase found non-reciprocal `hreflang` on the terms and privacy
pages — both locales pointed at `/about` instead of at each other, so Google had been
discarding the language relationship for those URLs.

Both were invisible until something measured them.

---

## Use it in CI

```yaml
name: llms.txt
on: [push]

jobs:
  geo:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install ai-crawler-check
      - run: ai-crawler-check audit ./public --base-url https://example.com
      - run: ai-crawler-check generate ./public --base-url https://example.com
```

Run `crawlers --strict` on a schedule rather than on push — a CDN setting can change
under you without a deploy.

---

## What this tool will not do

It does not get you recommended by an AI assistant. Nothing does, on its own.

Models surface what they can read, what is specific, and what is corroborated somewhere
other than your own domain. This tool handles the first two. The third is reputation, and
it is earned off-site.

Treat `llms.txt` as making your facts quotable, not as a ranking trick.

---

## Install

```bash
pip install ai-crawler-check
```

Or run from a checkout with no install at all:

```bash
git clone https://github.com/beavers-digital/llms-txt-kit
cd llms-txt-kit
python -m llmstxt_kit generate ./site --base-url https://example.com
```

Python 3.10 or newer. No third-party dependencies, by design — this runs in CI without a
lockfile and without a supply chain.

---

## Contributing

Issues and pull requests are welcome, especially:

- new AI crawler user-agents as they appear
- audit checks that caught a real bug on a real site
- extraction fixes for HTML patterns that come out wrong

Run the tests with `python -m pytest tests/ -q`.

## License

MIT © [Beavers Digital](https://beavers.digital)
