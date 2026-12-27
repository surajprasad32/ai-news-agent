"""Regression tests for the problems found in the outside code review (A1-C8)."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import yaml

import news_agent.enricher as enricher
import news_agent.pipeline as pipeline
from news_agent import models as m
from news_agent.collector import _passes_keyword_filter
from news_agent.config import ApiConfig, HttpConfig, MissingApiKeyError, ModelLimitConfig, PipelineConfig, RoleModelConfig, load_config
from news_agent.crosscheck import crosscheck_stories, determine_story_status
from news_agent.db import StateDB
from news_agent.dedup import count_independent_sources, deduplicate_and_cluster
from news_agent.filter import _batch_stories, _build_batch_text, _build_questions, run_loose_filter
from news_agent.pipeline import RunLockError, acquire_run_lock, run_pipeline
from news_agent.rate_limiter import RateLimiter
from news_agent.reporter import generate_and_critique_report
from news_agent.security import UNTRUSTED_SYSTEM_NOTICE, mask_secrets

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 27, 14, 0, tzinfo=timezone.utc)


def art(title: str, url: str, source_type: str = "news", *, name: str = "", snippet: str = "", **kw) -> m.RawArticle:
    return m.RawArticle(
        article_id=url, url=url, normalized_url=url, title=title, snippet=snippet,
        source_name=name or url.split("/")[2], source_type=source_type,  # type: ignore[arg-type]
        published_at=NOW - timedelta(hours=1), full_text="Body text.", **kw,
    )


def supported(sid: str, *labels: str) -> m.StoryCrossCheckLLM:
    return m.StoryCrossCheckLLM(
        story_id=sid,
        claim_checks=[m.ClaimCheckItem(claim="It happened", verdict="supported", supporting_sources=list(labels))],
    )


def status_of(lead: m.RawArticle, others: list[m.RawArticle] = (), labels=("S1", "S2"), trusted=()) -> str:  # type: ignore[assignment]
    story = deduplicate_and_cluster([lead])[0][0]
    story.corroborating_sources = list(others)
    story.independent_source_count = count_independent_sources([lead, *others])[0]
    return determine_story_status(
        story, supported(story.story_id, *labels), crosscheck_ran=True, trusted_domains=list(trusted)
    )[0]


# --- A: GitHub Actions ---


def test_a1_gitleaks_rules_have_no_lookaround_and_new_key_format_is_masked():
    text = (ROOT / ".gitleaks.toml").read_text(encoding="utf-8")
    assert not re.search(r"\(\?[=!<]", text), "Go regular expressions do not support lookaround"
    key = "AQ." + "Ab8" * 12
    assert key not in mask_secrets(f"failed with {key}")


def test_a2_a3_workflow_pins_and_step_order():
    text = (ROOT / ".github/workflows/news.yml").read_text(encoding="utf-8")
    assert "ee1de78c0e7f" not in text and "a24 # v4.1.7" not in text
    steps = yaml.safe_load(text)["jobs"]["persist-data"]["steps"]
    uses = [s.get("uses", "").split("@")[0] for s in steps]
    assert uses.index("actions/checkout") < uses.index("actions/download-artifact")


# --- B: truth of the report ---


@pytest.mark.parametrize(
    ("url", "source_type", "expected"),
    [
        ("https://arxiv.org/abs/2512.00001", "research", "RESEARCH CLAIM"),
        ("https://github.com/someone/repo", "community", "RESEARCH CLAIM"),
        ("https://www.anthropic.com/news/x", "community", "COMPANY CLAIM"),
        ("https://openai.com/news/x", "official", "COMPANY CLAIM"),
        ("https://techcrunch.com/x", "news", "NOT CONFIRMED YET"),
    ],
)
def test_b1_single_source_is_never_confirmed(url, source_type, expected):
    assert status_of(art("Something happened", url, source_type), labels=("S1", "S2", "Reuters")) == expected


def test_b1_confirmed_needs_real_independent_and_trusted_sources():
    lead = art("Acme ships a robot", "https://techcrunch.com/a")
    verge = art("Robot from Acme is out now", "https://theverge.com/b")
    assert status_of(lead, [verge]) == "CONFIRMED"
    assert status_of(lead, [verge], labels=("S1", "S9", "Reuters")) == "NOT CONFIRMED YET"  # invented sources
    # Two unknown websites cannot confirm each other, but a trusted publisher can help.
    blog = art("Acme ships a robot", "https://some-blog.example/a", "community")
    farm = art("Robot by Acme now selling", "https://copy-farm.example/b", via_search=True)
    reuters = art("Robot by Acme now selling", "https://reuters.com/b", via_search=True)
    assert status_of(blog, [farm]) == "NOT CONFIRMED YET"
    assert status_of(blog, [reuters], trusted=["reuters.com"]) == "CONFIRMED"
    # Two sites of the same company are one source.
    nv = art("New chip", "https://blogs.nvidia.com/a", "official")
    assert status_of(nv, [art("Chip news from us", "https://nvidianews.nvidia.com/b", "official")]) == "COMPANY CLAIM"


def test_b2_crosscheck_removes_unsupported_sentences_and_claims():
    lead = art("Acme raises money", "https://techcrunch.com/a")
    story = deduplicate_and_cluster([lead])[0][0]
    summary = m.StorySummaryResult(
        story_id=story.story_id, summary="Good one. Bad one.", summary_sentences=["Good one.", "Bad one."],
        why_it_matters="Bad reason.", why_sentences=["Bad reason."],
        claims=[m.VerifiedClaim(claim="True", supporting_quote="q"), m.VerifiedClaim(claim="Twisted", supporting_quote="q")],
    )

    class Client:
        def generate_structured(self, *, prompt, **_):
            assert "2. Bad one." in prompt and "3. Bad reason." in prompt  # the checker must see the sentences
            return m.CrossCheckBatchLLM(results=[m.StoryCrossCheckLLM(
                story_id=story.story_id, unsupported_sentence_numbers=[2, 3],
                claim_checks=[m.ClaimCheckItem(claim="Twisted", verdict="unsupported")],
            )])

    out = crosscheck_stories([story], {story.story_id: summary}, Client(), PipelineConfig(), errors=[])[0]
    assert (out.summary, out.why_it_matters, [c.claim for c in out.claims]) == ("Good one.", "", ["True"])


def _checked() -> m.CheckedStory:
    return m.CheckedStory(
        story_id="s1", original_headline="Acme raises money", headline="Acme raises money", status="NOT CONFIRMED YET",
        summary="Acme raised $5 million.", claims=[m.VerifiedClaim(claim="Raised 5", supporting_quote="raised $5 million")],
    )


class _ReportClient:
    def __init__(self, critic_works: bool = True):
        self.critic_works, self.critic_prompt = critic_works, ""

    def generate_structured(self, *, role, prompt, response_model, system_instruction=""):
        if role == "critic":
            self.critic_prompt = prompt
            if not self.critic_works:
                raise RuntimeError("down")
            return m.CriticResponseLLM(passed=True)
        return m.FinalReportLLM(
            top_story_ids=["s1"], top_three_one_liners=["[CONFIRMED] Google bought Acme"], notes="Google bought Acme.",
            main_stories=[m.ReportStoryEntry(
                story_id="s1", headline="x", status="CONFIRMED", why_it_matters="It is huge.", what_is_unknown="",
                summary="Acme raised $5 million. Google paid $9 billion for it.",
            )],
        )


def test_b2_b3_final_report_cannot_add_numbers_labels_or_notes():
    client = _ReportClient()
    report, _ = generate_and_critique_report([_checked()], client, errors=[])
    assert report.top_three_one_liners == ["[NOT CONFIRMED YET] Acme raises money"]
    assert report.unconfirmed_or_disputed[0].summary == "Acme raised $5 million."
    assert "Google" not in report.model_dump_json()
    assert "raised $5 million" in client.critic_prompt.split("DRAFT_REPORT")[0]


def test_b2_report_without_critic_uses_checked_data_only():
    report, _ = generate_and_critique_report([_checked()], _ReportClient(critic_works=False), errors=[])
    assert report.unconfirmed_or_disputed[0].summary == "Acme raised $5 million."


def test_b4_different_stories_about_one_company_stay_separate():
    items = [
        art("OpenAI adds shopping checkout to ChatGPT", "https://techcrunch.com/a", snippet="OpenAI said ChatGPT users"),
        art("OpenAI sued by publishers over ChatGPT training", "https://theverge.com/b", snippet="OpenAI ChatGPT"),
        art("ChatGPT outage hits OpenAI users worldwide", "https://arstechnica.com/c", snippet="OpenAI ChatGPT"),
        art("OpenAI launches ChatGPT agents", "https://wired.com/d"),
        art("OpenAI launches ChatGPT health", "https://bbc.com/e"),
        art("Google releases Gemini 3.8 Flash", "https://bbc.com/f"),
        art("Google releases Gemini 3.9 Flash", "https://wired.com/g"),
    ]
    assert len(deduplicate_and_cluster(items)[0]) == len(items)


def test_b4_same_event_is_still_grouped():
    items = [
        art("Anthropic sued by music publishers over song lyrics", "https://techcrunch.com/a"),
        art("Music publishers sue Anthropic over lyrics in training data", "https://theverge.com/b"),
        art("Google releases Gemini 3.9 Flash", "https://bbc.com/f"),
        art("Gemini 3.9 is here: Google launches its fastest model", "https://wired.com/g"),
    ]
    assert [c.independent_source_count for c in deduplicate_and_cluster(items)[0]] == [2, 2]


def test_b4_arxiv_papers_are_never_merged():
    snippet = "arXiv:2512.0000{}v1 Announce Type: new Abstract: Large Language Models (LLMs) and GPT-4 results."
    titles = ["Safety Alignment of Language Models", "Safety Alignment for Language Models", "Benchmarking GPT-4", "Attacking GPT-4"]
    papers = [art(t, f"https://arxiv.org/abs/2512.{i}", "research", snippet=snippet.format(i)) for i, t in enumerate(titles)]
    assert len(deduplicate_and_cluster(papers)[0]) == 4


def test_b5_search_returns_real_publishers_about_the_same_event(monkeypatch):
    monkeypatch.setattr("news_agent.security.validate_public_url", lambda url, resolve_dns=True: url)
    requests: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests.append(str(req.url))
        if "robots.txt" in str(req.url):
            return httpx.Response(404)
        return httpx.Response(200, json={"articles": [
            {"url": "https://www.reuters.com/x", "title": "Music publishers sue Anthropic over lyrics", "seendate": "20261227T100000Z"},
            {"url": "https://www.reuters.com/y", "title": "Music publishers sue Anthropic over lyrics again"},
            {"url": "https://other.com/z", "title": "Anthropic opens an office in Tokyo"},
            {"url": "javascript:alert(1)", "title": "Music publishers sue Anthropic over lyrics"},
        ]})

    story = deduplicate_and_cluster([art("Anthropic sued by music publishers over song lyrics", "https://techcrunch.com/a")])[0][0]
    waits: list[float] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        search = enricher.CorroborationSearch(
            HttpConfig(user_agent="t"), client=client, delay_seconds=6, title_threshold=0.42, sleep_fn=waits.append
        )
        found = search.find(story, max_needed=3, existing_domains={"techcrunch.com"})
        search.find(story, max_needed=3, existing_domains=set())
    assert [f.normalized_url for f in found] == ["https://reuters.com/x"]
    assert found[0].via_search and waits == [6]
    assert not any("news.google.com" in r for r in requests)


def test_b5_search_gives_up_after_two_failures(monkeypatch):
    monkeypatch.setattr("news_agent.security.validate_public_url", lambda url, resolve_dns=True: url)
    calls = [0]

    def handler(req: httpx.Request) -> httpx.Response:
        if "robots.txt" in str(req.url):
            return httpx.Response(404)
        calls[0] += 1
        return httpx.Response(429, text="slow down")

    stories = [deduplicate_and_cluster([art(f"Anthropic sued by publisher{i} over lyrics", f"https://techcrunch.com/{i}")])[0][0] for i in range(6)]
    monkeypatch.setattr(enricher, "extract_article_text", lambda *a, **k: ("Body " * 80, False))
    errors: list[str] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        enricher.enrich_stories(stories, HttpConfig(user_agent="t"), PipelineConfig(), client=client, errors=errors, sleep_fn=lambda _: None)
    assert calls[0] == 2 and len(errors) == 1


# --- C: lost news and broken runs ---


@pytest.mark.parametrize("model", [m.SecondLookResponse, m.StorySummaryLLM, m.CrossCheckBatchLLM, m.FinalReportLLM, m.CriticResponseLLM])
def test_c1_real_sdk_accepts_every_response_model(model, monkeypatch):
    from google import genai
    from google.genai import _api_client, types

    class Sent(Exception):
        pass

    def stop(*_a, **_k):
        raise Sent

    monkeypatch.setattr(_api_client.BaseApiClient, "request", stop)
    client = genai.Client(api_key="FAKE_TEST_KEY_1234567890")
    with pytest.raises(Sent):  # reaching the network step means that the schema was accepted
        client.models.generate_content(
            model="x", contents="x",
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=model),
        )


@pytest.mark.parametrize("snippet_len", [0, 30, 600])
def test_c2_batches_stay_under_the_token_limit(snippet_len):
    cfg = load_config(ROOT)
    stories = [deduplicate_and_cluster([art(f"Headline number {i}", f"https://x.com/{i}", snippet="w " * (snippet_len // 2))])[0][0] for i in range(300)]
    batches = _batch_stories(stories, cfg.pipeline.filter_batch_target_tokens)
    assert sum(len(b) for b in batches) == 300
    for b in batches:
        text = f"{UNTRUSTED_SYSTEM_NOTICE}\n\n{_build_batch_text(b)} {_build_questions(b)}"
        assert RateLimiter.estimate_tokens(text) < cfg.models["filter"].tpm


@pytest.mark.parametrize(("code", "tries"), [(503, 3), (504, 2), (429, 4)])
def test_c3_busy_server_is_retried_then_fallback_is_used(code, tries, tmp_path):
    class Busy(Exception):
        pass

    Busy.code = code

    models = {"r": RoleModelConfig(model_id="main", rpm=99, tpm=9999, rpd=99, fallbacks=[ModelLimitConfig(model_id="spare", rpm=99, tpm=9999, rpd=99)])}
    used: list[str] = []

    def call(model: str) -> str:
        used.append(model)
        if model == "main":
            raise Busy("try later")
        return "ok"

    with StateDB(tmp_path / "d.db") as db:
        limiter = RateLimiter(db=db, models=models, api_config=ApiConfig(max_retries=3), sleep_fn=lambda _: None)
        assert limiter.execute("r", 10, call) == ("ok", "spare", True)
        assert used == ["main"] * tries + ["spare"]
        # A model that just failed is left alone for a while.
        assert limiter.execute("r", 10, call)[1] == "spare" and used.count("main") == tries
        with pytest.raises(Busy):
            limiter.execute("r", 10, lambda _m: (_ for _ in ()).throw(Busy("all down")))


def test_c5_refused_run_does_not_delete_the_lock(tmp_path):
    lock = tmp_path / "l"
    with acquire_run_lock(lock):
        for _ in range(2):
            with pytest.raises(RunLockError):
                with acquire_run_lock(lock):
                    pass
        assert lock.exists()
    assert not lock.exists()


def test_c8_keywords_match_whole_words_and_keyword_items_are_filtered(tmp_path):
    kws = ["ai", "model", "gpt"]
    assert not _passes_keyword_filter("12 new games available to stream again", "", kws)
    assert _passes_keyword_filter("New AI models", "", ["model"]) and _passes_keyword_filter("GPT-5 is out", "", kws)
    game = deduplicate_and_cluster([art("Game day", "https://blogs.nvidia.com/a", "official", keyword_matched=True)])[0][0]

    class Client:
        def decide(self, *, questions, **_):
            return {k: SimpleNamespace(noul=0.99, score=0.0) for k in questions}

        def generate_structured(self, **_):
            return m.SecondLookResponse()

    kept, rejected, _ = run_loose_filter([game], Client(), PipelineConfig(), rejected_csv_path=tmp_path / "r.csv", errors=[])
    assert (kept, len(rejected)) == ([], 1)


class _PipelineClient:
    def __init__(self, crash: bool = False):
        self.crash = crash

    def decide(self, *, questions, **_):
        if self.crash:
            raise KeyboardInterrupt  # simulates the process being killed
        return {k: SimpleNamespace(noul=0.0, score=2.0) for k in questions}

    def generate_structured(self, *, role, response_model, **_):
        if response_model is m.CriticResponseLLM:
            return m.CriticResponseLLM(passed=True)
        return response_model()


@pytest.fixture
def project(tmp_path, monkeypatch):
    for name in ("config.yaml", "sources.yaml"):
        (tmp_path / name).write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    feed: list[m.RawArticle] = []
    since: list[datetime] = []

    def collect(*_a, since_dt, **_k):
        since.append(since_dt)
        return list(feed), 1, []

    monkeypatch.setattr(pipeline, "collect_from_sources", collect)
    monkeypatch.setattr(enricher, "extract_article_text", lambda *a, **k: ("FULLTEXTMARKER " * 30, False))
    monkeypatch.setattr(enricher.CorroborationSearch, "find", lambda *a, **k: [])
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return SimpleNamespace(root=tmp_path, feed=feed, since=since)


def _run(project, now=NOW, client=None, **kw):
    return run_pipeline(project_root=project.root, gemini_client=client or _PipelineClient(), now_fn=lambda: now, **kw)


def test_a4_no_article_text_remains_in_database_or_export(project):
    project.feed[:] = [art("Acme opens a lab", "https://techcrunch.com/a")]
    _run(project)
    db_file = project.root / "news_agent.db"
    assert b"FULLTEXTMARKER" not in db_file.read_bytes()
    # A crashed run still has saved text, so the export must remove it.
    with StateDB(db_file) as db:
        db.save_checkpoint("crashed", "step5", {"t": "FULLTEXTMARKER " * 500})
        db.export_clean_copy(project.root / "staged" / "news_agent.db")
    exported = project.root / "staged" / "news_agent.db"
    assert b"FULLTEXTMARKER" not in exported.read_bytes()
    assert sqlite3.connect(exported).execute("SELECT COUNT(*) FROM seen_stories").fetchone()[0] == 1


def test_c4_missing_key_leaves_nothing_and_old_runs_are_not_resumed(project):
    with pytest.raises(MissingApiKeyError):
        run_pipeline(project_root=project.root, now_fn=lambda: NOW)
    assert not (project.root / "news_agent.db").exists()

    project.feed[:] = [art("Old story about a lab", "https://techcrunch.com/old")]
    with pytest.raises(KeyboardInterrupt):
        _run(project, now=NOW - timedelta(days=3), client=_PipelineClient(crash=True))
    project.feed[:] = [art("Fresh story about a robot", "https://techcrunch.com/new")]
    text = _run(project)["md_path"].read_text(encoding="utf-8")
    assert "Fresh story" in text and "Old story" not in text


def test_c4_recent_run_of_same_slot_is_resumed(project):
    project.feed[:] = [art("Acme opens a lab", "https://techcrunch.com/a")]
    with pytest.raises(KeyboardInterrupt):
        _run(project, client=_PipelineClient(crash=True))
    _run(project, now=NOW + timedelta(minutes=30))
    assert len(project.since) == 1  # the saved collection was reused


def test_c6_overlap_finds_late_items_without_repeating_stories(project):
    project.feed[:] = [art("Acme opens a lab", "https://techcrunch.com/a")]
    _run(project)
    project.feed.append(art("Robots learn to cook", "https://theverge.com/late"))
    text = _run(project, now=NOW + timedelta(hours=12))["md_path"].read_text(encoding="utf-8")
    assert project.since[-1] == NOW - timedelta(hours=6)
    assert "Robots learn" in text and "Acme opens" not in text


def test_c7_limited_run_does_not_hide_news(project):
    project.feed[:] = [art("Acme opens a lab", "https://techcrunch.com/a")]
    test_run = _run(project, limit=3)
    assert "test" in test_run["md_path"].name
    full = _run(project, now=NOW + timedelta(minutes=5))
    assert "Acme opens" in full["md_path"].read_text(encoding="utf-8")
    assert full["md_path"] != test_run["md_path"]
    assert project.since[-1] == NOW + timedelta(minutes=5) - timedelta(hours=24)


# --- D: problems found in the first live run ---


def test_d1_timeout_of_the_google_sdk_is_retried_and_falls_back(tmp_path):
    from google.genai import _api_client

    sdk_httpx = getattr(_api_client, "httpx2", None) or _api_client.httpx
    models = {"r": RoleModelConfig(model_id="slow", rpm=99, tpm=9999, rpd=99, fallbacks=[ModelLimitConfig(model_id="spare", rpm=99, tpm=9999, rpd=99)])}

    def call(model: str) -> str:
        if model == "slow":
            raise sdk_httpx.ReadTimeout("The read operation timed out")
        return "ok"

    with StateDB(tmp_path / "d.db") as db:
        limiter = RateLimiter(db=db, models=models, api_config=ApiConfig(), sleep_fn=lambda _: None)
        assert limiter.execute("r", 10, call) == ("ok", "spare", True)


def test_d2_every_writing_role_ends_with_a_light_model_and_thinks_briefly():
    cfg = load_config(ROOT)
    for role in ("crosscheck", "report", "critic"):
        assert cfg.models[role].fallbacks[-1].model_id == "gemini-3.5-flash-lite"
        assert cfg.models[role].thinking_level == "low"


def test_d3_second_source_is_found_in_the_downloaded_feeds(monkeypatch):
    monkeypatch.setattr(enricher, "extract_article_text", lambda *a, **k: ("Body " * 80, False))
    monkeypatch.setattr(enricher.CorroborationSearch, "find", lambda *a, **k: pytest.fail("no outside search needed"))
    story = deduplicate_and_cluster([art("Anthropic sued by music publishers over song lyrics", "https://techcrunch.com/a")])[0][0]
    pool = [
        art("Anthropic opens an office in Tokyo", "https://cnbc.com/1"),
        art("Music publishers sue Anthropic over lyrics", "https://techcrunch.com/other"),
        art("Music publishers sue Anthropic over lyrics in AI training", "https://cnbc.com/2"),
    ]
    enricher.enrich_stories([story], HttpConfig(user_agent="t"), PipelineConfig(), client=object(), pool=pool)
    assert [a.normalized_url for a in story.corroborating_sources] == ["https://cnbc.com/2"]
    assert story.independent_source_count == 2


def test_d4_corroborate_only_feeds_add_no_stories(monkeypatch):
    from news_agent.collector import collect_from_sources
    from news_agent.config import SourceConfig

    monkeypatch.setattr("news_agent.security.validate_public_url", lambda url, resolve_dns=True: url)
    rss = """<rss version="2.0"><channel><item><title>Old bank news</title><link>https://cnbc.com/{0}</link>
    <pubDate>Fri, 25 Dec 2026 10:00:00 +0000</pubDate></item></channel></rss>"""

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(404) if "robots" in str(req.url) else httpx.Response(200, text=rss.format(req.url.path.strip("/")))

    sources = [
        SourceConfig(name="A", type="news", url="https://a.com/a", ai_filter_keywords=["ai"]),
        SourceConfig(name="B", type="news", url="https://b.com/b", corroborate_only=True),
    ]
    pool: list[m.RawArticle] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        found, checked, errors = collect_from_sources(
            sources, HttpConfig(user_agent="t"), since_dt=NOW - timedelta(hours=6), client=client,
            pool=pool, pool_since=NOW - timedelta(hours=72),
        )
    assert (found, checked, errors) == ([], 2, [])
    assert len(pool) == 2


def test_d5_reader_page_data_and_index(project):
    import json

    project.feed[:] = [art("Acme opens a lab", "https://techcrunch.com/a")]
    _run(project)
    project.feed[:] = [art("Robots learn to cook", "https://theverge.com/b")]
    _run(project, now=NOW + timedelta(hours=14))
    reports = project.root / "reports"
    index = json.loads((reports / "index.json").read_text(encoding="utf-8"))["reports"]
    assert [(e["date"], e["slot"]) for e in index] == [("2026-12-28", "morning"), ("2026-12-27", "evening")]
    story = json.loads((reports / index[0]["file"]).read_text(encoding="utf-8"))["stories"][0]
    assert story["headline"] == "Robots learn to cook" and story["top"] == 1
    assert "FULLTEXTMARKER" not in (reports / index[0]["file"]).read_text(encoding="utf-8")


def test_d6_reader_page_never_builds_html_from_news_text():
    code = (ROOT / "docs/app.js").read_text(encoding="utf-8")
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(", code)
    assert "script-src 'self'" in (ROOT / "docs/index.html").read_text(encoding="utf-8")
