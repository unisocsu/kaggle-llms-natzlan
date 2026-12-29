"""Kaggle Model Proxy client with a network-enabled Bash workspace."""
from __future__ import annotations
import json
import os
import hashlib
import subprocess
from pathlib import Path
from urllib.parse import urlparse
import base64
from bs4 import BeautifulSoup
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
        "--network", "bridge",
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

def _web_search(query: str, limit: int = 6) -> str:
    if not query.strip() or len(query) > 1000:
        return "Provide a concise search query (maximum 1000 characters)."
    response = requests.get(
        "https://html.duckduckgo.com/html/", params={"q": query},
        headers={"User-Agent": "Mozilla/5.0 (compatible; GitHubActionsChat/1.0)"},
        timeout=25,
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    results = []
    for item in soup.select(".result"):
        link = item.select_one("a.result__a")
        snippet = item.select_one(".result__snippet")
        if not link:
            continue
        url = link.get("href", "")
        parsed = urlparse(url)
        if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
            from urllib.parse import parse_qs
            url = parse_qs(parsed.query).get("uddg", [url])[0]
        if url.startswith("http"):
            results.append({"title": link.get_text(" ", strip=True), "url": url,
                            "snippet": snippet.get_text(" ", strip=True) if snippet else ""})
        if len(results) >= max(1, min(limit, 8)):
            break
    return json.dumps(results, ensure_ascii=False)

def _web_fetch(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return "Only HTTPS URLs are supported."
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; GitHubActionsChat/1.0)"},
                            timeout=25, allow_redirects=True)
    response.raise_for_status()
    if urlparse(response.url).scheme != "https":
        return "Redirect to a non-HTTPS URL rejected."
    soup = BeautifulSoup(response.text, "html.parser")
    for node in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        node.decompose()
    return soup.get_text(" ", strip=True)[:15000] or "(No readable page text.)"

def _github_clone(url: str, destination: str = "") -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"}:
        return "Only HTTPS GitHub repository URLs are supported."
    workspace = Path(os.getenv("BASH_WORKSPACE", "")).resolve()
    if not workspace.is_dir():
        return "The conversation workspace is unavailable."
    relative = destination.strip() or parsed.path.strip("/").removesuffix(".git").split("/")[-1]
    target = (workspace / relative).resolve()
    if target == workspace or not target.is_relative_to(workspace):
        return "Destination must be a new directory inside the conversation workspace."
    if target.exists():
        return "Destination already exists; choose another directory."
    target.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    token = env.get("GITHUB_TOKEN", "").strip()
    if token:
        auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {auth}"
    try:
        result = subprocess.run(["git", "clone", "--depth", "1", url, str(target)],
                                capture_output=True, text=True, timeout=180, env=env, check=False)
        if result.returncode:
            return f"git clone failed (exit {result.returncode}): {(result.stderr or '')[-1500:]}"
        return f"Repository cloned into /workspace/{target.relative_to(workspace)}"
    except subprocess.TimeoutExpired:
        return "git clone timed out after 180 seconds."

def _post(payload: dict[str, Any], provider: str = "kaggle", enable_web_search: bool = False) -> dict[str, Any]:
    if provider == "kado":
        key = os.getenv("KADO_API_KEY", "").strip()
        if not key:
            raise RuntimeError("KADO_API_KEY is missing. Add it as a GitHub Actions repository secret.")
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        if not enable_web_search:
            headers["x-kado-web-search"] = "off"
        url = "https://api.kado.so/v1/chat/completions"
        provider_name = "Kado"
    else:
        headers = _headers()
        url = f"{_base_url()}/openapi/v1/chat/completions"
        provider_name = "Kaggle Model Proxy"
    response = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
    if not response.ok:
        detail = response.text[:1200]
        for secret_name in ("MODEL_PROXY_API_KEY", "KADO_API_KEY"):
            secret = os.getenv(secret_name, "")
            if secret:
                detail = detail.replace(secret, "***")
        raise RuntimeError(f"{provider_name} returned HTTP {response.status_code}: {detail}")
    return response.json()

def ask(messages: list[dict[str, str]], system: str | None = None, model: str | None = None,
        enable_web_search: bool = False, provider: str = "kaggle",
        safety_identifier: str | None = None) -> tuple[str, str]:
    if provider == "kado":
        selected = (model or "kado").strip()
        if selected != "kado":
            raise ValueError("Kado Managed API uses model ID 'kado'.")
    else:
        selected = choose_model(model)
    conversation: list[dict[str, Any]] = []
    if system:
        conversation.append({"role": "system", "content": system})
    conversation.extend(messages)
    payload: dict[str, Any] = {"model": selected, "messages": conversation}
    if provider == "kado":
        payload["safety_identifier"] = safety_identifier or hashlib.sha256(b"kaggle-issues-chat-default-user").hexdigest()

    tools = [{
        "type": "function",
        "function": {
            "name": "github_clone",
            "description": "Clone a public or repository-accessible GitHub repository into the conversation workspace. Use this instead of trying git clone from sandbox Bash.",
            "parameters": {"type": "object", "properties": {
                "url": {"type": "string", "description": "HTTPS GitHub repository URL"},
                "destination": {"type": "string", "description": "Optional directory name inside the workspace"}
            }, "required": ["url"], "additionalProperties": False},
        },
    }]
    if os.getenv("BASH_ENABLED") == "1":
        tools.append({
            "type": "function",
            "function": {"name": "bash", "description": (
                "Run a Bash command in the conversation workspace with outbound internet access. "
                "The container remains resource-limited and does not receive host environment secrets. "
                "Use normal git, curl, wget and package tools when needed."
            ), "parameters": {"type": "object", "properties": {
                "command": {"type": "string", "description": "Bash command to execute in /workspace."}
            }, "required": ["command"], "additionalProperties": False}},
        })
    if enable_web_search:
        tools.extend([
            {"type": "function", "function": {"name": "web_search", "description": "Search the live web for current information. Return source titles, URLs and snippets.", "parameters": {
                "type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"], "additionalProperties": False}}},
            {"type": "function", "function": {"name": "web_fetch", "description": "Read the main text of a public HTTPS web page. Use URLs found through web_search or supplied by the user.", "parameters": {
                "type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"], "additionalProperties": False}}},
        ])
    payload["tools"] = tools
    payload["tool_choice"] = "auto"

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            data = _post(payload, provider, enable_web_search)
        except RuntimeError as exc:
            # Some Model Proxy models/providers do not implement OpenAI tool calling.
            # Retry once without tools so ordinary chat remains available.
            if tools and ("HTTP 400" in str(exc) or "HTTP 422" in str(exc)):
                payload.pop("tools", None)
                payload.pop("tool_choice", None)
                tools = None
                data = _post(payload, provider, enable_web_search)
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
                if not isinstance(args, dict):
                    result = "Invalid tool arguments."
                elif name == "bash" and isinstance(args.get("command"), str):
                    result = _bash(args["command"])
                elif name == "web_search" and enable_web_search and isinstance(args.get("query"), str):
                    result = _web_search(args["query"])
                elif name == "web_fetch" and enable_web_search and isinstance(args.get("url"), str):
                    result = _web_fetch(args["url"])
                elif name == "github_clone" and isinstance(args.get("url"), str):
                    result = _github_clone(args["url"], str(args.get("destination") or ""))
                else:
                    result = f"Unsupported tool or invalid arguments: {name}"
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
    data = _post(payload, provider, enable_web_search)
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    answer = str(message.get("content") or "").strip()
    if not answer:
        raise RuntimeError("The model did not provide a final answer after the Bash tool calls.")
    return answer, str(data.get("model") or selected)

if __name__ == "__main__":
    answer, used = ask([{"role": "user", "content": "Say hello in Hebrew."}])
    print(f"[{used}] {answer}")
