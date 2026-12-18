"""Call Kaggle's OpenAI-compatible Model Proxy."""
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
        raise RuntimeError("MODEL_PROXY_API_KEY is missing. Kaggle authentication did not complete.")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

def _base_url() -> str:
    base = os.getenv("MODEL_PROXY_URL", "").strip().rstrip("/")
    if not base:
        raise RuntimeError("MODEL_PROXY_URL is missing from .env.proxy.")
    return base

def _choose_model() -> str:
    configured = os.getenv("CHAT_MODEL", "").strip() or os.getenv("LLM_DEFAULT", "").strip()
    if configured:
        return configured
    try:
        response = requests.get(f"{_base_url()}/openapi/v1/models", headers=_headers(), timeout=30)
        response.raise_for_status()
        items = response.json().get("data", [])
        ids = [str(item.get("id", "")) for item in items if item.get("id")]
        for model_id in ids:
            if "flash" in model_id.lower():
                return model_id
        if ids:
            return ids[0]
    except Exception:
        pass
    return "google/gemini-3.8-flash"

def ask(messages: list[dict[str, str]], system: str | None = None) -> tuple[str, str]:
    model = _choose_model()
    payload: dict[str, Any] = {"model": model, "messages": []}
    if system:
        payload["messages"].append({"role": "system", "content": system})
    payload["messages"].extend(messages)
    response = requests.post(f"{_base_url()}/openapi/v1/chat/completions",headers=_headers(),json=payload,timeout=TIMEOUT)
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
    return answer, str(data.get("model") or model)

if __name__ == "__main__":
    answer, model = ask([{"role": "user", "content": "Say hello in Hebrew."}])
    print(f"[{model}] {answer}")
