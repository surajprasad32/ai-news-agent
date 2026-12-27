"""Step 1: Collect news items from RSS/Atom feeds, arXiv API, and Hacker News API."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any
from urllib.parse import urlencode, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from defusedxml import ElementTree as SafeET

from news_agent.config import HttpConfig, SourceConfig
from news_agent.models import RawArticle
from news_agent.security import UnsafeUrlError, safe_fetch
from news_agent.source_rules import host_of

logger = logging.getLogger("news_agent.collector")

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

_PRESS_RELEASE_MARKERS: tuple[str, ...] = (
    "pr newswire",
    "prnewswire",
    "business wire",
    "businesswire",
    "globenewswire",
    "globe newswire",
    "accesswire",
    "(reuters) -",
    "(ap) —",
    "(ap) -",
    "associated press",
    "afp)",
)


def strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = _TAG_RE.sub(" ", unescape(raw))
    return _WS_RE.sub(" ", text).strip()


def make_article_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def parse_datetime_any(value: str | None) -> datetime | None:
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    # Try ISO 8601 first (Atom, arXiv, HN).
    try:
        iso = cleaned.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    # Try RFC 2822 (RSS).
    try:
        dt = parsedate_to_datetime(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def detect_press_release(title: str, snippet: str, url: str) -> tuple[bool, str]:
    """Detect syndicated press releases or wire-service stories for single-source collapsing."""
    haystack = f"{title} {snippet} {url}".lower()
    for marker in _PRESS_RELEASE_MARKERS:
        if marker in haystack:
            # Signature ties reprints of the same release together using normalized title words.
            words = re.findall(r"[a-z0-9]+", title.lower())
            sig = "pr:" + " ".join(words[:10])
            return True, sig
    return False, ""


class RobotsCache:
    """Fetches and caches robots.txt via SSRF-safe HTTP."""

    def __init__(self, http_config: HttpConfig, *, client: httpx.Client | None = None):
        self.http_config = http_config
        self.client = client
        self._parsers: dict[str, RobotFileParser | None] = {}

    def allowed(self, url: str) -> bool:
        if not self.http_config.respect_robots_txt:
            return True
        parsed = urlparse(url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._parsers:
            robots_url = f"{origin}/robots.txt"
            parser = RobotFileParser()
            try:
                resp = safe_fetch(
                    robots_url,
                    self.http_config,
                    client=self.client,
                    accept="text/plain,*/*",
                    max_bytes=256 * 1024,
                )
                if resp.status_code == 200:
                    parser.parse(resp.text.splitlines())
                    self._parsers[origin] = parser
                else:
                    # 404/403/5xx on robots.txt -> do not block unless explicitly disallowed.
                    self._parsers[origin] = None
            except (UnsafeUrlError, httpx.HTTPError, OSError):
                self._parsers[origin] = None

        cached = self._parsers[origin]
        if cached is None:
            return True
        return cached.can_fetch(self.http_config.user_agent, url)


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: Any, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if _local_name(child.tag) in wanted and child.text:
            return child.text.strip()
    return ""


def _atom_link(elem: Any) -> str:
    fallback = ""
    for child in elem:
        if _local_name(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            rel = (child.attrib.get("rel") or "alternate").lower()
            if href and rel == "alternate":
                return href
            if href and not fallback:
                fallback = href
            if child.text and child.text.strip() and not fallback:
                fallback = child.text.strip()
    return fallback


def parse_feed_xml(
    xml_bytes: bytes,
    source: SourceConfig,
    *,
    since_dt: datetime,
) -> list[RawArticle]:
    """Parse RSS 2.0, RSS 1.0/RDF, or Atom XML safely using defusedxml."""
    root = SafeET.fromstring(xml_bytes)
    root_name = _local_name(root.tag)
    items: list[RawArticle] = []

    if root_name == "feed":
        entries = [el for el in root if _local_name(el.tag) == "entry"]
        for entry in entries[: source.max_items]:
            title = strip_html(_child_text(entry, "title"))
            link = _atom_link(entry)
            if not title or not link:
                continue
            pub_raw = _child_text(entry, "published", "updated")
            pub_dt = parse_datetime_any(pub_raw)
            if pub_dt and pub_dt < since_dt:
                continue
            snippet = strip_html(_child_text(entry, "summary", "content"))[:1500]
            if not _passes_keyword_filter(title, snippet, source.ai_filter_keywords):
                continue
            author = ""
            for child in entry:
                if _local_name(child.tag) == "author":
                    author = _child_text(child, "name")
                    if author:
                        break
            is_pr, wire_sig = detect_press_release(title, snippet, link)
            items.append(
                RawArticle(
                    article_id=make_article_id(link),
                    url=link,
                    normalized_url=link,
                    title=title,
                    snippet=snippet,
                    source_name=source.name,
                    source_type=source.type,
                    keyword_matched=bool(source.ai_filter_keywords),
                    primary_domain=source.primary_domain or (urlparse(link).hostname or ""),
                    published_at=pub_dt,
                    author=author,
                    is_press_release=is_pr,
                    wire_signature=wire_sig,
                )
            )
    else:
        # RSS 2.0 (channel/item) or RSS 1.0/RDF (item)
        item_elems = [el for el in root.iter() if _local_name(el.tag) == "item"]
        for item in item_elems[: source.max_items]:
            title = strip_html(_child_text(item, "title"))
            link = _child_text(item, "link") or _atom_link(item)
            if not title or not link:
                continue
            pub_raw = _child_text(item, "pubdate", "date", "published", "updated")
            pub_dt = parse_datetime_any(pub_raw)
            if pub_dt and pub_dt < since_dt:
                continue
            snippet = strip_html(_child_text(item, "description", "encoded", "summary"))[:1500]
            if not _passes_keyword_filter(title, snippet, source.ai_filter_keywords):
                continue
            author = strip_html(_child_text(item, "creator", "author"))
            is_pr, wire_sig = detect_press_release(title, snippet, link)
            items.append(
                RawArticle(
                    article_id=make_article_id(link),
                    url=link,
                    normalized_url=link,
                    title=title,
                    snippet=snippet,
                    source_name=source.name,
                    source_type=source.type,
                    keyword_matched=bool(source.ai_filter_keywords),
                    primary_domain=source.primary_domain or (urlparse(link).hostname or ""),
                    published_at=pub_dt,
                    author=author,
                    is_press_release=is_pr,
                    wire_signature=wire_sig,
                )
            )
    return items


def _passes_keyword_filter(title: str, snippet: str, keywords: list[str]) -> bool:
    if not keywords:
        return True
    hay = f"{title} {snippet}".lower()
    # Whole words only: "ai" must not match "available". A plural "s" and version digits are fine.
    return any(re.search(rf"(?<![a-z0-9]){re.escape(kw.lower())}s?(?![a-z])", hay) for kw in keywords)


def _fetch_hn_algolia(
    source: SourceConfig,
    http_config: HttpConfig,
    *,
    since_dt: datetime,
    default_min_points: int,
    client: httpx.Client,
) -> list[RawArticle]:
    min_points = source.min_points if source.min_points is not None else default_min_points
    since_ts = int(since_dt.timestamp())
    query_url = (
        f"{source.url.rstrip('?')}"
        f"?tags=story&numericFilters=created_at_i>{since_ts},points>{min_points}"
        f"&hitsPerPage={min(source.max_items, 100)}"
    )
    resp = safe_fetch(query_url, http_config, client=client, accept="application/json")
    if resp.status_code != 200:
        raise RuntimeError(f"HN API returned HTTP {resp.status_code}")
    data = resp.json() if hasattr(resp, "json") else _parse_json_bytes(resp.content)
    hits = data.get("hits", []) if isinstance(data, dict) else []
    articles: list[RawArticle] = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        title = strip_html(hit.get("title") or "")
        url = (hit.get("url") or "").strip()
        if not url and hit.get("objectID"):
            url = f"https://news.ycombinator.com/item?id={hit['objectID']}"
        if not title or not url:
            continue
        if not url.startswith(("http://", "https://")):
            continue
        snippet = strip_html(hit.get("story_text") or "")[:1000]
        if not _passes_keyword_filter(title, snippet, source.ai_filter_keywords):
            continue
        pub_dt = parse_datetime_any(hit.get("created_at"))
        if pub_dt and pub_dt < since_dt:
            continue
        points = int(hit.get("points") or 0)
        is_pr, wire_sig = detect_press_release(title, snippet, url)
        articles.append(
            RawArticle(
                article_id=make_article_id(url),
                url=url,
                normalized_url=url,
                title=title,
                snippet=snippet or f"Hacker News discussion ({points} points)",
                # The linked site is the source. Hacker News only pointed to it.
                source_name=f"{host_of(url)} (via Hacker News)",
                source_type=source.type,
                primary_domain=host_of(url),
                keyword_matched=True,
                published_at=pub_dt,
                author=str(hit.get("author") or ""),
                extra_points=points,
                is_press_release=is_pr,
                wire_signature=wire_sig,
            )
        )
    return articles


def _parse_json_bytes(content: bytes) -> Any:
    import json

    return json.loads(content.decode("utf-8", errors="replace"))


def collect_from_sources(
    sources: list[SourceConfig],
    http_config: HttpConfig,
    *,
    since_dt: datetime | None = None,
    default_min_hn_points: int = 100,
    client: httpx.Client | None = None,
    pool: list[RawArticle] | None = None,
    pool_since: datetime | None = None,
) -> tuple[list[RawArticle], int, list[str]]:
    """Collect from all enabled sources. One failing source never stops the run.

    `pool` receives older and general news too. It is used only to find second sources.
    """
    cutoff = since_dt or (datetime.now(timezone.utc) - timedelta(hours=24))
    all_articles: list[RawArticle] = []
    errors: list[str] = []
    sources_checked = 0

    owns_client = client is None
    if owns_client:
        client = httpx.Client(
            verify=True,
            follow_redirects=False,
            timeout=httpx.Timeout(http_config.timeout_seconds),
        )
    assert client is not None
    robots = RobotsCache(http_config, client=client)

    try:
        for source in sources:
            if not source.enabled:
                continue
            sources_checked += 1
            try:
                if source.kind == "hn_algolia":
                    found = _fetch_hn_algolia(
                        source,
                        http_config,
                        since_dt=cutoff,
                        default_min_points=default_min_hn_points,
                        client=client,
                    )
                else:
                    if not robots.allowed(source.url):
                        msg = f"Source '{source.name}' skipped due to robots.txt"
                        logger.info(msg)
                        errors.append(msg)
                        continue
                    resp = safe_fetch(
                        source.url,
                        http_config,
                        client=client,
                        accept="application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
                    )
                    if resp.status_code != 200:
                        msg = f"Source '{source.name}' returned HTTP {resp.status_code}"
                        logger.warning(msg)
                        errors.append(msg)
                        continue
                    if pool is not None and source.type in ("news", "official"):
                        wide = source.model_copy(update={"ai_filter_keywords": [], "max_items": 200})
                        pool.extend(parse_feed_xml(resp.content, wide, since_dt=pool_since or cutoff))
                    if source.corroborate_only:
                        continue
                    found = parse_feed_xml(resp.content, source, since_dt=cutoff)

                logger.info("Collected %d items from %s (%s)", len(found), source.name, source.type)
                all_articles.extend(found)
            except Exception as exc:
                msg = f"Source '{source.name}' failed: {type(exc).__name__}: {exc}"
                logger.warning(msg)
                errors.append(msg)
    finally:
        if owns_client:
            client.close()

    return all_articles, sources_checked, errors


def build_gdelt_search_url(query: str, *, days: int = 3, max_records: int = 25) -> str:
    """GDELT DOC 2.0 article search (Step 5). Free, needs no key, returns real publisher URLs."""
    params = {
        "query": f"{query} sourcelang:english",
        "mode": "artlist",
        "format": "json",
        "timespan": f"{days}d",
        "maxrecords": str(max_records),
        "sort": "hybridrel",
    }
    return f"https://api.gdeltproject.org/api/v2/doc/doc?{urlencode(params)}"


def parse_gdelt_date(value: str | None) -> datetime | None:
    try:
        return datetime.strptime(value or "", "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
