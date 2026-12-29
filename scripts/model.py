"""Call Kaggle Model Proxy using credentials refreshed by GitHub Actions."""
from __future__ import annotations
import os
from pathlib import Path
from typing import Any
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.proxy", override=True)
TIMEOUT = (20, 180)

def _headers() -> dict[str, str]:
    key = os.getenv("MODEL_PROXY_API_KEY", "").strip()
    if not key:
        raise RuntimeError("MODEL_PROXY_API_KEY is missing. GitHub Actions must refresh Kaggle Model Proxy credentials.")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

def _base_url() -> str:
    base = os.getenv("MODEL_PROXY_URL", "").strip().rstrip("/")
    if not base:
        raise RuntimeError("MODEL_PROXY_URL is missing from .env.proxy.")
    return base

def list_models() -> list[str]:
    available = [item.strip() for item in os.getenv("LLMS_AVAILABLE", "").split(",") if item.strip()]
    if not available:
        raise RuntimeError("Kaggle Model Proxy did not provide LLMS_AVAILABLE during credential refresh.")
    return available

def choose_model(requested: str | None = None) -> str:
    available = list_models()
    if requested:
        if requested not in available:
            raise ValueError(f"Requested model '{requested}' is not available. Available IDs: {', '.join(available)}")
        return requested
    configured = os.getenv("CHAT_MODEL", "").strip()
    if configured in available:
        return configured
    default = os.getenv("LLM_DEFAULT", "").strip()
    if default in available:
        return default
    return next((m for m in available if "flash" in m.lower()), available[0])

def ask(messages: list[dict[str, str]], system: str | None = None, model: str | None = None) -> tuple[str, str]:
    selected = choose_model(model)
    payload: dict[str, Any] = {"model": selected, "messages": []}
    if system:
        payload["messages"].append({"role": "system", "content": system})
    payload["messages"].extend(messages)
    response = requests.post(f"{_base_url()}/openapi/v1/chat/completions", headers=_headers(), json=payload, timeout=TIMEOUT)
    if not response.ok:
        detail = response.text[:1200]
        secret = os.getenv("MODEL_PROXY_API_KEY", "")
        if secret:
            detail = detail.replace(secret, "***")
        raise RuntimeError(f"Model Proxy returned HTTP {response.status_code}: {detail}")
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"Model Proxy returned no choices: {str(data)[:500]}")
    content = choices[0].get("message", {}).get("content", "")
    if isinstance(content, list):
        content = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    answer = str(content).strip()
    if not answer:
        raise RuntimeError("The model returned an empty response.")
    return answer, str(data.get("model") or selected)

if __name__ == "__main__":
    answer, used = ask([{"role": "user", "content": "Say hello in Hebrew."}])
    print(f"[{used}] {answer}")
