"""Thin, defensive wrapper around the official google-genai SDK.

* Structured output: response_schema (a Pydantic model) + response_mime_type=application/json.
* Retries with exponential backoff + jitter on 429/5xx; clear typed errors for the UI.
"""
from __future__ import annotations

import random
import time
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from config.settings import settings
from utils.helpers import get_logger

log = get_logger("gemini")
T = TypeVar("T", bound=BaseModel)


class GeminiError(RuntimeError):
    """Base class; message is safe to show to users."""


class GeminiAuthError(GeminiError): ...
class GeminiRateLimited(GeminiError): ...
class GeminiBadOutput(GeminiError): ...


class GeminiEngine:
    def __init__(self, api_key: str | None = None, model: str | None = None, client=None, max_retries: int = 4,
                 sleep=time.sleep):
        self.model = model or settings.gemini_model
        self.max_retries, self._sleep = max_retries, sleep
        if client is not None:
            self.client = client
        else:
            key = api_key or settings.gemini_api_key
            if not key:
                raise GeminiAuthError("GEMINI_API_KEY is not set. Add it to your .env file.")
            from google import genai
            self.client = genai.Client(api_key=key)

    def generate_structured(self, prompt: str, schema: type[T], system: str | None = None, temperature: float = 0.8) -> T:
        from google.genai import types
        cfg = types.GenerateContentConfig(system_instruction=system, temperature=temperature,
                                          response_mime_type="application/json", response_schema=schema)
        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.models.generate_content(model=self.model, contents=prompt, config=cfg)
                parsed = getattr(resp, "parsed", None)
                if isinstance(parsed, schema):
                    return parsed
                text = (getattr(resp, "text", None) or "").strip()
                if not text:
                    raise GeminiBadOutput("Gemini returned an empty response (possibly blocked by safety filters). Try rewording the input.")
                return schema.model_validate_json(text)
            except (ValidationError, GeminiBadOutput) as e:
                last = e
                log.warning("Bad model output (attempt %d): %s", attempt + 1, type(e).__name__)
                if attempt >= 1:  # one cheap re-try for malformed output, then give up
                    raise GeminiBadOutput("Gemini returned output that did not match the expected format. Please try again.") from e
            except Exception as e:  # noqa: BLE001
                code = getattr(e, "code", None) or getattr(e, "status", None)
                msg = str(e)
                if code in (401, 403) or "API key" in msg and "invalid" in msg.lower():
                    raise GeminiAuthError("Gemini rejected the API key. Check GEMINI_API_KEY.") from e
                if code == 404 or "not found" in msg.lower() and "model" in msg.lower():
                    raise GeminiError(f"Model '{self.model}' was not found. Update GEMINI_MODEL in .env (see Google AI Studio).") from e
                retryable = code in (429, 500, 502, 503, 504) or "RESOURCE_EXHAUSTED" in msg or "UNAVAILABLE" in msg
                if not retryable:
                    raise GeminiError(f"Gemini request failed: {type(e).__name__}") from e
                last = e
                if attempt == self.max_retries:
                    break
                wait = min(30, 2 ** attempt * 2) + random.random()
                log.warning("Gemini transient error %s; retry %d in %.1fs", code, attempt + 1, wait)
                self._sleep(wait)
        raise GeminiRateLimited("Gemini is rate-limited or temporarily unavailable. Wait a minute and retry "
                                "(free-tier quotas are small).") from last
