"""
JOB SeArCh — Shared LLM Client
Consolidates Groq (primary) -> Gemini (fallback) client initialization,
request timeouts, bounded 429/transient retries, structured JSON mode,
and safe response text extraction.
"""

import logging
import os
import sys
import threading
import time
from typing import Any

# Ensure backend root is on sys.path when imported from subpackages
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from config import Config

logger = logging.getLogger(__name__)

_client_lock = threading.Lock()
_groq_client: Any = None
_gemini_client: Any = None
_UNSET = object()

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_RETRYABLE_TOKENS = (
    "429",
    "rate limit",
    "rate_limit",
    "too many requests",
    "resource_exhausted",
    "temporarily unavailable",
    "timed out",
    "timeout",
)


def get_groq_client():
    """Thread-safe lazy initialization for the Groq client."""
    global _groq_client
    if _groq_client is None and Config.GROQ_API_KEY:
        with _client_lock:
            if _groq_client is None and Config.GROQ_API_KEY:
                from groq import Groq

                _groq_client = Groq(api_key=Config.GROQ_API_KEY, timeout=30.0)
    return _groq_client


def get_gemini_client():
    """Thread-safe lazy initialization for the Google Gemini client."""
    global _gemini_client
    if _gemini_client is None and Config.GEMINI_API_KEY:
        with _client_lock:
            if _gemini_client is None and Config.GEMINI_API_KEY:
                from google import genai

                _gemini_client = genai.Client(api_key=Config.GEMINI_API_KEY)
    return _gemini_client


def _is_retryable_error(exc: Exception) -> bool:
    """Return True for HTTP 429 rate-limit and transient network/server errors."""
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status in _RETRYABLE_STATUS_CODES:
        return True
    msg = str(exc).lower()
    return any(token in msg for token in _RETRYABLE_TOKENS)


def _execute_with_retry(fn, *, max_retries: int, base_delay: float):
    """Execute a provider call with bounded exponential backoff on 429/transient errors."""
    for attempt in range(max_retries + 1):
        try:
            return fn()
        except Exception as exc:
            if attempt < max_retries and _is_retryable_error(exc):
                sleep_s = base_delay * (2 ** attempt)
                time.sleep(sleep_s)
                continue
            raise


def extract_gemini_text(response: Any) -> str:
    """Safely extract and strip text from a Gemini response (handles None/blocked candidates)."""
    if response is None:
        return ""
    try:
        text = getattr(response, "text", None)
    except Exception:
        text = None
    return (text or "").strip()


def call_llm(
    prompt: str,
    *,
    system_prompt: str = "",
    temperature: float = 0.2,
    max_tokens: int = 600,
    json_mode: bool = False,
    timeout: float = 30.0,
    max_retries: int = 2,
    base_delay: float = 0.5,
    groq_client: Any = _UNSET,
    gemini_client: Any = _UNSET,
) -> str:
    """
    Call Groq (primary) or Gemini (fallback) with bounded retries and timeouts.

    Explicitly passing ``groq_client=None`` or ``gemini_client=None`` skips that
    provider (useful for deterministic testing).
    """
    groq = get_groq_client() if groq_client is _UNSET else groq_client
    if groq is not None:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict[str, Any] = {
            "model": Config.GROQ_MODEL,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "timeout": timeout,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            resp = _execute_with_retry(
                lambda: groq.chat.completions.create(**kwargs),
                max_retries=max_retries,
                base_delay=base_delay,
            )
            choices = getattr(resp, "choices", None) or []
            if choices:
                content = getattr(choices[0].message, "content", None) or ""
                return content.strip()
        except Exception as exc:
            logger.warning("[LLMClient] Groq evaluation failed, trying fallback: %s", exc)

    gemini = get_gemini_client() if gemini_client is _UNSET else gemini_client
    if gemini is not None:
        from google.genai import types

        cfg_kwargs: dict[str, Any] = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
            "http_options": types.HttpOptions(timeout=max(1, int(timeout * 1000))),
        }
        if system_prompt:
            cfg_kwargs["system_instruction"] = system_prompt
        if json_mode:
            cfg_kwargs["response_mime_type"] = "application/json"

        config = types.GenerateContentConfig(**cfg_kwargs)
        try:
            response = _execute_with_retry(
                lambda: gemini.models.generate_content(
                    model=Config.LLM_MODEL,
                    contents=prompt,
                    config=config,
                ),
                max_retries=max_retries,
                base_delay=base_delay,
            )
            return extract_gemini_text(response)
        except Exception as exc:
            logger.warning("[LLMClient] Gemini evaluation failed: %s", exc)

    return ""
