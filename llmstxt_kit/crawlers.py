"""Check whether AI crawlers can actually reach a site.

robots.txt is advisory. CDNs (Cloudflare in particular) enforce their own AI-bot
policy at the edge and will return 403 to crawlers your robots.txt explicitly
allows. This module measures what really happens.
"""

from __future__ import annotations

import concurrent.futures
import urllib.error
import urllib.request
from dataclasses import dataclass

#: (name, user-agent, category, why it matters)
CRAWLERS: list[tuple[str, str, str, str]] = [
    (
        "GPTBot",
        ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; "
         "+https://openai.com/gptbot"),
        "training",
        "OpenAI model knowledge of your brand",
    ),
    (
        "OAI-SearchBot",
        "Mozilla/5.0 (compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot)",
        "search",
        "ChatGPT Search index",
    ),
    (
        "ChatGPT-User",
        "Mozilla/5.0 (compatible; ChatGPT-User/1.0; +https://openai.com/bot)",
        "user",
        "user asks ChatGPT to open your page",
    ),
    (
        "ClaudeBot",
        ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ClaudeBot/1.0; "
         "+claudebot@anthropic.com"),
        "training",
        "Anthropic model knowledge",
    ),
    (
        "Claude-SearchBot",
        "Mozilla/5.0 (compatible; Claude-SearchBot/1.0; +claudebot@anthropic.com)",
        "search",
        "Claude web search",
    ),
    (
        "Claude-User",
        "Mozilla/5.0 (compatible; Claude-User/1.0; +Claude-User@anthropic.com)",
        "user",
        "user asks Claude to open your page",
    ),
    (
        "PerplexityBot",
        "Mozilla/5.0 (compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
        "search",
        "Perplexity index",
    ),
    (
        "Perplexity-User",
        "Mozilla/5.0 (compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)",
        "user",
        "Perplexity answering a live question",
    ),
    (
        "Google-Extended",
        "Mozilla/5.0 (compatible; Google-Extended/1.0)",
        "training",
        "Gemini grounding and AI Overviews",
    ),
    (
        "Googlebot",
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "search",
        "classic Google Search",
    ),
    (
        "Bingbot",
        "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
        "search",
        "Bing and Copilot",
    ),
    (
        "Applebot",
        "Mozilla/5.0 (compatible; Applebot/0.1; +http://www.apple.com/go/applebot)",
        "search",
        "Siri and Spotlight",
    ),
    (
        "Applebot-Extended",
        "Mozilla/5.0 (compatible; Applebot-Extended/1.0)",
        "training",
        "Apple Intelligence",
    ),
    (
        "meta-externalagent",
        ("meta-externalagent/1.1 "
         "(+https://developers.facebook.com/docs/sharing/webmasters/crawler)"),
        "training",
        "Meta AI",
    ),
    (
        "CCBot",
        "CCBot/2.0 (https://commoncrawl.org/faq/)",
        "training",
        "Common Crawl, feeds many open models",
    ),
]


@dataclass
class CrawlerResult:
    name: str
    category: str
    reason: str
    status: int
    error: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 400


def _probe(url: str, name: str, ua: str, category: str, reason: str, timeout: float) -> CrawlerResult:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return CrawlerResult(name, category, reason, resp.status)
    except urllib.error.HTTPError as exc:
        return CrawlerResult(name, category, reason, exc.code)
    except Exception as exc:  # noqa: BLE001 - network failures are the point of the report
        return CrawlerResult(name, category, reason, 0, str(exc)[:120])


def check(url: str, timeout: float = 20.0, workers: int = 6) -> list[CrawlerResult]:
    """Request `url` once per known AI crawler user-agent."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(_probe, url, name, ua, cat, why, timeout)
            for name, ua, cat, why in CRAWLERS
        ]
        results = [f.result() for f in futures]
    order = {name: i for i, (name, *_rest) in enumerate(CRAWLERS)}
    return sorted(results, key=lambda r: order[r.name])


def summarize(results: list[CrawlerResult]) -> dict[str, int]:
    blocked = [r for r in results if not r.ok]
    return {
        "total": len(results),
        "reachable": len(results) - len(blocked),
        "blocked": len(blocked),
        "blocked_search": len([r for r in blocked if r.category == "search"]),
        "blocked_training": len([r for r in blocked if r.category == "training"]),
        "blocked_user": len([r for r in blocked if r.category == "user"]),
    }
