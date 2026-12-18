import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llmstxt_kit.extract import extract, html_to_markdown, inline_to_md
from llmstxt_kit.generate import SiteConfig, md_path_for, url_for

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "sample.html")


def load():
    with open(FIXTURE, encoding="utf-8") as fh:
        return fh.read()


def test_extracts_metadata():
    page = extract(load(), "sample.html", base_url="https://example.com")
    assert page.title == "Pricing — Example Studio"
    assert "one-time" in page.description
    assert page.lang == "en"
    assert page.canonical == "https://example.com/pricing"


def test_headings_are_ordered():
    page = extract(load(), "sample.html")
    levels = [lv for lv, _ in page.headings]
    assert levels[0] == 1
    assert any(text == "What you get" for _lv, text in page.headings)


def test_navigation_is_dropped():
    md = html_to_markdown(load())
    assert "Skip to nav" not in md
    assert "Copyright" not in md


def test_tables_become_markdown():
    md = html_to_markdown(load())
    assert "| Plan | Price |" in md
    assert "| --- | --- |" in md
    assert "| Starter | $300 |" in md


def test_lists_have_no_leading_indent():
    md = html_to_markdown(load())
    bullets = [ln for ln in md.split("\n") if ln.lstrip().startswith("- ")]
    assert bullets, "expected list items"
    assert all(not ln.startswith(" ") for ln in bullets)


def test_no_html_survives():
    md = html_to_markdown(load())
    assert "<" not in md.replace("<=", "")


def test_inline_links_are_absolute():
    out = inline_to_md('<a href="/contact">Contact</a>', base_url="https://example.com")
    assert out == "[Contact](https://example.com/contact)"


def test_bold_and_code():
    assert inline_to_md("<strong>hi</strong>") == "**hi**"
    assert inline_to_md("<code>x</code>") == "`x`"


def test_url_mapping():
    assert url_for("index.html", "https://e.com") == "https://e.com/"
    assert url_for("pricing.html", "https://e.com") == "https://e.com/pricing"
    assert url_for("blog/post.html", "https://e.com") == "https://e.com/blog/post"
    assert url_for("es/index.html", "https://e.com") == "https://e.com/es/"


def test_md_path_mapping():
    assert md_path_for("index.html") == "index.md"
    assert md_path_for("blog/post.html") == "blog/post.md"


def test_jsonld_is_captured():
    page = extract(load(), "sample.html")
    assert len(page.jsonld) == 1
    assert "Organization" in page.jsonld[0]


def test_site_config_defaults():
    cfg = SiteConfig(root=".", base_url="https://e.com")
    assert cfg.skip == ()
    assert cfg.name == ""
