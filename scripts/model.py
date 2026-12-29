"""Kaggle Model Proxy client with an isolated Bash tool for agentic turns."""
from __future__ import annotations
import json
import os
import subprocess
from pathlib import Path
from typing import Any
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.proxy", override=True)
TIMEOUT = (20, 180)
MAX_TOOL_ROUNDS = 8
MAX_BASH_OUTPUT = 12000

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

def _bash(command: str) -> str:
    if os.getenv("BASH_ENABLED") != "1":
        return "Bash is unavailable in this session: the isolated container did not start."
    if not command.strip():
        return "No command supplied."
    if len(command) > 8000:
        return "Command rejected: maximum command length is 8000 characters."
    workspace = Path(os.getenv("BASH_WORKSPACE", "")).resolve()
    if not workspace.is_dir():
        return "Bash is unavailable: workspace directory does not exist."
    uid, gid = os.getuid(), os.getgid()
    argv = [
        "docker", "run", "--rm",
        "--network", "none",
        "--cpus", "1", "--memory", "512m", "--pids-limit", "64",
        "--read-only", "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
        "--user", f"{uid}:{gid}",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
        "-v", f"{workspace}:/workspace:rw",
        "-w", "/workspace",
        "ubuntu:24.04", "bash", "--noprofile", "--norc", "-lc", command,
    ]
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
        output = (result.stdout or "")
        if result.stderr:
            output += ("\n" if output else "") + "STDERR:\n" + result.stderr
        output = output.strip() or "(no output)"
        return f"exit_code={result.returncode}\n{output[:MAX_BASH_OUTPUT]}"
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "")
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return f"Command timed out after 60 seconds. Partial output:\n{str(out)[:MAX_BASH_OUTPUT]}"
    except Exception as exc:
        return f"Bash execution failed ({type(exc).__name__}): {str(exc)[:500]}"

def _post(payload: dict[str, Any]) -> dict[str, Any]:
    response = requests.post(
        f"{_base_url()}/openapi/v1/chat/completions",
        headers=_headers(), json=payload, timeout=TIMEOUT,
    )
    if not response.ok:
        detail = response.text[:1200]
        secret = os.getenv("MODEL_PROXY_API_KEY", "")
        if secret:
            detail = detail.replace(secret, "***")
        raise RuntimeError(f"Model Proxy returned HTTP {response.status_code}: {detail}")
    return response.json()

def ask(messages: list[dict[str, str]], system: str | None = None, model: str | None = None) -> tuple[str, str]:
    selected = choose_model(model)
    conversation: list[dict[str, Any]] = []
    if system:
        conversation.append({"role": "system", "content": system})
    conversation.extend(messages)
    payload: dict[str, Any] = {"model": selected, "messages": conversation}

    tools = None
    if os.getenv("BASH_ENABLED") == "1":
        tools = [{
            "type": "function",
            "function": {
                "name": "bash",
                "description": (
                    "Run a Bash command in the conversation's isolated workspace. "
                    "The workspace persists during this workflow session. It has no network access, "
                    "no secrets, and is limited to 1 CPU, 512 MB RAM and 60 seconds per command. "
                    "Use it to inspect files, write code, run local tests and process data."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"command": {"type": "string", "description": "Bash command to execute in /workspace."}},
                    "required": ["command"],
                    "additionalProperties": False,
                },
            },
        }]
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            data = _post(payload)
        except RuntimeError as exc:
            # Some Model Proxy models/providers do not implement OpenAI tool calling.
            # Retry once without tools so ordinary chat remains available.
            if tools and ("HTTP 400" in str(exc) or "HTTP 422" in str(exc)):
                payload.pop("tools", None)
                payload.pop("tool_choice", None)
                tools = None
                data = _post(payload)
            else:
                raise
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"Model Proxy returned no choices: {str(data)[:500]}")
        message = choices[0].get("message") or {}
        calls = message.get("tool_calls") or []
        if not calls:
            content = message.get("content", "")
            if isinstance(content, list):
                content = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
            answer = str(content).strip()
            if not answer:
                raise RuntimeError("The model returned an empty response.")
            return answer, str(data.get("model") or selected)

        # Tool-call messages must be echoed back exactly enough for the provider to match IDs.
        conversation.append({
            "role": "assistant",
            "content": message.get("content"),
            "tool_calls": calls,
        })
        for call in calls:
            call_id = str(call.get("id") or "")
            function = call.get("function") or {}
            name = function.get("name")
            try:
                args = json.loads(function.get("arguments") or "{}")
                if name != "bash":
                    result = f"Unsupported tool: {name}"
                elif not isinstance(args, dict) or not isinstance(args.get("command"), str):
                    result = "Invalid bash arguments: expected an object with a command string."
                else:
                    result = _bash(args["command"])
            except Exception as exc:
                result = f"Tool argument error ({type(exc).__name__}): {str(exc)[:500]}"
            conversation.append({"role": "tool", "tool_call_id": call_id, "content": result})
        payload["messages"] = conversation

    # Give the model one final chance to answer without requesting more tools.
    payload.pop("tools", None)
    payload.pop("tool_choice", None)
    payload["messages"] = conversation + [{
        "role": "system",
        "content": "Do not call more tools. Give the user the best final answer using the tool results already received.",
    }]
    data = _post(payload)
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    answer = str(message.get("content") or "").strip()
    if not answer:
        raise RuntimeError("The model did not provide a final answer after the Bash tool calls.")
    return answer, str(data.get("model") or selected)

if __name__ == "__main__":
    answer, used = ask([{"role": "user", "content": "Say hello in Hebrew."}])
    print(f"[{used}] {answer}")
