"""Tests for Step 1 collector: defusedxml XXE protection, robots.txt, failing source isolation."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx

from news_agent.collector import collect_from_sources, parse_feed_xml
from news_agent.config import HttpConfig, SourceConfig


def _src(**kwargs) -> SourceConfig:
    defaults = dict(
        name="TestFeed",
        type="news",
        kind="rss",
        url="https://example.com/feed.xml",
    )
    defaults.update(kwargs)
    return SourceConfig(**defaults)


def test_parse_rss_and_cutoff():
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Test</title>
      <item>
        <title>New AI model launches</title>
        <link>https://example.com/new</link>
        <description>&lt;p&gt;Big release details.&lt;/p&gt;</description>
        <pubDate>Sun, 27 Dec 2026 12:00:00 +0000</pubDate>
      </item>
      <item>
        <title>Old article</title>
        <link>https://example.com/old</link>
        <pubDate>Mon, 21 Dec 2026 12:00:00 +0000</pubDate>
      </item>
    </channel></rss>"""
    cutoff = datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    items = parse_feed_xml(xml, _src(), since_dt=cutoff)
    assert len(items) == 1
    assert items[0].title == "New AI model launches"
    assert "Big release details" in items[0].snippet


def test_defusedxml_blocks_xxe():
    evil_xml = b"""<?xml version="1.0"?>
    <!DOCTYPE foo [
      <!ELEMENT foo ANY >
      <!ENTITY xxe SYSTEM "file:///etc/passwd" >
    ]>
    <rss version="2.0"><channel><item><title>&xxe;</title><link>https://example.com/x</link></item></channel></rss>"""
    try:
        parse_feed_xml(evil_xml, _src(), since_dt=datetime(2020, 1, 1, tzinfo=timezone.utc))
        assert False, "defusedxml must reject XML entity declarations"
    except Exception as exc:
        assert "DTD" in type(exc).__name__ or "Entities" in type(exc).__name__ or "Forbidden" in type(exc).__name__


def test_failing_source_does_not_stop_run(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if "robots.txt" in str(request.url):
            return httpx.Response(404)
        if "bad.example" in str(request.url):
            return httpx.Response(500, text="server error")
        return httpx.Response(
            200,
            text="""<?xml version="1.0"?>
            <rss version="2.0"><channel><item>
              <title>Good AI story</title>
              <link>https://good.example/story</link>
              <pubDate>Sun, 27 Dec 2026 12:00:00 +0000</pubDate>
            </item></channel></rss>""",
            headers={"content-type": "application/rss+xml"},
        )

    monkeypatch.setattr("news_agent.security.validate_public_url", lambda url, resolve_dns=True: url)
    http_cfg = HttpConfig(user_agent="test-agent/1.0")
    sources = [
        _src(name="Bad", url="https://bad.example/feed.xml"),
        _src(name="Good", url="https://good.example/feed.xml"),
    ]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        articles, checked, errors = collect_from_sources(
            sources,
            http_cfg,
            since_dt=datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc),
            client=client,
        )
    assert checked == 2
    assert len(articles) == 1
    assert articles[0].source_name == "Good"
    assert len(errors) == 1


def test_robots_txt_disallow_skips_source(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if "robots.txt" in str(request.url):
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/\n")
        raise AssertionError("Should not have fetched disallowed URL")

    monkeypatch.setattr("news_agent.security.validate_public_url", lambda url, resolve_dns=True: url)
    http_cfg = HttpConfig(user_agent="test-agent/1.0", respect_robots_txt=True)
    sources = [_src(name="Blocked", url="https://blocked.example/private/feed.xml")]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        articles, checked, errors = collect_from_sources(sources, http_cfg, client=client)
    assert checked == 1
    assert articles == []
    assert any("robots.txt" in e for e in errors)
