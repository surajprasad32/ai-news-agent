"""Step 2: URL normalization, exact dedup, seen-story filtering, clustering, and reprint collapsing."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from news_agent.models import RawArticle, StoryCluster
from news_agent.source_rules import HN_DOMAIN, classify_source, company_of, host_of

_TRACKING_PARAM_PREFIXES = ("utm_", "mc_", "pk_", "ga_", "vero_")
_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "ref",
    "ref_src",
    "source",
    "feature",
    "igshid",
    "s",
    "si",
    "mkt_tok",
    "ocid",
    "ncid",
}

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "is", "it", "its", "new", "of", "on", "or", "says", "that", "the", "this",
    "to", "was", "were", "will", "with", "about", "after", "over", "into", "more",
    "than", "how", "what", "why", "who", "when", "where", "your", "our", "their",
    "out", "now", "just", "all", "can", "could", "would", "may", "might", "also",
    "up", "down", "first", "report", "reports", "announces", "announced", "launches",
    "launched", "releases", "released", "ai", "artificial", "intelligence",
}

# Names and words that appear in countless unrelated AI headlines. Sharing only these proves nothing.
_COMMON_AI_WORDS = {
    "openai", "chatgpt", "gpt", "anthropic", "claude", "google", "gemini", "deepmind", "meta", "llama",
    "microsoft", "copilot", "nvidia", "amazon", "apple", "samsung", "mistral", "deepseek", "qwen", "alibaba",
    "xai", "grok", "musk", "altman", "hugging", "face", "tesla", "perplexity",
    "model", "models", "agent", "agents", "llm", "llms", "language", "large", "machine", "learning", "data",
    "tool", "tools", "startup", "company", "companies", "tech", "users", "app", "chatbot", "chatbots",
    "open", "source", "research", "researchers", "study", "million", "billion", "year", "years", "day",
    "today", "week", "get", "gets", "make", "makes", "use", "using", "world", "big", "best", "top",
}

# What happened. Two headlines about different kinds of events are different stories.
_EVENT_WORDS: dict[str, tuple[str, ...]] = {
    "launch": ("launch", "releas", "introduc", "unveil", "announc", "debut", "roll", "ship", "hands-on", "adds", "open-sourc"),
    "legal": ("sue", "sues", "sued", "suing", "lawsuit", "court", "judge", "copyright", "settle"),
    "outage": ("outage", "crash", "offline", "goes down"),
    "funding": ("raise", "raising", "funding", "valuation", "series a", "series b", "series c", "invest"),
    "deal": ("acqui", "buys", "merger", "takeover", "partner"),
    "security": ("breach", "hack", "leak", "vulnerab", "exploit"),
    "people": ("resign", "hires", "layoff", "lays off", "fires", "fired", "steps down", "joins"),
    "policy": ("ban", "bans", "banned", "regulat", "bill", "law", "executive order"),
}
_EXACT_EVENT_WORDS = {"sue", "sues", "sued", "ban", "bans", "law", "bill", "roll", "ship", "adds"}

_WORD_RE = re.compile(r"[a-z0-9]+")
_SOURCE_TYPE_PRIORITY = {"official": 4, "research": 3, "news": 2, "community": 1}


def normalize_url(url: str) -> str:
    """Canonicalize an http/https URL by stripping fragments, www., and tracking params."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return url.strip()
    netloc = (parsed.hostname or "").lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    if parsed.port and not ((scheme == "http" and parsed.port == 80) or (scheme == "https" and parsed.port == 443)):
        netloc = f"{netloc}:{parsed.port}"
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
        and not any(k.lower().startswith(p) for p in _TRACKING_PARAM_PREFIXES)
    ]
    filtered_params.sort()
    query = urlencode(filtered_params)
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_title_tokens(title: str) -> set[str]:
    return {w for w in _WORD_RE.findall(title.lower()) if w not in _STOPWORDS and len(w) > 1}


def title_similarity(a: str, b: str) -> float:
    """Combined token Jaccard and sequence similarity for robust title matching."""
    if not a or not b:
        return 0.0
    tok_a = normalize_title_tokens(a)
    tok_b = normalize_title_tokens(b)
    jaccard = (len(tok_a & tok_b) / len(tok_a | tok_b)) if (tok_a and tok_b) else 0.0
    seq = SequenceMatcher(None, a.lower(), b.lower()).ratio()
    return 0.65 * jaccard + 0.35 * seq


def _events(title: str) -> set[str]:
    low = title.lower()
    found = set()
    for event, stems in _EVENT_WORDS.items():
        for stem in stems:
            end = r"(?:s|ed|ing|ped|ping|out)?(?![a-z])" if stem in _EXACT_EVENT_WORDS else ""
            if re.search(rf"(?<![a-z]){re.escape(stem)}{end}", low):
                found.add(event)
                break
    return found


def _versions(title: str) -> set[str]:
    """Product versions such as gpt-5, gemini 3.8 or llama4."""
    low = title.lower()
    return {
        re.sub(r"[-_\s]", "", m) for m in re.findall(r"(?<![a-z0-9])[a-z]{1,10}[-_\s]?\d+(?:\.\d+)*(?![a-z0-9])", low)
    }


def titles_same_event(a: str, b: str, *, title_threshold: float) -> bool:
    """True only with clear evidence. When unsure, the stories stay separate."""
    if a.strip().lower() == b.strip().lower():
        return True
    ver_a, ver_b = _versions(a), _versions(b)
    if ver_a and ver_b and not (ver_a & ver_b):
        return False
    ev_a, ev_b = _events(a), _events(b)
    if ev_a and ev_b and not (ev_a & ev_b):
        return False
    specific = {t for t in normalize_title_tokens(a) & normalize_title_tokens(b) if t not in _COMMON_AI_WORDS and not t.isdigit()}
    sim = title_similarity(a, b)
    if specific and sim >= title_threshold:
        return True
    if ev_a & ev_b:
        return bool(ver_a & ver_b) or (len(specific) >= 2 and sim >= title_threshold * 0.6)
    return False


def text_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.lower()[:1200], b.lower()[:1200]).ratio()


def content_hash_for_cluster(articles: list[RawArticle]) -> str:
    payload = "|".join(sorted(a.normalized_url for a in articles))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def story_id_for_article(article: RawArticle) -> str:
    return hashlib.sha256(article.normalized_url.encode("utf-8")).hexdigest()[:12]


def _independent_source_key(article: RawArticle, group_articles: list[RawArticle], reprint_threshold: float) -> str:
    """Return a canonical independence key so reprints/press releases count as ONE source."""
    if article.is_press_release and article.wire_signature:
        return article.wire_signature

    # Check if this article's title/snippet is a near-identical reprint of an earlier one in the group.
    for other in group_articles:
        if other is article:
            break
        sim_title = SequenceMatcher(None, article.title.lower(), other.title.lower()).ratio()
        sim_snip = text_similarity(article.snippet, other.snippet) if (article.snippet and other.snippet) else 0.0
        if sim_title >= reprint_threshold or (len(article.snippet) >= 80 and sim_snip >= reprint_threshold):
            # Collapse to the first article's domain/signature.
            return _domain_key(other)
    return _domain_key(article)


def _domain_key(article: RawArticle) -> str:
    company = company_of(host_of(article.normalized_url or article.url))
    if company:
        return f"company:{company}"
    if article.primary_domain:
        d = article.primary_domain.lower()
        return d[4:] if d.startswith("www.") else d
    host = (urlparse(article.normalized_url).hostname or article.source_name).lower()
    return host[4:] if host.startswith("www.") else host


def count_independent_sources(
    articles: list[RawArticle],
    *,
    reprint_threshold: float = 0.85,
) -> tuple[int, list[str]]:
    """Count independent sources, collapsing press releases and near-identical reprints."""
    ordered = sorted(
        articles,
        key=lambda a: (
            -_SOURCE_TYPE_PRIORITY.get(a.source_type, 0),
            a.published_at or datetime.max.replace(tzinfo=timezone.utc),
            a.normalized_url,
        ),
    )
    keys_seen: set[str] = set()
    names: list[str] = []
    for art in ordered:
        if len(ordered) > 1 and host_of(art.normalized_url) == HN_DOMAIN:
            continue  # A discussion thread is not an independent source.
        key = _independent_source_key(art, ordered, reprint_threshold)
        if key not in keys_seen:
            keys_seen.add(key)
            names.append(art.source_name)
    return len(keys_seen), names


def independence_keys(articles: list[RawArticle], *, reprint_threshold: float = 0.85) -> list[str]:
    """One key per article, in the given order. Equal keys mean 'not independent of each other'."""
    return [_independent_source_key(a, articles, reprint_threshold) for a in articles]


def _within_date_window(a: datetime | None, b: datetime | None, max_hours: int = 48) -> bool:
    if a is None or b is None:
        return True
    diff = abs((a - b).total_seconds())
    return diff <= max_hours * 3600


def _articles_same_event(
    art: RawArticle,
    cluster_articles: list[RawArticle],
    *,
    title_threshold: float,
) -> bool:
    """Compare with the lead article only, so that chains of loosely related stories cannot form."""
    lead = _pick_lead_article(cluster_articles)
    if not _within_date_window(art.published_at, lead.published_at, max_hours=48):
        return False
    if art.is_press_release and lead.is_press_release and art.wire_signature == lead.wire_signature:
        return True
    # Papers and repositories are separate works, however similar their titles sound.
    if classify_source(art) == "research" and classify_source(lead) == "research":
        return art.title.strip().lower() == lead.title.strip().lower()
    return titles_same_event(art.title, lead.title, title_threshold=title_threshold)


def _pick_lead_article(articles: list[RawArticle]) -> RawArticle:
    return sorted(
        articles,
        key=lambda a: (
            -_SOURCE_TYPE_PRIORITY.get(a.source_type, 0),
            -(len(a.snippet)),
            a.published_at or datetime.min.replace(tzinfo=timezone.utc),
        ),
    )[0]


def deduplicate_and_cluster(
    articles: list[RawArticle],
    *,
    seen_stories: list[dict[str, Any]] | None = None,
    title_similarity_threshold: float = 0.62,
    cluster_similarity_threshold: float = 0.42,
    reprint_similarity_threshold: float = 0.85,
) -> tuple[list[StoryCluster], int]:
    """Normalize URLs, drop exact duplicates, skip previously reported stories, and cluster events."""
    seen_urls: set[str] = set()
    unique_articles: list[RawArticle] = []
    exact_dups_dropped = 0

    for art in articles:
        norm = normalize_url(art.url)
        if not norm:
            exact_dups_dropped += 1
            continue
        if norm in seen_urls:
            exact_dups_dropped += 1
            continue
        seen_urls.add(norm)
        unique_articles.append(art.model_copy(update={"normalized_url": norm}))

    # Cluster remaining articles into event groups.
    raw_clusters: list[list[RawArticle]] = []
    for art in unique_articles:
        matched_idx: int | None = None
        for idx, group in enumerate(raw_clusters):
            if _articles_same_event(
                art,
                group,
                title_threshold=cluster_similarity_threshold,
            ):
                matched_idx = idx
                break
        if matched_idx is not None:
            raw_clusters[matched_idx].append(art)
        else:
            raw_clusters.append([art])

    seen_by_url = {row["normalized_url"]: row for row in (seen_stories or [])}
    # Old headlines are compared by URL only. Comparing titles is slow and only useful for recent ones.
    seen_rows = (seen_stories or [])[-700:]

    clusters: list[StoryCluster] = []
    skipped_seen = 0

    for group in raw_clusters:
        lead = _pick_lead_article(group)
        indep_count, indep_names = count_independent_sources(
            group, reprint_threshold=reprint_similarity_threshold
        )
        has_official = any(classify_source(a) == "company" for a in group)
        has_primary = has_official or any(classify_source(a) == "research" for a in group)
        primary_url = ""
        for a in group:
            if classify_source(a) in ("company", "research"):
                primary_url = a.normalized_url
                break
        pub_dates = [a.published_at for a in group if a.published_at is not None]
        latest_pub = max(pub_dates) if pub_dates else None

        # Skip if previously reported with no meaningful update.
        matched_seen = None
        for a in group:
            if a.normalized_url in seen_by_url:
                matched_seen = seen_by_url[a.normalized_url]
                break
        if matched_seen is None:
            for row in seen_rows:
                old_title = row.get("canonical_title", "")
                if (
                    classify_source(lead) != "research"
                    and title_similarity(lead.title, old_title) >= title_similarity_threshold
                    and titles_same_event(lead.title, old_title, title_threshold=title_similarity_threshold)
                ):
                    matched_seen = row
                    break

        update_note = ""
        if matched_seen is not None:
            prev_sources = int(matched_seen.get("source_count") or 1)
            new_hash = content_hash_for_cluster(group)
            prev_hash = str(matched_seen.get("content_hash") or "")
            # Only re-report if there's a real update: substantially more coverage or new official source.
            if indep_count >= prev_sources + 2 or (has_official and new_hash != prev_hash and indep_count > prev_sources):
                update_note = f"Updated: coverage grew from {prev_sources} to {indep_count} sources."
            else:
                skipped_seen += 1
                continue

        cluster_id = matched_seen["story_id"] if matched_seen else story_id_for_article(lead)
        clusters.append(
            StoryCluster(
                story_id=str(cluster_id),
                canonical_title=lead.title,
                lead_article=lead,
                articles=group,
                independent_source_count=indep_count,
                independent_source_names=indep_names,
                has_official_source=has_official,
                has_primary_source=has_primary,
                primary_source_url=primary_url,
                latest_published_at=latest_pub,
                update_note=update_note,
            )
        )

    # Sort deterministically for clean dry-run output.
    clusters.sort(
        key=lambda c: (
            -c.independent_source_count,
            -int(c.has_official_source),
            -(c.latest_published_at.timestamp() if c.latest_published_at else 0.0),
        )
    )
    return clusters, exact_dups_dropped + skipped_seen


def source_type_breakdown(clusters: list[StoryCluster]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for c in clusters:
        counter[c.lead_article.source_type] += 1
    return dict(counter)
