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
    # Kaggle's init command provides the model IDs allowed by this short-lived token.
    available = [
        item.strip()
        for item in os.getenv("LLMS_AVAILABLE", "").split(",")
        if item.strip()
    ]
    if not available:
        raise RuntimeError(
            "Kaggle did not provide LLMS_AVAILABLE. "
            "Credential setup must run 'kaggle benchmarks init' successfully."
        )

    configured = os.getenv("CHAT_MODEL", "").strip()
    if configured:
        if configured not in available:
            raise RuntimeError(
                f"CHAT_MODEL '{configured}' is not in this token's available model list. "
                f"Available IDs: {', '.join(available)}"
            )
        return configured

    default = os.getenv("LLM_DEFAULT", "").strip()
    if default and default in available:
        return default

    # Choose only from the exact IDs Kaggle authorized for this token.
    for model_id in available:
        if "flash" in model_id.lower():
            return model_id
    return available[0]


def ask(messages: list[dict[str, str]], system: str | None = None) -> tuple[str, str]:
    model = _choose_model()
    payload: dict[str, Any] = {"model": model, "messages": []}
    if system:
        payload["messages"].append({"role": "system", "content": system})
    payload["messages"].extend(messages)
    response = requests.post(
        f"{_base_url()}/openapi/v1/chat/completions",
        headers=_headers(),
        json=payload,
        timeout=TIMEOUT,
    )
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
        content = "\n".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        )
    answer = str(content).strip()
    if not answer:
        raise RuntimeError("The model returned an empty response.")
    return answer, str(data.get("model") or model)


if __name__ == "__main__":
    answer, model = ask([{"role": "user", "content": "Say hello in Hebrew."}])
    print(f"[{model}] {answer}")
