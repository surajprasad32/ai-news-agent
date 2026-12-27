"""Tests for RateLimiter: RPM/TPM, PT midnight reset, 429 waiting, daily quota fallback."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from news_agent.config import ApiConfig, ModelLimitConfig, RoleModelConfig
from news_agent.db import StateDB
from news_agent.rate_limiter import RateLimiter


class _Fake429Error(Exception):
    def __init__(self, msg: str, retry_after: float | None = None):
        super().__init__(msg)
        self.code = 429
        self.retry_after = retry_after


def _models() -> dict[str, RoleModelConfig]:
    return {
        "summary": RoleModelConfig(
            model_id="primary-model",
            rpm=2,
            tpm=1000,
            rpd=2,
            fallbacks=[ModelLimitConfig(model_id="fallback-model", rpm=5, tpm=1000, rpd=5)],
        )
    }


def test_429_triggers_waiting_and_respects_retry_delay(tmp_path: Path):
    slept: list[float] = []
    calls = 0

    def flaky_call(model_id: str) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise _Fake429Error("HTTP 429 RESOURCE_EXHAUSTED", retry_after=7.5)
        return "ok"

    with StateDB(tmp_path / "db.sqlite") as db:
        limiter = RateLimiter(
            db=db,
            models=_models(),
            api_config=ApiConfig(max_retries=3, base_backoff_seconds=1.0),
            sleep_fn=slept.append,
        )
        res, used, fb = limiter.execute("summary", 50, flaky_call)
    assert res == "ok"
    assert used == "primary-model"
    assert fb is False
    assert slept == [7.5]


def test_exhausted_daily_quota_switches_to_fallback_and_persists(tmp_path: Path):
    used_models: list[str] = []
    fixed_now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)

    with StateDB(tmp_path / "db.sqlite") as db:
        limiter = RateLimiter(
            db=db,
            models=_models(),
            api_config=ApiConfig(max_retries=1),
            now_fn=lambda: fixed_now,
            sleep_fn=lambda _: None,
        )
        for _ in range(3):
            _, used, _ = limiter.execute("summary", 50, lambda m: (used_models.append(m), "ok")[1])
        assert used_models == ["primary-model", "primary-model", "fallback-model"]
        assert any("fallback-model" in note for note in limiter.fallback_notes)

    # Re-open DB simulating process restart on the SAME Pacific day -> still uses fallback.
    with StateDB(tmp_path / "db.sqlite") as db:
        limiter2 = RateLimiter(
            db=db,
            models=_models(),
            api_config=ApiConfig(max_retries=1),
            now_fn=lambda: fixed_now,
            sleep_fn=lambda _: None,
        )
        _, used2, fb2 = limiter2.execute("summary", 50, lambda m: "ok")
        assert used2 == "fallback-model"
        assert fb2 is True

    # Next day in Pacific time -> resets back to primary.
    next_pt_day = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)  # 01:00 PST Dec 28
    with StateDB(tmp_path / "db.sqlite") as db:
        limiter3 = RateLimiter(
            db=db,
            models=_models(),
            api_config=ApiConfig(max_retries=1),
            now_fn=lambda: next_pt_day,
            sleep_fn=lambda _: None,
        )
        _, used3, fb3 = limiter3.execute("summary", 50, lambda m: "ok")
        assert used3 == "primary-model"
        assert fb3 is False
