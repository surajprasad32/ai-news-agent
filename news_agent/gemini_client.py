"""Official google-genai SDK wrapper with rate limiting, Pydantic validation, and zero tools."""

from __future__ import annotations

import logging
from typing import Any, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from news_agent.config import AppConfig
from news_agent.rate_limiter import RateLimiter
from news_agent.security import mask_secrets, register_secret

logger = logging.getLogger("news_agent.gemini")

T = TypeVar("T", bound=BaseModel)


class GeminiClient:
    """Thin, safe wrapper around the official google-genai Client.

    - Sends API key only via the official SDK over HTTPS (header `x-goog-api-key`, never URL).
    - Exposes NO tools, NO function calling, NO code execution.
    - Uses separate v1beta client for `client.decisions.create` (gemini-decision-2).
    - Validates all generative responses with Pydantic and retries once on invalid JSON.
    """

    def __init__(
        self,
        api_key: str,
        config: AppConfig,
        rate_limiter: RateLimiter,
        *,
        sdk_client: Any | None = None,
        decisions_client: Any | None = None,
    ):
        register_secret(api_key)
        self.config = config
        self.rate_limiter = rate_limiter
        timeout_ms = int(config.api.timeout_seconds * 1000)

        # Standard client for generate_content and models.list
        self._client = sdk_client or genai.Client(
            api_key=api_key,
            http_options={"timeout": timeout_ms},
        )
        # Decisions API requires v1beta
        self._decisions_client = decisions_client or genai.Client(
            api_key=api_key,
            http_options={
                "api_version": config.api.decisions_api_version,
                "timeout": timeout_ms,
            },
        )

    def list_available_models(self) -> set[str]:
        """List model IDs accessible to the configured API key (normalized without 'models/' prefix)."""
        names: set[str] = set()
        for model in self._client.models.list():
            raw = getattr(model, "name", "") or ""
            if raw.startswith("models/"):
                raw = raw[len("models/") :]
            if raw:
                names.add(raw)
        return names

    def decision_model_works(self) -> bool:
        """Decision models are missing from the model list, so ask one tiny question instead."""
        answers = self.decide(
            role="filter",
            input_text="The sky is blue.",
            questions={"ok": {"type": "noul", "instructions": "Does the text mention a color?"}},
        )
        return "ok" in answers

    def decide(
        self,
        *,
        role: str,
        input_text: str,
        questions: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """Call the Gemini Decisions API (zero output tokens) via rate limiter."""
        est_text = input_text + " " + str(questions)
        est_tokens = self.rate_limiter.estimate_tokens(est_text)

        def _invoke(model_id: str) -> Any:
            return self._decisions_client.decisions.create(
                model=model_id,
                input=input_text,
                questions=questions,
            )

        result, used_model, _ = self.rate_limiter.execute(role, est_tokens, _invoke)
        logger.debug("Decisions call succeeded on model '%s' (%d questions)", used_model, len(questions))
        return dict(getattr(result, "answers", {}) or {})

    def generate_structured(
        self,
        *,
        role: str,
        prompt: str,
        response_model: type[T],
        system_instruction: str = "",
    ) -> T:
        """Call generate_content with strict Pydantic JSON schema (NO tools/code execution).

        Retries up to `config.pipeline.max_json_retries` times on invalid JSON/schema output.
        """
        max_json_retries = self.config.pipeline.max_json_retries
        est_tokens = self.rate_limiter.estimate_tokens(system_instruction + "\n" + prompt) + 500
        last_error: Exception | None = None
        level = self.config.models[role].thinking_level

        for attempt in range(max_json_retries + 1):
            active_prompt = prompt
            if attempt > 0:
                active_prompt = (
                    prompt
                    + "\n\nIMPORTANT: Your previous response was not valid JSON matching the required schema. "
                    "Return ONLY valid JSON matching the schema with no extra text."
                )

            def _invoke(model_id: str) -> Any:
                cfg = types.GenerateContentConfig(
                    system_instruction=system_instruction or None,
                    response_mime_type="application/json",
                    response_schema=response_model,
                    # Temperature is left at its default, as Google advises for Gemini 3 and later.
                    thinking_config=types.ThinkingConfig(thinking_level=level.upper()) if level else None,
                    # Explicitly no tools, no function calling, no code execution.
                )
                return self._client.models.generate_content(
                    model=model_id,
                    contents=active_prompt,
                    config=cfg,
                )

            response, used_model, _ = self.rate_limiter.execute(role, est_tokens, _invoke)
            raw_text = getattr(response, "text", None) or ""
            try:
                parsed = response_model.model_validate_json(raw_text)
                logger.debug("Structured call succeeded on model '%s' (%s)", used_model, response_model.__name__)
                return parsed
            except (ValidationError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "Invalid JSON from model '%s' for %s (attempt %d/%d): %s",
                    used_model,
                    response_model.__name__,
                    attempt + 1,
                    max_json_retries + 1,
                    mask_secrets(str(exc))[:300],
                )
                continue

        raise ValueError(
            f"Model returned invalid JSON for {response_model.__name__} after {max_json_retries + 1} attempts: "
            f"{mask_secrets(str(last_error))[:300]}"
        )
