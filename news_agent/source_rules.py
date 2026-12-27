"""Who is speaking? Classify an article by its real URL, never by the feed that found it."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

from news_agent.models import RawArticle

SourceClass = Literal["company", "research", "community", "news"]

# One entry per company, so that two sites of the same company count as ONE source.
COMPANY_DOMAINS: dict[str, tuple[str, ...]] = {
    "openai": ("openai.com",),
    "anthropic": ("anthropic.com", "claude.com"),
    "google": (
        "blog.google", "deepmind.google", "deepmind.com", "research.google", "ai.google",
        "ai.google.dev", "cloud.google.com", "googleblog.com",
    ),
    "meta": ("ai.meta.com", "about.fb.com", "engineering.fb.com", "research.facebook.com"),
    "microsoft": ("microsoft.com",),
    "nvidia": ("nvidia.com",),
    "mistral": ("mistral.ai",),
    "deepseek": ("deepseek.com",),
    "qwen": ("qwenlm.github.io", "qwen.ai"),
    "xai": ("x.ai",),
    "amazon": ("aboutamazon.com", "aws.amazon.com", "amazon.science"),
    "apple": ("apple.com",),
}

# Anyone can publish here, so a page on these sites proves nothing by itself.
RESEARCH_DOMAINS = (
    "arxiv.org", "github.com", "gitlab.com", "huggingface.co", "openreview.net",
    "biorxiv.org", "medrxiv.org", "ssrn.com",
)

HN_DOMAIN = "news.ycombinator.com"


def host_of(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def _matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def company_of(host: str) -> str | None:
    for company, domains in COMPANY_DOMAINS.items():
        if any(_matches(host, d) for d in domains):
            return company
    return None


def is_trusted_domain(host: str, trusted: list[str]) -> bool:
    return any(_matches(host, d.lower()) for d in trusted)


def classify_source(article: RawArticle) -> SourceClass:
    host = host_of(article.normalized_url or article.url)
    if company_of(host) or article.source_type == "official":
        return "company"
    if article.source_type == "research" or any(_matches(host, d) for d in RESEARCH_DOMAINS):
        return "research"
    if host == HN_DOMAIN:
        return "community"
    return "news"
