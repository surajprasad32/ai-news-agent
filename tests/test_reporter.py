"""Tests for Steps 8 & 9: report generation, critic correction, and sentence stripping."""

from __future__ import annotations

from news_agent.models import (
    CheckedStory,
    CriticIssue,
    CriticResponseLLM,
    FinalReportLLM,
    ReportStoryEntry,
)
from news_agent.reporter import generate_and_critique_report


def test_critic_triggers_one_revision_then_strips_remaining_bad_sentences():
    cs = CheckedStory(
        story_id="s1",
        original_headline="Clickbait!",
        headline="Lab releases Model Y",
        status="CONFIRMED",
        summary="Lab released Model Y today. It runs on standard GPUs.",
        why_it_matters="Lowers hardware barrier.",
        what_is_unknown="Pricing.",
    )

    class _MockClient:
        def __init__(self):
            self.report_calls = 0
            self.critic_calls = 0

        def generate_structured(self, *, role, prompt, response_model, system_instruction=""):
            if role == "report":
                self.report_calls += 1
                return FinalReportLLM(
                    top_three_one_liners=["[CONFIRMED] Lab releases Model Y"],
                    main_stories=[
                        ReportStoryEntry(
                            story_id="s1",
                            headline="Wrong Clickbait Headline",
                            status="DISPUTED",  # must be overridden by code to CONFIRMED
                            summary="Lab released Model Y today. Made up extra sentence here.",
                            why_it_matters="Lowers hardware barrier.",
                            what_is_unknown="Pricing.",
                        )
                    ],
                )
            self.critic_calls += 1
            return CriticResponseLLM(
                passed=False,
                issues=[
                    CriticIssue(
                        section="main_stories",
                        story_id="s1",
                        sentence="Made up extra sentence here.",
                        reason="new_fact",
                        explanation="Not present in checked data.",
                    )
                ],
            )

    client = _MockClient()
    report, notes = generate_and_critique_report([cs], client, errors=[])
    assert client.report_calls == 2  # initial + 1 revision
    assert client.critic_calls == 2
    entry = report.main_stories[0]
    assert entry.status == "CONFIRMED"
    assert entry.headline == "Lab releases Model Y"
    assert "Made up extra sentence here." not in entry.summary
    assert "Lab released Model Y today." in entry.summary
    assert any("Removed 1 sentence" in n for n in notes)
