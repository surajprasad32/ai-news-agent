"""Tests for Step 2 dedup, clustering, and press-release/wire single-source collapse."""

from __future__ import annotations

from datetime import datetime, timezone

from news_agent.collector import detect_press_release
from news_agent.dedup import count_independent_sources, deduplicate_and_cluster, normalize_url
from news_agent.models import RawArticle


def _art(
    url: str,
    title: str,
    source_name: str,
    domain: str,
    *,
    snippet: str = "",
    source_type: str = "news",
    is_pr: bool = False,
    wire_sig: str = "",
) -> RawArticle:
    return RawArticle(
        article_id=url,
        url=url,
        normalized_url=normalize_url(url),
        title=title,
        snippet=snippet,
        source_name=source_name,
        source_type=source_type,  # type: ignore[arg-type]
        primary_domain=domain,
        published_at=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        is_press_release=is_pr,
        wire_signature=wire_sig,
    )


def test_url_normalization_drops_tracking():
    a = normalize_url("https://www.Example.com/post/?utm_source=x&fbclid=abc&id=5#top")
    b = normalize_url("https://example.com/post?id=5")
    assert a == b


def test_press_release_reprints_count_as_one_source():
    title = "Acme AI Announces $100M Series B Funding Round"
    snippet = "PR Newswire -- Acme AI today announced a $100M Series B round to scale inference."
    is_pr, sig = detect_press_release(title, snippet, "https://site1.com/acme")
    assert is_pr is True

    arts = [
        _art("https://site1.com/acme", title, "Site 1", "site1.com", snippet=snippet, is_pr=is_pr, wire_sig=sig),
        _art("https://site2.com/acme-news", title, "Site 2", "site2.com", snippet=snippet, is_pr=is_pr, wire_sig=sig),
        _art("https://site3.com/release", title, "Site 3", "site3.com", snippet=snippet, is_pr=is_pr, wire_sig=sig),
    ]
    count, names = count_independent_sources(arts)
    assert count == 1
    assert len(names) == 1

    clusters, _ = deduplicate_and_cluster(arts)
    assert len(clusters) == 1
    assert clusters[0].independent_source_count == 1


def test_near_identical_reprints_without_wire_tag_collapse():
    title = "OpenAI releases GPT-5 with major reasoning improvements"
    snippet = (
        "OpenAI has officially unveiled GPT-5 today, featuring stronger reasoning benchmarks, "
        "lower latency, and wider API access across enterprise and developer tiers globally."
    )
    arts = [
        _art("https://a.com/gpt5", title, "Outlet A", "a.com", snippet=snippet),
        _art("https://b.com/gpt5-copy", title, "Outlet B", "b.com", snippet=snippet),
    ]
    count, _ = count_independent_sources(arts, reprint_threshold=0.85)
    assert count == 1


def test_independent_reporting_clusters_and_counts_all_sources():
    arts = [
        _art(
            "https://openai.com/news/gpt-5",
            "Introducing GPT-5",
            "OpenAI",
            "openai.com",
            snippet="OpenAI announces GPT-5 frontier model today.",
            source_type="official",
        ),
        _art(
            "https://techcrunch.com/gpt-5-launch",
            "OpenAI launches GPT-5 frontier model with reasoning",
            "TechCrunch",
            "techcrunch.com",
            snippet="Reporter analysis of OpenAI GPT-5 pricing and benchmarks.",
        ),
        _art(
            "https://theverge.com/gpt-5-hands-on",
            "OpenAI GPT-5 hands-on: faster reasoning in tests",
            "The Verge",
            "theverge.com",
            snippet="Our independent hands-on testing of GPT-5 revealed mixed coding gains.",
        ),
    ]
    clusters, dropped = deduplicate_and_cluster(arts)
    assert dropped == 0
    assert len(clusters) == 1
    assert clusters[0].independent_source_count == 3
    assert clusters[0].has_official_source is True
