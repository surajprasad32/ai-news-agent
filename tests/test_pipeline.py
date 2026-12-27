"""End-to-end mocked pipeline tests: dry-run, full run, limit, and checkpoint resume."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx

from news_agent.models import (
    CitedSentence,
    ClaimCheckItem,
    CriticResponseLLM,
    CrossCheckBatchLLM,
    ExtractedClaim,
    FinalReportLLM,
    ReportStoryEntry,
    SecondLookResponse,
    StoryCrossCheckLLM,
    StorySummaryLLM,
)
from news_agent.pipeline import run_pipeline


def _seed_project(tmp_path: Path) -> Path:
    src_root = Path(__file__).resolve().parent.parent
    (tmp_path / "config.yaml").write_text((src_root / "config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "sources.yaml").write_text(
        """sources:
  - name: "Test News"
    type: news
    kind: rss
    url: "https://example.com/feed.xml"
    enabled: true
""",
        encoding="utf-8",
    )
    return tmp_path


def _mock_http_client() -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if "robots.txt" in str(request.url):
            return httpx.Response(404)
        if "feed.xml" in str(request.url):
            return httpx.Response(
                200,
                text="""<?xml version="1.0"?>
                <rss version="2.0"><channel><item>
                  <title>Acme AI releases open weights model</title>
                  <link>https://example.com/acme-model</link>
                  <description>Acme AI published open weights and technical benchmarks for researchers today.</description>
                  <pubDate>Sun, 27 Dec 2026 10:00:00 +0000</pubDate>
                </item></channel></rss>""",
                headers={"content-type": "application/rss+xml"},
            )
        if "gdeltproject.org" in str(request.url):
            return httpx.Response(200, json={"articles": []})
        return httpx.Response(
            200,
            text="<html><body><article><p>Acme AI published open weights and technical benchmarks for researchers today.</p></article></body></html>",
            headers={"content-type": "text/html"},
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


class _FakeGeminiClient:
    def __init__(self):
        self.calls: list[str] = []

    def decide(self, *, role, input_text, questions):
        self.calls.append(f"decide:{role}")
        out = {}
        for k in questions:
            if k.endswith("_junk") or k.endswith("_clickbait"):
                out[k] = SimpleNamespace(noul=0.05)
            else:
                out[k] = SimpleNamespace(score=2.5)
        return out

    def generate_structured(self, *, role, prompt, response_model, system_instruction=""):
        self.calls.append(f"gen:{role}:{response_model.__name__}")
        if response_model is SecondLookResponse:
            return SecondLookResponse(restore_story_ids=[])
        if response_model is StorySummaryLLM:
            return StorySummaryLLM(
                claims=[
                    ExtractedClaim(
                        id=1,
                        claim="Acme AI published open weights.",
                        supporting_quote="Acme AI published open weights and technical benchmarks",
                    )
                ],
                summary_sentences=[
                    CitedSentence(text="Acme AI published open weights and technical benchmarks today.", claim_ids=[1])
                ],
                why_it_matters=[CitedSentence(text="Researchers can evaluate the weights.", claim_ids=[1])],
                what_is_unknown="Independent safety testing.",
            )
        if response_model is CrossCheckBatchLLM:
            # Extract the story_id from prompt
            sid = prompt.split("STORY_ID: ", 1)[1].splitlines()[0].strip()
            return CrossCheckBatchLLM(
                results=[
                    StoryCrossCheckLLM(
                        story_id=sid,
                        headline_accurate=True,
                        claim_checks=[
                            ClaimCheckItem(claim="Open weights", verdict="single_source", supporting_sources=["Test News"])
                        ],
                    )
                ]
            )
        if response_model is FinalReportLLM:
            import json
            raw = json.loads(prompt.split("CHECKED_DATA:\n", 1)[1])
            s = raw[0]
            return FinalReportLLM(
                top_three_one_liners=[f"[{s['status']}] {s['headline']}"],
                unconfirmed_or_disputed=[
                    ReportStoryEntry(
                        story_id=s["story_id"],
                        headline=s["headline"],
                        status=s["status"],
                        summary=s["summary"],
                        why_it_matters=s["why_it_matters"],
                        what_is_unknown=s["what_is_unknown"],
                    )
                ],
            )
        if response_model is CriticResponseLLM:
            return CriticResponseLLM(passed=True, issues=[])
        raise AssertionError(f"Unexpected schema {response_model}")


def test_dry_run_and_full_mocked_pipeline(tmp_path: Path, monkeypatch):
    root = _seed_project(tmp_path)
    monkeypatch.setattr("news_agent.security.validate_public_url", lambda url, resolve_dns=True: url)
    fixed_now = lambda: datetime(2026, 12, 27, 14, 0, tzinfo=timezone.utc)

    with _mock_http_client() as hc:
        dry = run_pipeline(project_root=root, dry_run=True, http_client=hc, now_fn=fixed_now)
    assert dry["dry_run"] is True
    assert len(dry["clusters"]) == 1

    fake_ai = _FakeGeminiClient()
    with _mock_http_client() as hc:
        full = run_pipeline(
            project_root=root,
            dry_run=False,
            limit=3,
            gemini_client=fake_ai,
            http_client=hc,
            now_fn=fixed_now,
        )
    assert full["md_path"].exists()
    assert full["html_path"].exists()
    assert full["rejected_csv"].exists()
    md = full["md_path"].read_text(encoding="utf-8")
    assert "NOT CONFIRMED YET" in md
    assert "Acme AI releases open weights model" in md
    assert any(c.startswith("decide:filter") for c in fake_ai.calls)
