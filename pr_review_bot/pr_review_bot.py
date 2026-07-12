#!/usr/bin/env python3
"""
pr_review_bot.py — A small, real AI code-review agent.

What it does
------------
Given a unified diff (from a local file, or pulled live from a GitHub PR),
it produces a structured code review: bugs, security issues, style problems,
and missing-test flags — each tied to a specific file/line.

Two modes, so it's demoable with zero setup AND useful for real work:

1. HEURISTIC MODE (default, no API key needed)
   Runs a rule-based static reviewer over the diff. No network calls.
   This is what makes the bot runnable as a portfolio demo out of the box.

2. LLM MODE (set ANTHROPIC_API_KEY)
   Sends the diff to Claude with a structured-output prompt and gets back
   a genuinely reasoned review (why something is a bug, not just "matches a
   regex"). This is the mode you'd actually run day to day.

Usage
-----
    # Demo mode, no keys required, uses the bundled sample diff:
    python pr_review_bot.py --diff-file sample_diff.patch

    # Review a live GitHub PR (requires GITHUB_TOKEN):
    python pr_review_bot.py --repo owner/repo --pr 42

    # Use Claude for the actual reasoning (requires ANTHROPIC_API_KEY):
    export ANTHROPIC_API_KEY=sk-...
    python pr_review_bot.py --diff-file sample_diff.patch --llm

    # Post the review back to the PR as a comment (requires GITHUB_TOKEN):
    python pr_review_bot.py --repo owner/repo --pr 42 --llm --post
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, asdict
from typing import List, Optional

import requests


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

@dataclass
class ReviewComment:
    file: str
    line_hint: str          # e.g. "+42" or "context near 'def foo'"
    severity: str            # "blocker" | "warning" | "nit"
    category: str            # "bug" | "security" | "style" | "test" | "design"
    comment: str


# --------------------------------------------------------------------------
# Diff parsing
# --------------------------------------------------------------------------

@dataclass
class DiffHunk:
    file: str
    added_lines: List[str]        # (line_number_in_new_file, text)


def parse_unified_diff(diff_text: str) -> List[DiffHunk]:
    """Minimal unified-diff parser: pulls out added lines per file, with
    approximate new-file line numbers. Good enough to give an LLM or the
    heuristic reviewer real line references without needing a full diff lib.
    """
    hunks: List[DiffHunk] = []
    current_file = None
    new_lineno = None
    added_lines: List[tuple] = []

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ "):
            path = raw_line[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            if current_file is not None:
                hunks.append(DiffHunk(current_file, added_lines))
            current_file = path
            added_lines = []
        elif raw_line.startswith("@@"):
            m = re.search(r"\+(\d+)", raw_line)
            new_lineno = int(m.group(1)) if m else 1
        elif raw_line.startswith("+") and not raw_line.startswith("+++"):
            if new_lineno is not None:
                added_lines.append((new_lineno, raw_line[1:]))
                new_lineno += 1
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            continue
        else:
            if new_lineno is not None and not raw_line.startswith("\\"):
                new_lineno += 1

    if current_file is not None:
        hunks.append(DiffHunk(current_file, added_lines))
    return hunks


# --------------------------------------------------------------------------
# Mode 1: heuristic reviewer (no API key required)
# --------------------------------------------------------------------------

HEURISTIC_RULES = [
    # (regex, category, severity, message)
    (r"\bprint\(", "style", "nit",
     "Leftover `print()` — use a logger or remove before merging."),
    (r"console\.log\(", "style", "nit",
     "Leftover `console.log()` — use a logger or remove before merging."),
    (r"\bTODO\b|\bFIXME\b|\bXXX\b", "design", "warning",
     "Unresolved TODO/FIXME left in code being merged."),
    (r"except\s*:\s*$", "bug", "blocker",
     "Bare `except:` swallows all exceptions, including KeyboardInterrupt/SystemExit."),
    (r"except Exception:\s*(pass)?\s*$", "bug", "warning",
     "Exception is caught and silently ignored — at minimum, log it."),
    (r"\bpassword\s*=\s*['\"]", "security", "blocker",
     "Hardcoded password/secret literal detected."),
    (r"\b(api[_-]?key|secret|token)\s*=\s*['\"][A-Za-z0-9_\-]{10,}", "security", "blocker",
     "Hardcoded credential/API key detected — move to env var or secret manager."),
    (r"eval\(|exec\(", "security", "blocker",
     "Use of eval()/exec() on potentially untrusted input is a code-injection risk."),
    (r"SELECT .* \+ |f\"SELECT|f'SELECT", "security", "blocker",
     "Possible SQL built via string concatenation/f-string — use parameterized queries."),
    (r"\.innerHTML\s*=", "security", "warning",
     "Direct innerHTML assignment can introduce XSS — sanitize or use safe DOM APIs."),
    (r"^\s*if\s+.*==\s*True\b", "style", "nit",
     "`== True` is redundant — use the boolean directly."),
]


def heuristic_review(hunks: List[DiffHunk]) -> List[ReviewComment]:
    comments: List[ReviewComment] = []
    for hunk in hunks:
        func_len_tracker = 0
        for lineno, text in hunk.added_lines:
            for pattern, category, severity, message in HEURISTIC_RULES:
                if re.search(pattern, text, re.IGNORECASE):
                    comments.append(ReviewComment(
                        file=hunk.file,
                        line_hint=f"+{lineno}",
                        severity=severity,
                        category=category,
                        comment=message,
                    ))
        # crude "no tests touched" signal
        if hunk.added_lines and not re.search(r"test|spec", hunk.file, re.IGNORECASE):
            has_sibling_test_change = any(
                re.search(r"test|spec", h.file, re.IGNORECASE) for h in hunks
            )
            if not has_sibling_test_change and len(hunk.added_lines) > 15:
                comments.append(ReviewComment(
                    file=hunk.file,
                    line_hint="whole file",
                    severity="warning",
                    category="test",
                    comment=(
                        f"{len(hunk.added_lines)} lines added with no matching test file "
                        "touched in this diff — consider adding/updating tests."
                    ),
                ))
    return comments


# --------------------------------------------------------------------------
# Mode 2: LLM reviewer (Claude)
# --------------------------------------------------------------------------

LLM_SYSTEM_PROMPT = """You are a senior software engineer performing a pull request code review.
Review the unified diff you're given for: bugs, security issues, missing error handling,
missing tests, and meaningful style problems. Ignore trivial whitespace nits.

Respond ONLY with a JSON array (no markdown fences, no prose) of objects with exactly
these keys: "file", "line_hint", "severity" (one of "blocker","warning","nit"),
"category" (one of "bug","security","style","test","design"), "comment" (one sentence,
specific and actionable). If there is nothing worth flagging, respond with an empty array [].
"""


def llm_review(diff_text: str) -> List[ReviewComment]:
    try:
        import anthropic
    except ImportError:
        print("anthropic package not installed. Run: pip install anthropic", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ANTHROPIC_API_KEY not set — falling back to heuristic mode.", file=sys.stderr)
        return heuristic_review(parse_unified_diff(diff_text))

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        system=LLM_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Diff to review:\n\n{diff_text}"}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(json)?", "", text).rsplit("```", 1)[0].strip()

    try:
        raw_comments = json.loads(text)
    except json.JSONDecodeError:
        print("Model did not return valid JSON, falling back to heuristic mode.", file=sys.stderr)
        return heuristic_review(parse_unified_diff(diff_text))

    return [ReviewComment(**c) for c in raw_comments]


# --------------------------------------------------------------------------
# GitHub integration (optional — only used with --repo/--pr and/or --post)
# --------------------------------------------------------------------------

def fetch_pr_diff(repo: str, pr_number: int, token: Optional[str]) -> str:
    url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}"
    headers = {"Accept": "application/vnd.github.v3.diff"}
    if token:
        headers["Authorization"] = f"token {token}"
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.text


def post_pr_comment(repo: str, pr_number: int, token: str, body: str) -> None:
    url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    resp = requests.post(url, headers=headers, json={"body": body}, timeout=30)
    resp.raise_for_status()


# --------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------

SEVERITY_ORDER = {"blocker": 0, "warning": 1, "nit": 2}
SEVERITY_ICON = {"blocker": "🛑", "warning": "⚠️", "nit": "💬"}


def format_review(comments: List[ReviewComment]) -> str:
    if not comments:
        return "✅ No issues flagged. Diff looks clean."

    comments = sorted(comments, key=lambda c: SEVERITY_ORDER.get(c.severity, 3))
    lines = [f"## Code Review — {len(comments)} finding(s)\n"]
    for c in comments:
        icon = SEVERITY_ICON.get(c.severity, "•")
        lines.append(
            f"{icon} **[{c.severity.upper()}/{c.category}]** `{c.file}` @ {c.line_hint}\n"
            f"   {c.comment}\n"
        )
    counts = {}
    for c in comments:
        counts[c.severity] = counts.get(c.severity, 0) + 1
    summary = ", ".join(f"{v} {k}" for k, v in counts.items())
    lines.append(f"\n**Summary:** {summary}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="AI-assisted PR review bot")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--diff-file", help="Path to a unified diff / .patch file")
    src.add_argument("--repo", help="GitHub repo, e.g. owner/name (used with --pr)")
    parser.add_argument("--pr", type=int, help="PR number (required with --repo)")
    parser.add_argument("--llm", action="store_true",
                         help="Use Claude for review instead of the heuristic engine")
    parser.add_argument("--post", action="store_true",
                         help="Post the review as a comment on the PR (requires --repo/--pr and GITHUB_TOKEN)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON instead of formatted text")
    args = parser.parse_args()

    if args.repo and not args.pr:
        parser.error("--repo requires --pr")

    if args.diff_file:
        with open(args.diff_file) as f:
            diff_text = f.read()
    else:
        token = os.environ.get("GITHUB_TOKEN")
        diff_text = fetch_pr_diff(args.repo, args.pr, token)

    if args.llm:
        comments = llm_review(diff_text)
    else:
        comments = heuristic_review(parse_unified_diff(diff_text))

    if args.json:
        print(json.dumps([asdict(c) for c in comments], indent=2))
    else:
        print(format_review(comments))

    if args.post:
        token = os.environ.get("GITHUB_TOKEN")
        if not (token and args.repo and args.pr):
            print("\n--post requires --repo, --pr, and GITHUB_TOKEN set.", file=sys.stderr)
            sys.exit(1)
        post_pr_comment(args.repo, args.pr, token, format_review(comments))
        print(f"\nPosted review to {args.repo}#{args.pr}")


if __name__ == "__main__":
    main()
