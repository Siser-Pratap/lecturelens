"""Phase 3: the one place that talks to the LLM (Google Gemini).

Swap providers by changing only this file. Settings come from backend/.env:
    LLM_API_KEY   your Gemini API key (required)
    LLM_MODEL     optional, defaults to DEFAULT_MODEL
"""

import os
import time
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # fast (~1 s); larger models took 60 s+ in testing
TIMEOUT_MS = 60_000
RETRY_CODES = {429, 500, 503}  # rate limit / temporary server trouble
RETRY_DELAYS = [2, 6]  # seconds to wait before each retry


class LLMError(Exception):
    """Raised with a user-friendly message when the LLM call fails."""


@lru_cache(maxsize=1)
def _client():
    from google import genai
    from google.genai import types

    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LLMError("No LLM API key configured. Add LLM_API_KEY to backend/.env.")
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))


def _friendly_message(exc: Exception, model: str) -> str:
    """Turn an SDK error into something a student (or the developer) can act on."""
    code, text = getattr(exc, "code", None), str(exc)
    if code == 429:
        return "The AI service is busy or the free quota is used up. Wait a minute and try again."
    if code in (401, 403) or "API key not valid" in text:
        return "The AI service rejected the API key. Check LLM_API_KEY in backend/.env."
    if code == 404:
        return f"The AI model '{model}' isn't available. Set LLM_MODEL in backend/.env to another model."
    if "timeout" in type(exc).__name__.lower() or "timed out" in text.lower():
        return "The AI service took too long to answer. Please try again."
    return f"The AI service failed ({type(exc).__name__}). Please try again."


def ask_llm(prompt: str, temperature: float = 0.2, json_mode: bool = False) -> str:
    """Send one prompt, get the text reply back.

    json_mode=True asks the model to reply with JSON only (used for the quiz).
    Rate-limit and temporary server errors are retried a couple of times.
    """
    from google.genai import types

    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    config = types.GenerateContentConfig(
        temperature=temperature,
        response_mime_type="application/json" if json_mode else None,
    )
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            response = _client().models.generate_content(model=model, contents=prompt, config=config)
            break
        except LLMError:
            raise
        except Exception as exc:  # network errors, quota, bad model name, ...
            if getattr(exc, "code", None) in RETRY_CODES and attempt < len(RETRY_DELAYS):
                time.sleep(RETRY_DELAYS[attempt])
                continue
            raise LLMError(_friendly_message(exc, model)) from exc

    text = (response.text or "").strip()
    if not text:
        raise LLMError("The AI service returned an empty answer. Please try again.")
    return text
