"""Single OpenAI-compatible LLM adapter (stdlib only, urllib).

Used by the optional BYOK answer synthesis and the optional non-extractive
distill backends.  Never logs or echoes API keys.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class LLMError(RuntimeError):
    """Sanitised LLM adapter error (no keys, no response bodies)."""


def llm_configured(cfg: dict[str, Any]) -> bool:
    return bool(str(cfg.get("llm_base_url") or "").strip() and str(cfg.get("llm_model") or "").strip())


def _api_key(cfg: dict[str, Any]) -> str:
    env_name = str(cfg.get("llm_api_key_env") or "").strip()
    if not env_name:
        return ""
    return os.environ.get(env_name, "")


def chat_completion(cfg: dict[str, Any], messages: list[dict[str, str]], *,
                    temperature: float = 0.1, max_tokens: int | None = None) -> str:
    """POST {llm_base_url}/chat/completions and return choices[0].message.content."""
    if not llm_configured(cfg):
        raise LLMError("LLM is not configured (set llm_base_url and llm_model)")
    base = str(cfg.get("llm_base_url") or "").strip().rstrip("/")
    url = base + "/chat/completions"
    payload: dict[str, Any] = {
        "model": str(cfg.get("llm_model") or "").strip(),
        "messages": messages,
        "temperature": float(temperature),
    }
    if max_tokens is not None:
        payload["max_tokens"] = int(max_tokens)
    headers = {"Content-Type": "application/json"}
    key = _api_key(cfg)
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers, method="POST",
    )
    timeout = float(cfg.get("llm_timeout_sec") or 30)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise LLMError(f"LLM endpoint returned HTTP {e.code}") from None
    except Exception as e:  # URLError, timeout, etc. — never include the key
        reason = str(getattr(e, "reason", e))
        if key:
            reason = reason.replace(key, "***")
        raise LLMError(f"LLM request failed ({type(e).__name__}): {reason[:200]}") from None
    try:
        data = json.loads(body)
        content = data["choices"][0]["message"]["content"]
    except Exception:
        raise LLMError("LLM response was not a valid OpenAI-compatible chat completion") from None
    if not isinstance(content, str):
        raise LLMError("LLM returned an empty message")
    return content
