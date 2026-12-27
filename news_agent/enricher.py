"""Step 5: Safe full-text extraction (trafilatura) and independent corroboration search."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Callable

import httpx
import trafilatura

from news_agent.collector import RobotsCache, build_gdelt_search_url, make_article_id, parse_gdelt_date
from news_agent.config import HttpConfig, PipelineConfig
from news_agent.dedup import (
    _COMMON_AI_WORDS,
    _STOPWORDS,
    _domain_key,
    count_independent_sources,
    normalize_url,
    titles_same_event,
)
from news_agent.models import RawArticle, StoryCluster
from news_agent.security import UnsafeUrlError, safe_fetch
from news_agent.source_rules import classify_source, host_of

logger = logging.getLogger("news_agent.enricher")

def extract_article_text(
    url: str,
    http_config: HttpConfig,
    *,
    client: httpx.Client | None = None,
) -> tuple[str, bool]:
    """Fetch HTML via SSRF-safe safe_fetch and extract main text with trafilatura.

    Returns (text, is_partial). Never uses trafilatura.fetch_url directly.
    """
    try:
        resp = safe_fetch(
            url,
            http_config,
            client=client,
            accept="text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
        )
        if resp.status_code != 200:
            return "", True
        ctype = resp.content_type.lower()
        # Refuse executables, archives, binaries, attachments.
        if ctype and not any(allowed in ctype for allowed in ("text/html", "application/xhtml", "text/plain")):
            return "", True
        if "text/plain" in ctype:
            cleaned = resp.text.strip()
            return cleaned, len(cleaned) < 400
        extracted = trafilatura.extract(
            resp.text,
            include_comments=False,
            include_tables=True,
            favor_precision=True,
            output_format="txt",
        )
        if extracted and len(extracted.strip()) >= 250:
            return extracted.strip(), False
        if extracted and extracted.strip():
            return extracted.strip(), True
        return "", True
    except (UnsafeUrlError, httpx.HTTPError, OSError, Exception) as exc:
        logger.debug("Full-text extraction failed for %s: %s", url, type(exc).__name__)
        return "", True


def _is_primary(article: RawArticle) -> bool:
    return classify_source(article) in ("company", "research")


def build_search_query(title: str) -> str:
    """Up to four telling words. GDELT requires every word to match, so fewer is better."""
    words = [w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) >= 3 and not w.isdigit()]
    words = [w for w in dict.fromkeys(words) if w not in _STOPWORDS]
    specific = [w for w in words if w not in _COMMON_AI_WORDS]
    names = [w for w in words if w in _COMMON_AI_WORDS]
    return " ".join((names[:1] + specific[:3]) if specific else names[:4])


class CorroborationSearch:
    """Finds other publishers through GDELT, slowly and politely. Stops for this run if GDELT refuses."""

    def __init__(
        self,
        http_config: HttpConfig,
        *,
        client: httpx.Client | None,
        delay_seconds: float,
        title_threshold: float,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.http_config = http_config
        self.client = client
        self.delay_seconds = delay_seconds
        self.title_threshold = title_threshold
        self.sleep_fn = sleep_fn
        self.robots = RobotsCache(http_config, client=client)
        self.searches = 0
        self.failures = 0
        self.last_problem = ""

    @staticmethod
    def find_in_feeds(
        story: StoryCluster, pool: list[RawArticle], *, max_needed: int, existing_domains: set[str], title_threshold: float
    ) -> list[RawArticle]:
        """Other publishers' reports about the same event, from feeds that were already downloaded."""
        found: list[RawArticle] = []
        seen_domains = set(existing_domains)
        for art in pool:
            if len(found) >= max_needed:
                break
            if _domain_key(art) in seen_domains or classify_source(story.lead_article) == "research":
                continue
            if titles_same_event(story.canonical_title, art.title, title_threshold=title_threshold):
                seen_domains.add(_domain_key(art))
                found.append(art.model_copy(update={"normalized_url": normalize_url(art.url)}))
        return found

    def find(self, story: StoryCluster, *, max_needed: int, existing_domains: set[str]) -> list[RawArticle]:
        query = build_search_query(story.canonical_title)
        if not query or self.failures >= 2:
            return []
        url = build_gdelt_search_url(query)
        try:
            if not self.robots.allowed(url):
                self.failures = 2
                self.last_problem = "not allowed by robots.txt"
                return []
            if self.searches:
                self.sleep_fn(self.delay_seconds)
            self.searches += 1
            resp = safe_fetch(url, self.http_config, client=self.client, accept="application/json")
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            items = json.loads(resp.text).get("articles", [])
        except Exception as exc:
            self.failures += 1
            self.last_problem = f"{type(exc).__name__}: {exc}"[:160]
            logger.warning("Corroboration search failed (%d/2): %s", self.failures, self.last_problem)
            return []
        self.failures = 0

        found: list[RawArticle] = []
        seen_domains = set(existing_domains)
        for item in items if isinstance(items, list) else []:
            title = str(item.get("title") or "").strip()
            link = normalize_url(str(item.get("url") or ""))
            if not title or not link.startswith(("http://", "https://")):
                continue
            # The search is broad. Keep a result only if its headline is clearly about the same event.
            if not titles_same_event(story.canonical_title, title, title_threshold=self.title_threshold):
                continue
            host = host_of(link)
            cand = RawArticle(
                article_id=make_article_id(link),
                url=link,
                normalized_url=link,
                title=title,
                source_name=host,
                source_type="news",
                primary_domain=host,
                published_at=parse_gdelt_date(item.get("seendate")),
                via_search=True,
            )
            dom = _domain_key(cand)
            if dom in seen_domains:
                continue
            seen_domains.add(dom)
            found.append(cand)
            if len(found) >= max_needed:
                break
        return found


def enrich_stories(
    stories: list[StoryCluster],
    http_config: HttpConfig,
    pipeline_cfg: PipelineConfig,
    *,
    client: httpx.Client | None = None,
    errors: list[str] | None = None,
    pool: list[RawArticle] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> None:
    """Populate full text for lead + corroborating sources and locate primary sources."""
    owns_client = client is None
    if owns_client:
        client = httpx.Client(
            verify=True,
            follow_redirects=False,
            timeout=httpx.Timeout(http_config.timeout_seconds),
        )
    assert client is not None
    search = CorroborationSearch(
        http_config,
        client=client,
        delay_seconds=pipeline_cfg.search_delay_seconds,
        title_threshold=pipeline_cfg.cluster_title_similarity,
        sleep_fn=sleep_fn,
    )

    try:
        for story in stories:
            # 1. Lead article full text.
            lead = story.lead_article
            text, is_partial = extract_article_text(lead.normalized_url, http_config, client=client)
            if text:
                lead.full_text = text
                lead.partial_text = is_partial
            else:
                lead.full_text = lead.snippet
                lead.partial_text = True

            # 2. Check existing cluster articles for primary sources & extract their text.
            existing_domains: set[str] = {_domain_key(lead)}
            extra_sources: list[RawArticle] = []

            for art in story.articles:
                if art.normalized_url == lead.normalized_url:
                    continue
                if _is_primary(art) and not story.primary_source_url:
                    story.has_primary_source = True
                    story.primary_source_url = art.normalized_url
                dom = _domain_key(art)
                if dom in existing_domains:
                    continue
                existing_domains.add(dom)
                if len(extra_sources) < pipeline_cfg.max_extra_sources_per_story:
                    extra_text, extra_partial = extract_article_text(
                        art.normalized_url, http_config, client=client
                    )
                    art.full_text = extra_text if extra_text else art.snippet
                    art.partial_text = extra_partial if extra_text else True
                    extra_sources.append(art)

            if _is_primary(lead) and not story.primary_source_url:
                story.has_primary_source = True
                story.primary_source_url = lead.normalized_url

            # 3. If the group has too few other sources, search for more.
            needed = pipeline_cfg.max_extra_sources_per_story - len(extra_sources)
            if needed > 0:
                found = search.find_in_feeds(
                    story,
                    pool or [],
                    max_needed=needed,
                    existing_domains=existing_domains,
                    title_threshold=pipeline_cfg.cluster_title_similarity,
                )
                # Ask the slower outside search only when no second source is known yet.
                if not found and not extra_sources:
                    found = search.find(story, max_needed=needed, existing_domains=existing_domains)
                for art in found:
                    extra_text, extra_partial = extract_article_text(
                        art.normalized_url, http_config, client=client
                    )
                    art.full_text = extra_text if extra_text else art.snippet
                    art.partial_text = extra_partial if extra_text else True
                    if _is_primary(art) and not story.primary_source_url:
                        story.has_primary_source = True
                        story.primary_source_url = art.normalized_url
                    extra_sources.append(art)

            story.corroborating_sources = extra_sources
            # Refresh independent source count using lead + cluster + newly found sources (still collapsing reprints!).
            combined = list(story.articles)
            seen_u = {a.normalized_url for a in combined}
            for a in extra_sources:
                if a.normalized_url not in seen_u:
                    combined.append(a)
                    seen_u.add(a.normalized_url)
            count, names = count_independent_sources(
                combined, reprint_threshold=pipeline_cfg.reprint_similarity_threshold
            )
            story.independent_source_count = count
            story.independent_source_names = names
        if search.last_problem and errors is not None:
            errors.append(f"Search for second sources had problems: {search.last_problem}")
    finally:
        if owns_client:
            client.close()
