"""Configuration loading, validation, and strict project-directory sandboxing."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

PLACEHOLDER_KEY = "PASTE_YOUR_KEY_HERE"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ModelLimitConfig(BaseModel):
    model_id: str
    rpm: int = Field(gt=0)
    tpm: int = Field(gt=0)
    rpd: int = Field(gt=0)


class RoleModelConfig(ModelLimitConfig):
    fallbacks: list[ModelLimitConfig] = Field(default_factory=list)
    # How long the model may think. Empty means the model's own default, which can take minutes.
    thinking_level: Literal["", "minimal", "low", "medium", "high"] = ""


class ApiConfig(BaseModel):
    decisions_api_version: str = "v1beta"
    max_retries: int = Field(default=3, ge=0, le=10)
    base_backoff_seconds: float = Field(default=2.0, gt=0)
    max_backoff_seconds: float = Field(default=60.0, gt=0)
    timeout_seconds: float = Field(default=120.0, gt=0)
    max_server_retries: int = Field(default=2, ge=0, le=5)
    server_backoff_seconds: float = Field(default=8.0, gt=0)
    cooldown_seconds: float = Field(default=600.0, ge=0)


class PipelineConfig(BaseModel):
    initial_lookback_hours: int = Field(default=24, ge=1)
    lookback_overlap_hours: int = Field(default=6, ge=0, le=48)
    resume_max_age_hours: float = Field(default=3.0, gt=0)
    seen_retention_days: int = Field(default=30, ge=7)
    search_delay_seconds: float = Field(default=10.0, ge=0)
    second_source_window_hours: int = Field(default=72, ge=6, le=168)
    top_n_stories: int = Field(default=15, ge=1, le=100)
    junk_reject_threshold: float = Field(default=0.90, ge=0.0, le=1.0)
    bypass_source_count: int = Field(default=3, ge=1)
    filter_batch_target_tokens: int = Field(default=30000, ge=500)
    crosscheck_batch_size: int = Field(default=3, ge=1, le=10)
    max_extra_sources_per_story: int = Field(default=3, ge=1, le=10)
    min_hn_points: int = Field(default=100, ge=0)
    dedup_title_similarity: float = Field(default=0.62, ge=0.0, le=1.0)
    cluster_title_similarity: float = Field(default=0.42, ge=0.0, le=1.0)
    reprint_similarity_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    max_article_chars_for_llm: int = Field(default=12000, ge=500)
    max_source_chars_for_crosscheck: int = Field(default=6000, ge=500)
    max_json_retries: int = Field(default=1, ge=0, le=3)


class RankingWeights(BaseModel):
    importance: float = Field(default=4.0, ge=0.0)
    independent_sources: float = Field(default=2.5, ge=0.0)
    source_type: dict[str, float] = Field(
        default_factory=lambda: {
            "official": 3.0,
            "research": 2.2,
            "news": 1.8,
            "community": 1.0,
        }
    )
    freshness: float = Field(default=1.5, ge=0.0)
    clickbait_penalty: float = Field(default=0.0, ge=0.0)


class HttpConfig(BaseModel):
    user_agent: str
    timeout_seconds: float = Field(default=15.0, gt=0)
    max_download_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    max_redirects: int = Field(default=5, ge=0, le=10)
    respect_robots_txt: bool = True


class ScheduleConfig(BaseModel):
    morning_end_hour: int = Field(default=12, ge=1, le=23)
    afternoon_end_hour: int = Field(default=18, ge=1, le=23)


class PathsConfig(BaseModel):
    db_file: str = "news_agent.db"
    logs_dir: str = "logs"
    reports_dir: str = "reports"
    lock_file: str = ".run.lock"
    max_log_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    log_backup_count: int = Field(default=5, ge=1, le=20)


class AppConfig(BaseModel):
    report_language: str = "English"
    timezone: str = "Asia/Kolkata"
    quota_reset_timezone: str = "America/Los_Angeles"
    models: dict[str, RoleModelConfig]
    api: ApiConfig = Field(default_factory=ApiConfig)
    pipeline: PipelineConfig = Field(default_factory=PipelineConfig)
    ranking_weights: RankingWeights = Field(default_factory=RankingWeights)
    http: HttpConfig
    trusted_domains: list[str] = Field(default_factory=list)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)


class SourceConfig(BaseModel):
    name: str
    type: Literal["official", "research", "news", "community"]
    kind: Literal["rss", "arxiv_api", "hn_algolia"] = "rss"
    url: str
    enabled: bool = True
    primary_domain: str | None = None
    ai_filter_keywords: list[str] = Field(default_factory=list)
    min_points: int | None = None
    # Read only to find second sources for stories from the other feeds.
    corroborate_only: bool = False
    max_items: int = Field(default=40, ge=1, le=200)
    notes: str = ""

    @field_validator("url")
    @classmethod
    def validate_scheme(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError(f"Source URL must use http or https: {value!r}")
        return value


class SourcesFile(BaseModel):
    sources: list[SourceConfig]


def resolve_inside_project(rel_or_abs: str | Path, project_root: Path = PROJECT_ROOT) -> Path:
    """Resolve a path and enforce that it stays strictly inside project_root."""
    root = project_root.resolve()
    candidate = Path(rel_or_abs)
    resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Path escapes project directory: {resolved}") from exc
    return resolved


def load_config(project_root: Path = PROJECT_ROOT, config_path: Path | None = None) -> AppConfig:
    path = resolve_inside_project(config_path or (project_root / "config.yaml"), project_root)
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return AppConfig.model_validate(raw)


def load_sources(project_root: Path = PROJECT_ROOT, sources_path: Path | None = None) -> list[SourceConfig]:
    path = resolve_inside_project(sources_path or (project_root / "sources.yaml"), project_root)
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return SourcesFile.model_validate(raw).sources


def load_api_key(project_root: Path = PROJECT_ROOT, *, required: bool = True) -> str | None:
    """Load GEMINI_API_KEY from environment or local .env (never printing or logging it)."""
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key and env_key != PLACEHOLDER_KEY:
        return env_key

    env_file = resolve_inside_project(".env", project_root)
    if env_file.exists():
        # Do not override already-set environment variables (e.g. GitHub Actions secret).
        load_dotenv(dotenv_path=env_file, override=False)
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not env_key or env_key == PLACEHOLDER_KEY:
        if required:
            raise MissingApiKeyError(
                f"GEMINI_API_KEY is missing or still set to '{PLACEHOLDER_KEY}'. "
                f"Open {env_file} and replace '{PLACEHOLDER_KEY}' on the GEMINI_API_KEY= line "
                "with your Google AI Studio key (no quotes, no spaces)."
            )
        return None
    return env_key


class MissingApiKeyError(RuntimeError):
    """Raised when GEMINI_API_KEY is absent or left as the placeholder."""
