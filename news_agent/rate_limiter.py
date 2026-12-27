"""Shared per-model RPM, TPM, and RPD rate limiter backed by SQLite."""

from __future__ import annotations

import logging
import re
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable
from zoneinfo import ZoneInfo

from news_agent.config import ApiConfig, ModelLimitConfig, RoleModelConfig
from news_agent.db import StateDB

logger = logging.getLogger("news_agent.rate_limiter")

_RETRY_DELAY_RE = re.compile(r"retry(?:_delay|Delay| after)['\"]?\s*[:=]?\s*['\"]?(\d+(?:\.\d+)?)\s*s?", re.I)


class QuotaExhaustedError(RuntimeError):
    """Raised when a role's primary model and all fallbacks have exhausted daily quota."""


@dataclass
class _WindowEntry:
    timestamp: float
    tokens: int


@dataclass
class RateLimiter:
    """Tracks RPM/TPM in-memory (60s sliding window) and RPD persistently in SQLite."""

    db: StateDB
    models: dict[str, RoleModelConfig]
    api_config: ApiConfig
    quota_reset_tz: str = "America/Los_Angeles"
    clock: Callable[[], float] = time.monotonic
    now_fn: Callable[[], datetime] = field(default=lambda: datetime.now(ZoneInfo("UTC")))
    sleep_fn: Callable[[float], None] = time.sleep
    run_id: str | None = None
    _windows: dict[str, deque[_WindowEntry]] = field(default_factory=dict)
    fallback_notes: list[str] = field(default_factory=list)
    _down_until: dict[str, float] = field(default_factory=dict)

    def current_quota_date(self) -> str:
        """Daily quotas reset at midnight Pacific time."""
        tz = ZoneInfo(self.quota_reset_tz)
        return self.now_fn().astimezone(tz).strftime("%Y-%m-%d")

    @staticmethod
    def estimate_tokens(text: str) -> int:
        # Conservative approximation (~3.5 chars per token + small overhead).
        return max(16, int(len(text) / 3.5) + 32)

    def _prune_window(self, model_id: str, now: float) -> deque[_WindowEntry]:
        q = self._windows.setdefault(model_id, deque())
        cutoff = now - 60.0
        while q and q[0].timestamp <= cutoff:
            q.popleft()
        return q

    def _has_daily_quota(self, limit: ModelLimitConfig) -> bool:
        quota_date = self.current_quota_date()
        used_req, _ = self.db.get_daily_usage(quota_date, limit.model_id)
        return used_req < limit.rpd

    def _select_model(self, role: str, unavailable: frozenset[str] | set[str] = frozenset()) -> tuple[ModelLimitConfig, bool]:
        role_cfg = self.models[role]
        candidates: list[tuple[ModelLimitConfig, bool]] = [(role_cfg, False)]
        for fb in role_cfg.fallbacks:
            candidates.append((fb, True))

        # Skip models that just failed, unless nothing else is left.
        now = self.clock()
        resting = {m for m, until in self._down_until.items() if until > now}
        if any(c.model_id not in unavailable | resting and self._has_daily_quota(c) for c, _ in candidates):
            unavailable = unavailable | resting

        for cfg, is_fallback in candidates:
            if cfg.model_id not in unavailable and self._has_daily_quota(cfg):
                if is_fallback:
                    why = "was not responding" if role_cfg.model_id in unavailable else "daily quota exhausted"
                    note = (
                        f"Role '{role}': primary model '{role_cfg.model_id}' {why}; "
                        f"switched to fallback '{cfg.model_id}'."
                    )
                    if note not in self.fallback_notes:
                        self.fallback_notes.append(note)
                        logger.warning(note)
                return cfg, is_fallback

        raise QuotaExhaustedError(
            f"Daily quota exhausted for role '{role}' (primary '{role_cfg.model_id}' and all fallbacks)."
        )

    def _wait_for_minute_window(self, limit: ModelLimitConfig, estimated_tokens: int) -> None:
        """Sleep only as long as needed to stay strictly under RPM and TPM limits."""
        if estimated_tokens > limit.tpm:
            raise ValueError(
                f"Estimated request size ({estimated_tokens} tokens) exceeds TPM limit ({limit.tpm}) "
                f"for model '{limit.model_id}'."
            )
        while True:
            now = self.clock()
            q = self._prune_window(limit.model_id, now)
            used_rpm = len(q)
            used_tpm = sum(e.tokens for e in q)
            if used_rpm < limit.rpm and (used_tpm + estimated_tokens) <= limit.tpm:
                return
            if not q:
                return
            wait_seconds = max(0.05, (q[0].timestamp + 60.0) - now + 0.05)
            logger.info(
                "Rate limiter waiting %.2fs for model '%s' (RPM %d/%d, TPM %d/%d)",
                wait_seconds,
                limit.model_id,
                used_rpm,
                limit.rpm,
                used_tpm,
                limit.tpm,
            )
            self.sleep_fn(wait_seconds)

    def _record_usage(self, model_id: str, role: str, tokens: int, *, success: bool, fallback_used: bool) -> None:
        now = self.clock()
        q = self._prune_window(model_id, now)
        q.append(_WindowEntry(timestamp=now, tokens=tokens))
        quota_date = self.current_quota_date()
        self.db.record_daily_usage(quota_date, model_id, tokens)
        self.db.log_api_call(
            run_id=self.run_id,
            model_id=model_id,
            role=role,
            tokens_estimated=tokens,
            success=success,
            fallback_used=fallback_used,
        )

    def _mark_daily_exhausted(self, limit: ModelLimitConfig) -> None:
        quota_date = self.current_quota_date()
        used_req, _ = self.db.get_daily_usage(quota_date, limit.model_id)
        missing = max(0, limit.rpd - used_req)
        for _ in range(missing):
            self.db.record_daily_usage(quota_date, limit.model_id, 0)

    def execute(
        self,
        role: str,
        estimated_tokens: int,
        call_fn: Callable[[str], Any],
    ) -> tuple[Any, str, bool]:
        """Run call_fn(model_id) respecting RPM/TPM/RPD, 429 retry delays, and fallbacks.

        Returns (result, model_id_used, fallback_used).
        """
        unavailable: set[str] = set()
        last_error: Exception | None = None
        while True:
            try:
                limit, fallback_used = self._select_model(role, unavailable)
            except QuotaExhaustedError:
                if last_error is not None:
                    raise last_error
                raise
            attempt = 0
            while True:
                if not self._has_daily_quota(limit):
                    break  # Re-select to switch to fallback
                self._wait_for_minute_window(limit, estimated_tokens)
                try:
                    result = call_fn(limit.model_id)
                    self._record_usage(
                        limit.model_id,
                        role,
                        estimated_tokens,
                        success=True,
                        fallback_used=fallback_used,
                    )
                    return result, limit.model_id, fallback_used
                except Exception as exc:
                    self._record_usage(
                        limit.model_id,
                        role,
                        estimated_tokens,
                        success=False,
                        fallback_used=fallback_used,
                    )
                    if is_daily_quota_error(exc):
                        logger.warning(
                            "Server reported daily quota exhausted for model '%s'; trying fallback.",
                            limit.model_id,
                        )
                        self._mark_daily_exhausted(limit)
                        break  # Try fallback in outer loop

                    limited = is_rate_limit_error(exc)
                    if limited or is_transient_error(exc):
                        if limited:
                            allowed, base, reason = self.api_config.max_retries, self.api_config.base_backoff_seconds, "Rate limit"
                        elif is_timeout_error(exc):
                            # A call that already used its full time will rarely work the third time.
                            allowed, base, reason = 1, self.api_config.base_backoff_seconds, "Timeout"
                        else:
                            allowed, base, reason = (
                                self.api_config.max_server_retries,
                                self.api_config.server_backoff_seconds,
                                "Server busy",
                            )
                        if attempt >= allowed:
                            last_error = exc
                            unavailable.add(limit.model_id)
                            self._down_until[limit.model_id] = self.clock() + self.api_config.cooldown_seconds
                            break  # Try fallback in outer loop
                        delay = extract_retry_delay_seconds(exc)
                        if delay is None:
                            delay = base * (2 ** attempt)
                        delay = min(delay, self.api_config.max_backoff_seconds)
                        attempt += 1
                        logger.warning(
                            "%s on model '%s' (retry %d/%d); sleeping %.2fs.",
                            reason, limit.model_id, attempt, allowed, delay,
                        )
                        self.sleep_fn(delay)
                        continue
                    raise


def is_rate_limit_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code == 429:
        return True
    resp = getattr(exc, "response", None)
    if resp is not None and getattr(resp, "status_code", None) == 429:
        return True
    msg = str(exc).lower()
    return "429" in msg or "resource_exhausted" in msg or "rate limit" in msg or "too many requests" in msg


def _error_names(exc: Exception) -> set[str]:
    """Class names, because the Google SDK raises its own copy of the httpx errors (httpx2)."""
    return {cls.__name__ for cls in type(exc).__mro__}


def is_timeout_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return code == 504 or isinstance(exc, TimeoutError) or "TimeoutException" in _error_names(exc)


def is_transient_error(exc: Exception) -> bool:
    """Server overload, timeouts and dropped connections, which usually pass after a short wait."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (500, 502, 503, 504):
        return True
    return is_timeout_error(exc) or isinstance(exc, ConnectionError) or "TransportError" in _error_names(exc)


def is_daily_quota_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "perday" in msg
        or "per_day" in msg
        or "daily quota" in msg
        or "requests per day" in msg
        or "quota exceeded for metric" in msg and "day" in msg
    )


def extract_retry_delay_seconds(exc: Exception) -> float | None:
    """Extract Retry-After header or Google RetryInfo delay if present."""
    resp = getattr(exc, "response", None)
    if resp is not None:
        headers = getattr(resp, "headers", None) or {}
        for key in ("retry-after", "Retry-After"):
            if key in headers:
                try:
                    return max(0.0, float(headers[key]))
                except (TypeError, ValueError):
                    pass

    retry_after = getattr(exc, "retry_after", None)
    if retry_after is not None:
        try:
            return max(0.0, float(retry_after))
        except (TypeError, ValueError):
            pass

    details = getattr(exc, "details", None)
    if details:
        match = _RETRY_DELAY_RE.search(str(details))
        if match:
            try:
                return max(0.0, float(match.group(1)))
            except ValueError:
                pass

    match = _RETRY_DELAY_RE.search(str(exc))
    if match:
        try:
            return max(0.0, float(match.group(1)))
        except ValueError:
            pass
    return None
