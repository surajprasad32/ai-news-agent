"""Step 6: Per-story summaries with Flash-Lite and deterministic exact-quote verification."""

from __future__ import annotations

import logging
import re
from typing import Any

from news_agent.config import PipelineConfig
from news_agent.models import (
    CitedSentence,
    ExtractedClaim,
    StoryCluster,
    StorySummaryLLM,
    StorySummaryResult,
    VerifiedClaim,
)
from news_agent.security import UNTRUSTED_SYSTEM_NOTICE, frame_untrusted_text

logger = logging.getLogger("news_agent.summarizer")

_QUOTE_MAP = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)
_WS_RE = re.compile(r"\s+")


def normalize_for_quote_check(text: str) -> str:
    """Normalize quote marks, dashes, and whitespace for exact substring quote verification."""
    if not text:
        return ""
    translated = text.translate(_QUOTE_MAP)
    collapsed = _WS_RE.sub(" ", translated).strip()
    return collapsed.lower()


def verify_quote_in_text(quote: str, source_text: str) -> bool:
    """Return True iff the normalized quote appears verbatim in the normalized article text."""
    norm_quote = normalize_for_quote_check(quote).strip('"\' ')
    if len(norm_quote) < 10:
        return False
    norm_source = normalize_for_quote_check(source_text)
    return norm_quote in norm_source


def numbers_in(text: str) -> set[str]:
    return {m.replace(",", "").rstrip(".") for m in re.findall(r"\d[\d,]*(?:\.\d+)?", text or "")}


def keep_cited_sentences(
    sentences: list[CitedSentence], valid_ids: set[int], allowed_numbers: set[str]
) -> tuple[list[str], list[str]]:
    """Keep a sentence only if it cites verified claims and contains no number missing from the article."""
    kept: list[str] = []
    dropped: list[str] = []
    for sent in sentences:
        text = sent.text.strip()
        if not text:
            continue
        cites_only_verified = bool(sent.claim_ids) and set(sent.claim_ids) <= valid_ids
        if cites_only_verified and numbers_in(text) <= allowed_numbers:
            kept.append(text)
        else:
            dropped.append(text)
    return kept, dropped


def summarize_story(
    story: StoryCluster,
    client: Any,
    pipeline_cfg: PipelineConfig,
    *,
    report_language: str = "English",
) -> StorySummaryResult:
    """Summarize one story using only supplied text and verify every claim quote in code."""
    lead = story.lead_article
    article_text = lead.full_text or lead.snippet or ""
    if not article_text.strip():
        return StorySummaryResult(
            story_id=story.story_id,
            summary=f"Insufficient article text available for: {story.canonical_title}",
            partial_text=True,
            failed=True,
            error="empty_article_text",
        )

    framed = frame_untrusted_text(
        f"article_{story.story_id}",
        f"HEADLINE: {lead.title}\nSOURCE: {lead.source_name}\nTEXT:\n{article_text}",
        max_chars=pipeline_cfg.max_article_chars_for_llm,
    )
    prompt = (
        f"Write the output in {report_language}.\n"
        "Use ONLY the text inside <UNTRUSTED_DATA>. Do NOT use any outside knowledge or assumptions.\n"
        "Return JSON with:\n"
        "- claims: list of key factual claims, each with a unique id (1, 2, 3...). Each claim MUST include "
        "supporting_quote copied WORD-FOR-WORD (verbatim) from the article text.\n"
        "- summary_sentences: 3 to 5 concise, factual sentences. Each one lists in claim_ids the claims it is "
        "based on and says nothing beyond those claims. Sentences without claim_ids are deleted.\n"
        "- why_it_matters: 1 to 2 sentences in the same form, also based on claim_ids. Leave the list empty "
        "if the text does not say.\n"
        "- what_is_unknown: what key facts are missing, unverified, or not disclosed in the text.\n\n"
        f"{framed}"
    )
    system_instruction = (
        f"{UNTRUSTED_SYSTEM_NOTICE}\n"
        "You are a strict fact-checking journalist. Never invent facts, numbers, or quotes."
    )

    try:
        llm_out: StorySummaryLLM = client.generate_structured(
            role="summary",
            prompt=prompt,
            response_model=StorySummaryLLM,
            system_instruction=system_instruction,
        )
    except Exception as exc:
        logger.warning("Summary failed for story %s: %s: %s", story.story_id, type(exc).__name__, exc)
        return StorySummaryResult(
            story_id=story.story_id,
            summary=f"Summary unavailable (model error). Original headline: {story.canonical_title}",
            partial_text=lead.partial_text,
            failed=True,
            error=f"{type(exc).__name__}: {exc}",
        )

    # Code check: every quote must appear verbatim in the article, and no number may be new.
    check_corpus = f"{lead.title}\n{article_text}"
    article_numbers = numbers_in(check_corpus)
    verified: list[VerifiedClaim] = []
    dropped: list[ExtractedClaim] = []
    valid_ids: set[int] = set()
    all_ids = [c.id for c in llm_out.claims]
    for item in llm_out.claims:
        if verify_quote_in_text(item.supporting_quote, check_corpus) and numbers_in(item.claim) <= article_numbers:
            verified.append(VerifiedClaim(claim=item.claim, supporting_quote=item.supporting_quote, verified=True))
            if all_ids.count(item.id) == 1:
                valid_ids.add(item.id)
        else:
            dropped.append(item)
            logger.warning("Dropped unverified claim for story %s: %r", story.story_id, item.claim[:120])

    summary_sentences, bad_summary = keep_cited_sentences(llm_out.summary_sentences, valid_ids, article_numbers)
    why_sentences, bad_why = keep_cited_sentences(llm_out.why_it_matters, valid_ids, article_numbers)
    for text in (*bad_summary, *bad_why):
        logger.warning("Dropped sentence without verified support for story %s: %r", story.story_id, text[:120])

    # If no sentence survived, show the verified claims themselves instead of guessing.
    if not summary_sentences:
        summary_sentences = [c.claim for c in verified[:5]]

    return StorySummaryResult(
        story_id=story.story_id,
        summary=" ".join(summary_sentences) or f"No statement could be verified. Original headline: {story.canonical_title}",
        summary_sentences=summary_sentences,
        claims=verified,
        dropped_claims=dropped,
        dropped_sentences=[*bad_summary, *bad_why],
        why_it_matters=" ".join(why_sentences),
        why_sentences=why_sentences,
        what_is_unknown=llm_out.what_is_unknown.strip(),
        partial_text=lead.partial_text,
        failed=False,
    )


def summarize_stories(
    stories: list[StoryCluster],
    client: Any,
    pipeline_cfg: PipelineConfig,
    *,
    report_language: str = "English",
) -> dict[str, StorySummaryResult]:
    results: dict[str, StorySummaryResult] = {}
    for story in stories:
        results[story.story_id] = summarize_story(
            story, client, pipeline_cfg, report_language=report_language
        )
    return results
