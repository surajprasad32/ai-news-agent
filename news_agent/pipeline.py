"""Main pipeline orchestrator (Steps 1-9) with lock file, SQLite checkpoints, and graceful degradation."""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

from news_agent.collector import collect_from_sources
from news_agent.config import (
    AppConfig,
    PROJECT_ROOT,
    load_api_key,
    load_config,
    load_sources,
    resolve_inside_project,
)
from news_agent.crosscheck import crosscheck_stories, determine_story_status, _collect_story_urls
from news_agent.db import StateDB
from news_agent.dedup import content_hash_for_cluster, deduplicate_and_cluster, story_id_for_article
from news_agent.enricher import enrich_stories
from news_agent.filter import run_loose_filter
from news_agent.gemini_client import GeminiClient
from news_agent.models import CheckedStory, RawArticle, StoryCluster, StorySummaryResult
from news_agent.ranker import rank_and_select_stories
from news_agent.rate_limiter import RateLimiter
from news_agent.reporter import (
    generate_and_critique_report,
    rebuild_reader_index,
    render_html_report,
    render_markdown_report,
    write_reader_data,
    write_report_files,
)
from news_agent.security import configure_logging, mask_secrets, register_secret
from news_agent.summarizer import summarize_stories

logger = logging.getLogger("news_agent.pipeline")


class RunLockError(RuntimeError):
    """Raised when another instance already holds the run lock."""


@contextmanager
def acquire_run_lock(lock_path: Path) -> Iterator[None]:
    """Prevent overlapping runs using an exclusive lock file."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd: int | None = None
    owned = False
    try:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            # Check if stale (> 2 hours old)
            try:
                age = datetime.now().timestamp() - lock_path.stat().st_mtime
                if age > 7200:
                    lock_path.unlink(missing_ok=True)
                    fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                else:
                    raise RunLockError(
                        f"Another run appears to be active (lock file exists: {lock_path.name})."
                    )
            except FileNotFoundError:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        owned = True
        os.write(fd, f"pid={os.getpid()}\nstarted={datetime.now(timezone.utc).isoformat()}\n".encode("utf-8"))
        os.close(fd)
        fd = None
        yield
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        # Only the process that created the lock may remove it.
        if owned:
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass


def determine_slot(now_utc: datetime, cfg: AppConfig) -> str:
    local = now_utc.astimezone(ZoneInfo(cfg.timezone))
    if local.hour < cfg.schedule.morning_end_hour:
        return "morning"
    if local.hour < cfg.schedule.afternoon_end_hour:
        return "afternoon"
    return "evening"


def run_pipeline(
    *,
    project_root: Path = PROJECT_ROOT,
    dry_run: bool = False,
    limit: int | None = None,
    resume: bool = True,
    gemini_client: Any | None = None,
    http_client: Any | None = None,
    now_fn: Any | None = None,
) -> dict[str, Any]:
    """Execute one full run (or dry-run) of the AI News Agent pipeline."""
    cfg = load_config(project_root)
    sources = load_sources(project_root)

    db_path = resolve_inside_project(cfg.paths.db_file, project_root)
    logs_dir = resolve_inside_project(cfg.paths.logs_dir, project_root)
    reports_dir = resolve_inside_project(cfg.paths.reports_dir, project_root)
    lock_path = resolve_inside_project(cfg.paths.lock_file, project_root)

    configure_logging(
        logs_dir,
        max_bytes=cfg.paths.max_log_bytes,
        backup_count=cfg.paths.log_backup_count,
    )

    now_utc: datetime = now_fn() if now_fn else datetime.now(timezone.utc)
    local_now = now_utc.astimezone(ZoneInfo(cfg.timezone))
    slot = determine_slot(now_utc, cfg)
    date_str = local_now.strftime("%Y-%m-%d")
    # A --limit run is only a test. It must not replace a real report or hide news from the next real run.
    is_test_run = limit is not None
    if is_test_run:
        slot = f"{slot}-test"
    report_base = f"{date_str}_{slot}"
    rejected_csv = logs_dir / f"rejected_{date_str}_{slot}.csv"

    # Check the key before anything is saved, so a missing key never leaves a half-finished run behind.
    api_key: str | None = None
    if not dry_run and gemini_client is None:
        api_key = load_api_key(project_root, required=True)
        register_secret(api_key)

    with acquire_run_lock(lock_path), StateDB(db_path) as db:
        errors: list[str] = []
        run_id = f"{report_base}_{now_utc.strftime('%H%M%S')}"
        resumed = False
        if not dry_run and resume and not is_test_run:
            prev_run = db.get_resumable_run_id(
                slot, not_before=now_utc - timedelta(hours=cfg.pipeline.resume_max_age_hours)
            )
            if prev_run:
                run_id = prev_run
                resumed = True
                logger.info("Resuming incomplete run '%s' from SQLite checkpoints.", run_id)

        db.start_run(run_id, slot, dry_run=dry_run, started_at=now_utc)

        # ---- Step 1 & 2: Collect, Deduplicate, Cluster ----
        step2_saved = db.load_checkpoint(run_id, "step2_clusters") if resumed else None
        if step2_saved is not None:
            clusters = [StoryCluster.model_validate(c) for c in step2_saved["clusters"]]
            sources_checked = int(step2_saved["sources_checked"])
            raw_count = int(step2_saved["raw_count"])
            dropped_count = int(step2_saved["dropped_count"])
            errors.extend(step2_saved.get("errors", []))
            pool = [RawArticle.model_validate(a) for a in step2_saved.get("pool", [])]
            logger.info("Loaded Step 2 checkpoint (%d clusters).", len(clusters))
        else:
            last_ok = db.get_last_successful_run_time()
            # Feeds often publish an item some time after its own timestamp, so look back a little extra.
            # Stories that were already shown are removed by the seen list.
            since_dt = (
                last_ok - timedelta(hours=cfg.pipeline.lookback_overlap_hours)
                if last_ok
                else now_utc - timedelta(hours=cfg.pipeline.initial_lookback_hours)
            )
            logger.info("Collecting news since %s (dry_run=%s)", since_dt.isoformat(), dry_run)
            pool: list[RawArticle] = []
            articles, sources_checked, collect_errors = collect_from_sources(
                sources,
                cfg.http,
                since_dt=since_dt,
                default_min_hn_points=cfg.pipeline.min_hn_points,
                client=http_client,
                pool=pool,
                pool_since=now_utc - timedelta(hours=cfg.pipeline.second_source_window_hours),
            )
            errors.extend(collect_errors)
            raw_count = len(articles)
            seen_rows = db.get_all_seen_stories()
            clusters, dropped_count = deduplicate_and_cluster(
                articles,
                seen_stories=seen_rows,
                title_similarity_threshold=cfg.pipeline.dedup_title_similarity,
                cluster_similarity_threshold=cfg.pipeline.cluster_title_similarity,
                reprint_similarity_threshold=cfg.pipeline.reprint_similarity_threshold,
            )
            if not dry_run:
                db.save_checkpoint(
                    run_id,
                    "step2_clusters",
                    {
                        "clusters": [c.model_dump(mode="json") for c in clusters],
                        "sources_checked": sources_checked,
                        "raw_count": raw_count,
                        "dropped_count": dropped_count,
                        "errors": errors,
                        "pool": [a.model_dump(mode="json") for a in pool],
                    },
                )

        if dry_run:
            db.finish_run(
                run_id,
                status="completed",
                stories_found=len(clusters),
                stories_rejected=0,
                stories_restored=0,
                sources_checked=sources_checked,
                errors=errors,
            )
            return {
                "run_id": run_id,
                "dry_run": True,
                "sources_checked": sources_checked,
                "raw_articles": raw_count,
                "dropped_duplicates_or_seen": dropped_count,
                "clusters": clusters,
                "errors": errors,
            }

        # Live or mocked-client run: require API key only if no injected gemini_client.
        if gemini_client is None:
            assert api_key is not None
            limiter = RateLimiter(
                db=db,
                models=cfg.models,
                api_config=cfg.api,
                quota_reset_tz=cfg.quota_reset_timezone,
                run_id=run_id,
            )
            client = GeminiClient(api_key=api_key, config=cfg, rate_limiter=limiter)
        else:
            client = gemini_client
            limiter = getattr(client, "rate_limiter", None)

        # ---- Step 3: Loose Filter + Second Look ----
        step3_saved = db.load_checkpoint(run_id, "step3_filter") if resumed else None
        if step3_saved is not None:
            kept = [StoryCluster.model_validate(c) for c in step3_saved["kept"]]
            rejected = [StoryCluster.model_validate(c) for c in step3_saved["rejected"]]
            restored_count = int(step3_saved["restored_count"])
            logger.info("Loaded Step 3 checkpoint (%d kept, %d rejected).", len(kept), len(rejected))
        else:
            kept, rejected, restored_count = run_loose_filter(
                clusters,
                client,
                cfg.pipeline,
                rejected_csv_path=rejected_csv,
                errors=errors,
            )
            db.save_checkpoint(
                run_id,
                "step3_filter",
                {
                    "kept": [c.model_dump(mode="json") for c in kept],
                    "rejected": [c.model_dump(mode="json") for c in rejected],
                    "restored_count": restored_count,
                },
            )

        # ---- Step 4: Rank & Select Top N ----
        top_n = limit if limit is not None else cfg.pipeline.top_n_stories
        top_stories, also_seen = rank_and_select_stories(
            kept, cfg.ranking_weights, top_n=top_n, now=now_utc
        )

        # ---- Step 5: Full text extraction & corroboration ----
        step5_saved = db.load_checkpoint(run_id, "step5_enriched") if resumed else None
        if step5_saved is not None:
            top_stories = [StoryCluster.model_validate(c) for c in step5_saved["top_stories"]]
            logger.info("Loaded Step 5 checkpoint (%d enriched stories).", len(top_stories))
        else:
            enrich_stories(top_stories, cfg.http, cfg.pipeline, client=http_client, errors=errors, pool=pool)
            db.save_checkpoint(
                run_id,
                "step5_enriched",
                {"top_stories": [c.model_dump(mode="json") for c in top_stories]},
            )

        # ---- Step 6: Summaries + Quote Check ----
        step6_saved = db.load_checkpoint(run_id, "step6_summaries") if resumed else None
        if step6_saved is not None:
            summaries = {k: StorySummaryResult.model_validate(v) for k, v in step6_saved.items()}
            logger.info("Loaded Step 6 checkpoint (%d summaries).", len(summaries))
        else:
            summaries = summarize_stories(
                top_stories, client, cfg.pipeline, report_language=cfg.report_language
            )
            db.save_checkpoint(
                run_id,
                "step6_summaries",
                {k: v.model_dump(mode="json") for k, v in summaries.items()},
            )

        # ---- Step 7: Cross-check + Code Status Rules ----
        step7_saved = db.load_checkpoint(run_id, "step7_checked") if resumed else None
        if step7_saved is not None:
            checked = [CheckedStory.model_validate(c) for c in step7_saved]
            logger.info("Loaded Step 7 checkpoint (%d checked stories).", len(checked))
        else:
            try:
                checked = crosscheck_stories(
                    top_stories,
                    summaries,
                    client,
                    cfg.pipeline,
                    errors=errors,
                    report_language=cfg.report_language,
                    trusted_domains=cfg.trusted_domains,
                )
            except Exception as exc:
                msg = f"Cross-check stage failed completely (all stories marked UNCHECKED): {type(exc).__name__}: {exc}"
                logger.warning(msg)
                errors.append(msg)
                checked = []
                for s in top_stories:
                    st, reason = determine_story_status(s, None, crosscheck_ran=False)
                    checked.append(
                        CheckedStory(
                            story_id=s.story_id,
                            original_headline=s.canonical_title,
                            headline=s.canonical_title,
                            status=st,
                            status_reason=reason,
                            summary=summaries[s.story_id].summary,
                            why_it_matters=summaries[s.story_id].why_it_matters,
                            what_is_unknown=summaries[s.story_id].what_is_unknown,
                            claims=summaries[s.story_id].claims,
                            independent_source_count=s.independent_source_count,
                            source_urls=_collect_story_urls(s),
                            is_clickbait=s.is_clickbait,
                            partial_text=summaries[s.story_id].partial_text,
                            crosscheck_ran=False,
                            importance_score=s.importance_score,
                            rank_score=s.rank_score,
                        )
                    )
            db.save_checkpoint(
                run_id,
                "step7_checked",
                [c.model_dump(mode="json") for c in checked],
            )

        # ---- Steps 8 & 9: Final Report + Critic ----
        final_report, critic_notes = generate_and_critique_report(
            checked,
            client,
            report_language=cfg.report_language,
            errors=errors,
        )

        api_calls = db.get_api_call_counts_for_run(run_id)
        fallback_notes = list(limiter.fallback_notes) if limiter and hasattr(limiter, "fallback_notes") else []
        run_label = f"{date_str} ({slot.capitalize()})"
        second_sources = sum(1 for c in checked if c.independent_source_count >= 2)

        md_text = render_markdown_report(
            final_report,
            checked,
            also_seen,
            run_label=run_label,
            generated_at=local_now,
            sources_checked=sources_checked,
            stories_found=len(clusters),
            stories_rejected=len(rejected),
            stories_restored=restored_count,
            api_calls=api_calls,
            errors=errors,
            critic_notes=critic_notes,
            fallback_notes=fallback_notes,
            report_language=cfg.report_language,
            second_source_count=second_sources,
        )
        html_text = render_html_report(
            final_report,
            checked,
            also_seen,
            run_label=run_label,
            generated_at=local_now,
            sources_checked=sources_checked,
            stories_found=len(clusters),
            stories_rejected=len(rejected),
            stories_restored=restored_count,
            api_calls=api_calls,
            errors=errors,
            critic_notes=critic_notes,
            fallback_notes=fallback_notes,
            report_language=cfg.report_language,
            second_source_count=second_sources,
        )
        md_path, html_path = write_report_files(reports_dir, report_base, md_text, html_text)
        write_reader_data(
            reports_dir,
            report_base,
            final_report,
            checked,
            also_seen,
            date=date_str,
            slot=slot,
            generated_at=local_now,
            sources_checked=sources_checked,
            stories_found=len(clusters),
            errors=errors,
        )
        rebuild_reader_index(reports_dir)

        # Remember every story that was shown or rejected, with all of its URLs.
        if not is_test_run:
            for s in (*top_stories, *also_seen, *rejected):
                known = {a.normalized_url: a for a in (s.lead_article, *s.articles, *s.corroborating_sources)}
                for url, art in known.items():
                    is_lead = url == s.lead_article.normalized_url
                    db.mark_story_reported(
                        story_id=s.story_id if is_lead else story_id_for_article(art),
                        normalized_url=url,
                        canonical_title=s.canonical_title if is_lead else art.title,
                        content_hash=content_hash_for_cluster(s.articles),
                        run_id=run_id,
                        source_count=s.independent_source_count,
                    )
            db.prune_seen_stories(older_than=now_utc - timedelta(days=cfg.pipeline.seen_retention_days))

        db.finish_run(
            run_id,
            status="completed",
            stories_found=len(clusters),
            stories_rejected=len(rejected),
            stories_restored=restored_count,
            sources_checked=sources_checked,
            errors=[mask_secrets(e) for e in errors],
        )

        # The run is finished, so the saved article text is no longer needed.
        db.purge_checkpoints()

        logger.info("Report written: %s and %s", md_path.name, html_path.name)
        return {
            "run_id": run_id,
            "dry_run": False,
            "sources_checked": sources_checked,
            "stories_found": len(clusters),
            "stories_kept": len(kept),
            "stories_rejected": len(rejected),
            "stories_restored": restored_count,
            "top_stories_count": len(top_stories),
            "also_seen_count": len(also_seen),
            "md_path": md_path,
            "html_path": html_path,
            "rejected_csv": rejected_csv,
            "api_calls": api_calls,
            "errors": errors,
        }
