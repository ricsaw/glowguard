"""Thin, defensive wrapper around the Anthropic API. Everything that calls Claude goes through here so there is one
place for client setup, timeouts, JSON parsing, and usage stats. Nothing in this module decides anything safety-related."""
from __future__ import annotations
import json
import re
import threading
from functools import lru_cache

from . import config

_lock = threading.Lock()
stats = {"requests": 0, "ok": 0, "errors": 0, "rejected": 0, "cache_hits": 0, "last_error": None}


def bump(key: str, n: int = 1) -> None:
    with _lock:
        stats[key] += n


def record_error(e: Exception) -> None:
    with _lock:
        stats["errors"] += 1
        stats["last_error"] = f"{type(e).__name__}: {str(e)[:200]}"


def available() -> bool:
    return bool(config.ANTHROPIC_API_KEY) and config.LLM_ENABLED


@lru_cache(maxsize=1)
def get_client():
    import anthropic
    return anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=config.LLM_TIMEOUT, max_retries=1)


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def extract_json(text: str) -> dict:
    """Models sometimes wrap JSON in code fences or add a sentence around it; accept both."""
    t = _FENCE.sub("", text.strip())
    try:
        obj = json.loads(t)
    except Exception:
        i, j = t.find("{"), t.rfind("}")
        if i == -1 or j <= i:
            raise ValueError("no JSON object in model output")
        obj = json.loads(t[i:j + 1])
    if not isinstance(obj, dict):
        raise ValueError("model output JSON is not an object")
    return obj


def complete_json(system: str, payload: dict, max_tokens: int | None = None) -> dict:
    bump("requests")
    msg = get_client().messages.create(
        model=config.LLM_MODEL, max_tokens=max_tokens or config.LLM_MAX_TOKENS, system=system,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}])
    text = "".join(getattr(b, "text", "") for b in msg.content)
    out = extract_json(text)
    bump("ok")
    return out


def ping() -> dict:
    """Tiny call to confirm the key + model work (POST /api/llm/check)."""
    if not config.ANTHROPIC_API_KEY:
        return {"ok": False, "model": config.LLM_MODEL, "error": "ANTHROPIC_API_KEY is not set"}
    if not config.LLM_ENABLED:
        return {"ok": False, "model": config.LLM_MODEL, "error": "GLOWGUARD_LLM_ENABLED=0"}
    try:
        msg = get_client().messages.create(model=config.LLM_MODEL, max_tokens=16,
                                           messages=[{"role": "user", "content": "Reply with the single word: ok"}])
        return {"ok": True, "model": config.LLM_MODEL, "reply": "".join(getattr(b, "text", "") for b in msg.content)[:40]}
    except Exception as e:
        record_error(e)
        return {"ok": False, "model": config.LLM_MODEL, "error": f"{type(e).__name__}: {str(e)[:200]}"}
