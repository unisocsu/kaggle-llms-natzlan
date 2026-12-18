"""Build an issue conversation, ask Kaggle Model Proxy, and post one reply."""
from __future__ import annotations
import os
import sys
from pathlib import Path
import requests
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import ask  # noqa: E402
MARKER = "<!-- ai-reply"
MAX_MESSAGES = 40
MAX_CHARS = 60000
API = "https://api.github.com"

def gh_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}","Accept": "application/vnd.github+json","X-GitHub-Api-Version": "2022-11-28"}

def gh_get(url: str, **kwargs):
    response = requests.get(url, headers=gh_headers(), timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()

def build_messages(issue: dict, comments: list[dict]) -> list[dict[str, str]]:
    title = (issue.get("title") or "").strip()
    body = (issue.get("body") or "").strip()
    first = body if body else title
    if title and body and not body.startswith(title):
        first = f"{title}\n\n{body}"
    messages: list[dict[str, str]] = [{"role": "user", "content": first}]
    for comment in comments:
        text = (comment.get("body") or "").strip()
        if not text:
            continue
        if text.startswith(MARKER):
            head, _, rest = text.partition("-->")
            if "error" in head.lower():
                continue
            messages.append({"role": "assistant", "content": rest.strip()})
        else:
            messages.append({"role": "user", "content": text})
    merged: list[dict[str, str]] = []
    for message in messages:
        if merged and merged[-1]["role"] == message["role"]:
            merged[-1]["content"] += "\n\n" + message["content"]
        else:
            merged.append(dict(message))
    merged = merged[-MAX_MESSAGES:]
    while len(merged) > 1 and sum(len(m["content"]) for m in merged) > MAX_CHARS:
        merged.pop(0)
    while merged and merged[0]["role"] != "user":
        merged.pop(0)
    return merged

def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    number = os.environ["ISSUE_NUMBER"]
    issue_url = f"{API}/repos/{repo}/issues/{number}"
    issue = gh_get(issue_url)
    if issue.get("state") != "open" or issue.get("pull_request"):
        print("Issue is closed or is a pull request; skipping.")
        return 0
    comments: list[dict] = []
    page = 1
    while True:
        batch = gh_get(f"{issue_url}/comments", params={"per_page": 100, "page": page})
        comments.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    messages = build_messages(issue, comments)
    if not messages or messages[-1]["role"] != "user":
        print("The latest conversation message is not from the user; skipping.")
        return 0
    system_path = ROOT / "system_prompt.txt"
    system = system_path.read_text(encoding="utf-8").strip() if system_path.exists() else ""
    try:
        answer, model = ask(messages, system or None)
        body = f"{MARKER} model={model} -->\n{answer}"[:60000]
        exit_code = 0
    except Exception as exc:
        detail = str(exc)
        for secret_name in ("MODEL_PROXY_API_KEY", "KAGGLE_API_TOKEN", "KAGGLE_KEY", "GITHUB_TOKEN"):
            secret = os.environ.get(secret_name, "")
            if secret:
                detail = detail.replace(secret, "***")
        body = f"{MARKER} error -->\nלא הצלחתי לקבל תשובה מהמודל בהרצה הזאת.\n\nפרטי שגיאה:\n{detail[:1000]}"
        exit_code = 1
    response = requests.post(f"{issue_url}/comments",headers=gh_headers(),json={"body": body},timeout=30)
    response.raise_for_status()
    print(f"Posted an {'error' if exit_code else 'assistant'} comment to issue #{number}.")
    return exit_code

if __name__ == "__main__":
    raise SystemExit(main())
