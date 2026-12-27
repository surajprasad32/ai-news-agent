"""Step 4: Deterministic story ranking and top-N selection."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from news_agent.config import RankingWeights
from news_agent.models import StoryCluster


def compute_rank_score(
    story: StoryCluster,
    weights: RankingWeights,
    *,
    now: datetime | None = None,
) -> float:
    ref_now = now or datetime.now(timezone.utc)
    # Importance score from Decision 2 is 0..3; bypassed stories get >= 2.0.
    imp_component = story.importance_score * weights.importance

    # Sublinear bonus for independent source count so high corroboration ranks strongly without dwarfing importance.
    src_component = math.log2(max(1, story.independent_source_count) + 1) * weights.independent_sources

    # Best source type in the cluster.
    best_type_weight = 0.0
    for art in story.articles:
        w = float(weights.source_type.get(art.source_type, 1.0))
        if w > best_type_weight:
            best_type_weight = w

    # Freshness decays smoothly over 48 hours.
    freshness = 0.5
    if story.latest_published_at is not None:
        age_hours = max(0.0, (ref_now - story.latest_published_at).total_seconds() / 3600.0)
        freshness = max(0.0, 1.0 - (age_hours / 48.0))
    fresh_component = freshness * weights.freshness

    penalty = weights.clickbait_penalty if story.is_clickbait else 0.0
    return round(imp_component + src_component + best_type_weight + fresh_component - penalty, 4)


def rank_and_select_stories(
    stories: list[StoryCluster],
    weights: RankingWeights,
    *,
    top_n: int = 15,
    now: datetime | None = None,
) -> tuple[list[StoryCluster], list[StoryCluster]]:
    """Rank stories using configurable weights; return (top_stories, also_seen_stories)."""
    for story in stories:
        story.rank_score = compute_rank_score(story, weights, now=now)

    ordered = sorted(
        stories,
        key=lambda s: (
            -s.rank_score,
            -s.independent_source_count,
            -int(s.has_official_source),
            -(s.latest_published_at.timestamp() if s.latest_published_at else 0.0),
        ),
    )
    return ordered[:top_n], ordered[top_n:]
