"""Long-running GitHub Issues chat session.

One workflow run polls all open chat issues and answers pending user messages.
It keeps a separate, ephemeral Bash workspace for each conversation.
"""
from __future__ import annotations
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
import requests

API = "https://api.github.com"
POLL_SECONDS = int(os.getenv("CHAT_POLL_SECONDS", "10"))
SESSION_SECONDS = int(os.getenv("CHAT_SESSION_SECONDS", str(5 * 60 * 60 + 45 * 60)))
ROOT = Path(__file__).resolve().parents[1]
WORKSPACES = Path(os.getenv("RUNNER_TEMP", "/tmp")) / "kaggle-chat-workspaces"

def headers() -> dict[str, str]:
    token = os.environ["GITHUB_TOKEN"]
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

def get(url: str, **kwargs):
    response = requests.get(url, headers=headers(), timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()

def list_issues(repo: str) -> list[dict]:
    result = []
    page = 1
    while True:
        batch = get(f"{API}/repos/{repo}/issues", params={
            "state": "open", "labels": "chat", "per_page": 100, "page": page,
        })
        result.extend(item for item in batch if not item.get("pull_request"))
        if len(batch) < 100:
            break
        page += 1
    return result

def list_comments(repo: str, number: int) -> list[dict]:
    result = []
    page = 1
    while True:
        batch = get(f"{API}/repos/{repo}/issues/{number}/comments", params={
            "per_page": 100, "page": page,
        })
        result.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return result

def is_pending(issue: dict, comments: list[dict]) -> bool:
    if not comments:
        return bool((issue.get("body") or "").strip())
    # AI and error replies both carry this marker. A new user comment after
    # either reply is what makes the conversation pending again.
    return not str(comments[-1].get("body") or "").lstrip().startswith("<!-- ai-reply")

def prepare_workspace(number: int) -> Path:
    path = WORKSPACES / f"issue-{number}"
    if path.exists():
        return path
    path.mkdir(parents=True, exist_ok=True)
    ignored = shutil.ignore_patterns(".git", ".env", ".env.*", "__pycache__", "*.pyc")
    shutil.copytree(ROOT, path, dirs_exist_ok=True, ignore=ignored)
    return path

def answer_issue(repo: str, number: int) -> int:
    workspace = prepare_workspace(number)
    env = os.environ.copy()
    env["GITHUB_REPOSITORY"] = repo
    env["ISSUE_NUMBER"] = str(number)
    env["BASH_WORKSPACE"] = str(workspace)
    env["BASH_ENABLED"] = "1" if os.getenv("BASH_ENABLED") == "1" else "0"
    # Do not print model prompts, user messages, Bash commands or tool output to Actions logs.
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "reply.py")],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=240,
    )
    if result.returncode:
        print(f"Issue #{number}: reply process failed (exit {result.returncode}).")
        if result.stderr:
            print(f"Issue #{number}: {result.stderr[-1200:]}")
    else:
        print(f"Issue #{number}: reply posted.")
    return result.returncode

def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    WORKSPACES.mkdir(parents=True, exist_ok=True)
    docker_ok = False
    try:
        pulled = subprocess.run(
            ["docker", "pull", "ubuntu:24.04"],
            capture_output=True, text=True, timeout=180, check=False,
        )
        docker_ok = pulled.returncode == 0
    except Exception:
        docker_ok = False
    os.environ["BASH_ENABLED"] = "1" if docker_ok else "0"
    if docker_ok:
        print("Bash workspace is ready (outbound network enabled, no host secrets mounted).")
    else:
        print("Docker sandbox unavailable; chat will continue without Bash.")
    print("Persistent chat session started. Polling open chat issues.")
    seen_updates: dict[int, str] = {}
    retry_after: dict[int, float] = {}
    deadline = time.monotonic() + SESSION_SECONDS

    while time.monotonic() < deadline:
        try:
            issues = list_issues(repo)
            for issue in issues:
                number = int(issue["number"])
                updated = str(issue.get("updated_at") or "")
                same_update = seen_updates.get(number) == updated
                if same_update and number not in retry_after:
                    continue
                if time.monotonic() < retry_after.get(number, 0):
                    continue
                seen_updates[number] = updated
                try:
                    comments = list_comments(repo, number)
                    if is_pending(issue, comments):
                        print(f"Issue #{number}: pending user message detected.")
                        code = answer_issue(repo, number)
                        if code:
                            retry_after[number] = time.monotonic() + 60
                        else:
                            retry_after.pop(number, None)
                except Exception as exc:
                    retry_after[number] = time.monotonic() + 60
                    print(f"Issue #{number}: processing failed ({type(exc).__name__}).")
        except Exception as exc:
            print(f"Polling failed ({type(exc).__name__}); retrying.")
            time.sleep(30)
            continue
        time.sleep(POLL_SECONDS)

    print("Session time limit reached. Start the workflow again to continue.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
