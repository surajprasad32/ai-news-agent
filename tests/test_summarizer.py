"""Tests for Step 6 summarizer and exact quote verification."""

from __future__ import annotations

from news_agent.config import PipelineConfig
from news_agent.models import CitedSentence, ExtractedClaim, RawArticle, StoryCluster, StorySummaryLLM
from news_agent.summarizer import summarize_story, verify_quote_in_text


def _story(text: str) -> StoryCluster:
    art = RawArticle(
        article_id="s1",
        url="https://example.com/a",
        normalized_url="https://example.com/a",
        title="Model X released",
        snippet=text[:120],
        source_name="Example",
        source_type="news",
        full_text=text,
        partial_text=False,
    )
    return StoryCluster(story_id="s1", canonical_title=art.title, lead_article=art, articles=[art])


def test_quote_check_drops_invented_quote_and_keeps_normalized_real_quote():
    article_text = (
        "Today the lab released Model X. “Latency dropped by 40% in internal tests,”\n"
        "the engineers wrote in the announcement."
    )
    assert verify_quote_in_text('"Latency dropped by 40% in internal tests," the engineers wrote', article_text)
    assert not verify_quote_in_text("Model X is 10x cheaper than competitors.", article_text)

    class _MockClient:
        def generate_structured(self, *, role, prompt, response_model, system_instruction=""):
            return StorySummaryLLM(
                claims=[
                    ExtractedClaim(
                        id=1,
                        claim="Latency dropped 40% internally.",
                        supporting_quote='"Latency dropped by 40% in internal tests,"',
                    ),
                    ExtractedClaim(
                        id=2,
                        claim="Invented pricing claim.",
                        supporting_quote="Model X costs $0.01 per million tokens worldwide.",
                    ),
                ],
                summary_sentences=[
                    CitedSentence(text="Latency dropped by 40% in internal tests.", claim_ids=[1]),
                    CitedSentence(text="Model X is the cheapest model in the world.", claim_ids=[2]),
                    CitedSentence(text="Google secretly bought the lab.", claim_ids=[]),
                    CitedSentence(text="Latency dropped by 95%.", claim_ids=[1]),
                ],
                why_it_matters=[CitedSentence(text="Everyone will switch.", claim_ids=[2])],
                what_is_unknown="Independent benchmarks.",
            )

    result = summarize_story(_story(article_text), _MockClient(), PipelineConfig())
    assert len(result.claims) == 1
    assert "40%" in result.claims[0].claim
    assert len(result.dropped_claims) == 1
    assert "Invented" in result.dropped_claims[0].claim
    # Only the sentence that cites a verified claim, with a number from the article, survives.
    assert result.summary == "Latency dropped by 40% in internal tests."
    assert result.why_it_matters == ""
    assert len(result.dropped_sentences) == 4


def test_invalid_json_retry_is_handled_gracefully():
    class _AlwaysInvalidClient:
        def generate_structured(self, **kwargs):
            raise ValueError("Invalid JSON after 2 attempts")

    result = summarize_story(_story("Some real article content here."), _AlwaysInvalidClient(), PipelineConfig())
    assert result.failed is True
    assert "Summary unavailable" in result.summary
