"""Tests for Step 3 loose Decision 2 filter."""

from __future__ import annotations

import csv
from pathlib import Path
from types import SimpleNamespace

from news_agent.config import PipelineConfig
from news_agent.filter import run_loose_filter
from news_agent.models import RawArticle, SecondLookResponse, StoryCluster


def _cluster(sid: str, title: str, *, source_count: int = 1, source_type: str = "news") -> StoryCluster:
    art = RawArticle(
        article_id=sid,
        url=f"https://example.com/{sid}",
        normalized_url=f"https://example.com/{sid}",
        title=title,
        snippet=f"Snippet for {title}",
        source_name="ExampleNews",
        source_type=source_type,  # type: ignore[arg-type]
    )
    return StoryCluster(
        story_id=sid,
        canonical_title=title,
        lead_article=art,
        articles=[art],
        independent_source_count=source_count,
        has_official_source=(source_type == "official"),
    )


class _MockClient:
    def __init__(self, junk_probs: dict[str, float], restore_ids: list[str] | None = None):
        self.junk_probs = junk_probs
        self.restore_ids = restore_ids or []
        self.decide_calls = 0

    def decide(self, *, role, input_text, questions):
        self.decide_calls += 1
        out = {}
        # Map index back to story id from input_text markers
        for key in questions:
            if key.endswith("_junk"):
                idx = key.split("_")[0]  # s0, s1...
                idx_num = int(idx[1:])
                # Find story line by ITEM_INDEX
                marker = f"ITEM_INDEX: {idx_num}"
                pos = input_text.find(marker)
                id_line = input_text[:pos].rsplit("ID: ", 1)[-1].splitlines()[0].strip()
                p = self.junk_probs[id_line]
                out[key] = SimpleNamespace(noul=p)
                out[f"{idx}_clickbait"] = SimpleNamespace(noul=0.75 if id_line == "cb" else 0.1)
                out[f"{idx}_importance"] = SimpleNamespace(score=2.2)
        return out

    def generate_structured(self, *, role, prompt, response_model, system_instruction=""):
        assert response_model is SecondLookResponse
        return SecondLookResponse(restore_story_ids=self.restore_ids)


def test_three_source_and_official_stories_bypass_filter(tmp_path: Path):
    c_three = _cluster("three", "Big AI deal", source_count=3)
    c_off = _cluster("off", "Official model launch", source_count=1, source_type="official")
    client = _MockClient(junk_probs={})
    kept, rejected, restored = run_loose_filter(
        [c_three, c_off],
        client,
        PipelineConfig(),
        rejected_csv_path=tmp_path / "rej.csv",
        errors=[],
    )
    assert client.decide_calls == 0
    assert {s.story_id for s in kept} == {"three", "off"}
    assert rejected == []
    assert restored == 0


def test_threshold_089_kept_090_rejected_and_clickbait_not_rejected(tmp_path: Path):
    c_keep = _cluster("keep89", "Borderline AI item")
    c_rej = _cluster("rej90", "Sponsored crypto promo")
    c_cb = _cluster("cb", "You won't believe this AI chip!")
    client = _MockClient(junk_probs={"keep89": 0.89, "rej90": 0.90, "cb": 0.25})
    csv_path = tmp_path / "rejected.csv"
    kept, rejected, restored = run_loose_filter(
        [c_keep, c_rej, c_cb],
        client,
        PipelineConfig(junk_reject_threshold=0.90),
        rejected_csv_path=csv_path,
        errors=[],
    )
    kept_ids = {s.story_id for s in kept}
    assert "keep89" in kept_ids
    assert "cb" in kept_ids
    assert next(s for s in kept if s.story_id == "cb").is_clickbait is True
    assert [s.story_id for s in rejected] == ["rej90"]
    assert restored == 0

    with csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["story_id"] == "rej90"
    assert float(rows[0]["junk_probability"]) == 0.9


def test_second_look_restores_wrongly_rejected_story(tmp_path: Path):
    c_false_neg = _cluster("saved", "Niche transformer kernel paper")
    client = _MockClient(junk_probs={"saved": 0.93}, restore_ids=["saved"])
    kept, rejected, restored = run_loose_filter(
        [c_false_neg],
        client,
        PipelineConfig(),
        rejected_csv_path=tmp_path / "rejected.csv",
        errors=[],
    )
    assert [s.story_id for s in kept] == ["saved"]
    assert kept[0].restored_by_second_look is True
    assert rejected == []
    assert restored == 1
