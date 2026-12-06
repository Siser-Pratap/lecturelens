"""Phase 3: the one place that talks to the LLM (Google Gemini).

Swap providers by changing only this file. Settings come from backend/.env:
    LLM_API_KEY   your Gemini API key (required)
    LLM_MODEL     optional, defaults to DEFAULT_MODEL
"""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # fast (~1 s); larger models took 60 s+ in testing
TIMEOUT_MS = 60_000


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


def ask_llm(prompt: str, temperature: float = 0.2) -> str:
    """Send one prompt, get the text reply back."""
    from google.genai import types

    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    try:
        response = _client().models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=temperature),
        )
    except LLMError:
        raise
    except Exception as exc:  # network errors, quota, bad model name, ...
        raise LLMError(f"The AI service failed ({type(exc).__name__}). Please try again.") from exc

    text = (response.text or "").strip()
    if not text:
        raise LLMError("The AI service returned an empty answer. Please try again.")
    return text
