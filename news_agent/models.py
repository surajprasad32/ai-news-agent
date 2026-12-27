"""Pydantic data models for pipeline records and strictly validated LLM outputs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SourceType = Literal["official", "research", "news", "community"]
StoryStatus = Literal["CONFIRMED", "COMPANY CLAIM", "RESEARCH CLAIM", "NOT CONFIRMED YET", "DISPUTED", "UNCHECKED"]


class RawArticle(BaseModel):
    article_id: str
    url: str
    normalized_url: str
    title: str
    snippet: str = ""
    source_name: str
    source_type: SourceType
    primary_domain: str = ""
    published_at: datetime | None = None
    author: str = ""
    is_press_release: bool = False
    wire_signature: str = ""
    extra_points: int | None = None
    full_text: str = ""
    partial_text: bool = True
    # Kept only because of a keyword match, so it must still pass the junk filter.
    keyword_matched: bool = False
    # Found by the corroboration search, not by a feed the user chose.
    via_search: bool = False


class StoryCluster(BaseModel):
    story_id: str
    canonical_title: str
    lead_article: RawArticle
    articles: list[RawArticle] = Field(default_factory=list)
    independent_source_count: int = 1
    independent_source_names: list[str] = Field(default_factory=list)
    has_official_source: bool = False
    has_primary_source: bool = False
    primary_source_url: str = ""
    latest_published_at: datetime | None = None
    update_note: str = ""
    # Step 3 filter results
    filter_bypassed: bool = False
    bypass_reason: str = ""
    junk_probability: float | None = None
    clickbait_probability: float | None = None
    is_clickbait: bool = False
    importance_score: float = 0.0
    filter_rejected: bool = False
    restored_by_second_look: bool = False
    # Step 4 ranking
    rank_score: float = 0.0
    # Step 5 enrichment
    corroborating_sources: list[RawArticle] = Field(default_factory=list)


# --- Step 3: Second look output schema ---
class SecondLookResponse(BaseModel):
    restore_story_ids: list[str] = Field(default_factory=list)


# --- Step 6: Summary output schema ---
class ExtractedClaim(BaseModel):
    id: int = 0
    claim: str
    supporting_quote: str


class CitedSentence(BaseModel):
    """A sentence that is allowed in the report only if it cites verified claims."""

    text: str
    claim_ids: list[int] = Field(default_factory=list)


class StorySummaryLLM(BaseModel):
    claims: list[ExtractedClaim] = Field(default_factory=list)
    summary_sentences: list[CitedSentence] = Field(default_factory=list)
    why_it_matters: list[CitedSentence] = Field(default_factory=list)
    what_is_unknown: str = ""


class VerifiedClaim(BaseModel):
    claim: str
    supporting_quote: str
    verified: bool = True


class StorySummaryResult(BaseModel):
    story_id: str
    summary: str
    summary_sentences: list[str] = Field(default_factory=list)
    claims: list[VerifiedClaim] = Field(default_factory=list)
    dropped_claims: list[ExtractedClaim] = Field(default_factory=list)
    dropped_sentences: list[str] = Field(default_factory=list)
    why_it_matters: str = ""
    why_sentences: list[str] = Field(default_factory=list)
    what_is_unknown: str = ""
    partial_text: bool = True
    failed: bool = False
    error: str = ""


# --- Step 7: Cross-check output schema ---
class ClaimCheckItem(BaseModel):
    claim: str
    verdict: Literal["supported", "conflicting", "single_source", "unsupported"]
    supporting_sources: list[str] = Field(default_factory=list)
    note: str = ""


class SourceDifference(BaseModel):
    field: str = ""
    details: str = ""


class StoryCrossCheckLLM(BaseModel):
    story_id: str
    headline_accurate: bool = True
    headline_issue: str = ""
    corrected_headline: str = ""
    claim_checks: list[ClaimCheckItem] = Field(default_factory=list)
    unsupported_sentence_numbers: list[int] = Field(default_factory=list)
    main_claim_conflict: bool = False
    conflict_summary: str = ""
    differences: list[SourceDifference] = Field(default_factory=list)


class CrossCheckBatchLLM(BaseModel):
    results: list[StoryCrossCheckLLM] = Field(default_factory=list)


class CheckedStory(BaseModel):
    story_id: str
    original_headline: str
    headline: str
    headline_corrected: bool = False
    status: StoryStatus = "NOT CONFIRMED YET"
    status_reason: str = ""
    summary: str = ""
    why_it_matters: str = ""
    what_is_unknown: str = ""
    claims: list[VerifiedClaim] = Field(default_factory=list)
    claim_checks: list[ClaimCheckItem] = Field(default_factory=list)
    conflict_summary: str = ""
    differences: list[SourceDifference] = Field(default_factory=list)
    independent_source_count: int = 1
    source_urls: list[dict[str, str]] = Field(default_factory=list)
    is_clickbait: bool = False
    partial_text: bool = True
    crosscheck_ran: bool = False
    importance_score: float = 0.0
    rank_score: float = 0.0


# --- Step 8: Final report output schema ---
class ReportStoryEntry(BaseModel):
    story_id: str
    headline: str
    status: StoryStatus
    summary: str
    why_it_matters: str
    what_is_unknown: str
    conflict_details: str = ""


class FinalReportLLM(BaseModel):
    top_story_ids: list[str] = Field(default_factory=list)
    # Always overwritten in code from top_story_ids, so a label here can never be wrong.
    top_three_one_liners: list[str] = Field(default_factory=list)
    main_stories: list[ReportStoryEntry] = Field(default_factory=list)
    unconfirmed_or_disputed: list[ReportStoryEntry] = Field(default_factory=list)
    notes: str = ""


# --- Step 9: Critic output schema ---
class CriticIssue(BaseModel):
    section: str
    story_id: str = ""
    sentence: str
    reason: Literal["unsupported", "exaggerated", "missing_status", "new_fact", "headline_mismatch"]
    explanation: str = ""


class CriticResponseLLM(BaseModel):
    passed: bool = True
    issues: list[CriticIssue] = Field(default_factory=list)
