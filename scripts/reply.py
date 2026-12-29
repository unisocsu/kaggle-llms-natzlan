"""Build an issue conversation, call Kaggle Model Proxy, and post one reply."""
from __future__ import annotations
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import ask, list_models  # noqa: E402

MARKER = "<!-- ai-reply"
OPTIONS_RE = re.compile(r"^<!-- chat-options(?:\s+model=([^\s>]+))?(?:\s+web_search=(1|0))?\s*-->\s*", re.I)
MAX_MESSAGES = 40
MAX_CHARS = 60000
API = "https://api.github.com"

def gh_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}

def gh_get(url: str, **kwargs):
    response = requests.get(url, headers=gh_headers(), timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()

def strip_options(text: str) -> tuple[str, dict]:
    match = OPTIONS_RE.match(text)
    if not match:
        return text.strip(), {}
    return text[match.end():].strip(), {"model": match.group(1), "web_search": match.group(2) == "1"}

def build_messages(issue: dict, comments: list[dict]) -> tuple[list[dict[str, str]], dict]:
    title = (issue.get("title") or "").strip()
    body, options = strip_options((issue.get("body") or title).strip())
    first = body or title
    messages: list[dict[str, str]] = [{"role": "user", "content": first}]
    latest_options = options
    for comment in comments:
        text, comment_options = strip_options((comment.get("body") or "").strip())
        if not text:
            continue
        if text.startswith(MARKER):
            head, _, rest = text.partition("-->")
            if "error" not in head.lower():
                assistant_text = rest.strip().split("\n\n---\n**מודל שנבחר:**", 1)[0].strip()
                messages.append({"role": "assistant", "content": assistant_text})
        else:
            messages.append({"role": "user", "content": text})
            latest_options = comment_options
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
    return merged, latest_options

def web_search(query: str, limit: int = 6) -> list[dict[str, str]]:
    response = requests.get("https://html.duckduckgo.com/html/", params={"q": query}, headers={"User-Agent": "Mozilla/5.0 (compatible; GitHubActionsChat/1.0)"}, timeout=25)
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
            url = parse_qs(parsed.query).get("uddg", [url])[0]
        title = link.get_text(" ", strip=True)
        summary = snippet.get_text(" ", strip=True) if snippet else ""
        if title and url.startswith("http"):
            results.append({"title": title, "url": url, "snippet": summary})
        if len(results) >= limit:
            break
    return results

def main() -> int:
    repo, number = os.environ["GITHUB_REPOSITORY"], os.environ["ISSUE_NUMBER"]
    issue_url = f"{API}/repos/{repo}/issues/{number}"
    issue = gh_get(issue_url)
    if issue.get("state") != "open" or issue.get("pull_request"):
        print("Issue is closed or is a pull request; skipping.")
        return 0
    labels = {item.get("name") for item in issue.get("labels", [])}
    if "chat" not in labels:
        print("Issue is not labelled chat; skipping.")
        return 0
    comments, page = [], 1
    while True:
        batch = gh_get(f"{issue_url}/comments", params={"per_page": 100, "page": page})
        comments.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    messages, options = build_messages(issue, comments)
    if not messages or messages[-1]["role"] != "user":
        print("The latest conversation message is not from the user; skipping.")
        return 0
    requested_model, use_search = options.get("model"), bool(options.get("web_search"))
    if use_search:
        try:
            results = web_search(messages[-1]["content"])
            if results:
                context = "Internet search results. Use them for current factual claims and cite source URLs.\n\n"
                for i, result in enumerate(results, 1):
                    context += f"{i}. {result['title']}\nURL: {result['url']}\nSummary: {result['snippet']}\n\n"
            else:
                context = "Internet search was requested but returned no results. Be transparent and do not invent sources."
        except Exception as exc:
            context = f"Internet search was requested but failed ({type(exc).__name__}). Be transparent that live search was unavailable; do not claim online verification."
        search_context = context
    system_path = ROOT / "system_prompt.txt"
    system = system_path.read_text(encoding="utf-8").strip() if system_path.exists() else ""
    if use_search and search_context:
        system = (system + "\n\n" if system else "") + search_context
    try:
        available = list_models()
        answer, model = ask(messages, system or None, requested_model)
        model_list = "\n".join(f"- `{item}`" for item in available)
        footer = f"\n\n---\n**מודל שנבחר:** `{model}`\n**מודלים זמינים כרגע:**\n{model_list}"
        if use_search:
            footer += "\n\n*חיפוש באינטרנט הופעל עבור התשובה הזו.*"
        body = f"{MARKER} model={model} -->\n{answer}{footer}"[:60000]
        exit_code = 0
    except Exception as exc:
        detail = str(exc)
        for name in ("MODEL_PROXY_API_KEY", "KAGGLE_API_TOKEN", "KAGGLE_KEY", "GITHUB_TOKEN"):
            secret = os.environ.get(name, "")
            if secret:
                detail = detail.replace(secret, "***")
        body = f"{MARKER} error -->\nלא הצלחתי לקבל תשובה מהמודל בהרצה הזאת.\n\nפרטי שגיאה:\n{detail[:1000]}"
        exit_code = 1
    response = requests.post(f"{issue_url}/comments", headers=gh_headers(), json={"body": body}, timeout=30)
    response.raise_for_status()
    print(f"Posted an {'error' if exit_code else 'assistant'} comment to issue #{number}.")
    return exit_code

if __name__ == "__main__":
    raise SystemExit(main())
