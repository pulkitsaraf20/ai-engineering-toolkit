#!/usr/bin/env python3
"""
ticket_triage.py — A small, real AI ticket-triage agent.

Takes a batch of raw support/bug tickets (JSON) and produces a sorted,
structured triage report: priority, category, suggested team, and a
one-line reasoning for each — the kind of first-pass sorting a human
triager spends 20-30 minutes a day doing manually.

Two modes:

1. HEURISTIC MODE (default, no API key needed)
   Rule-based keyword classifier. Deterministic, fast, fully offline —
   good enough to demo and good enough as a real fallback/pre-filter.

2. LLM MODE (set ANTHROPIC_API_KEY, pass --llm)
   Sends each ticket to Claude for real classification + reasoning,
   which handles ambiguous / oddly-worded tickets far better than
   keyword rules.

Usage
-----
    python ticket_triage.py --input sample_tickets.json
    python ticket_triage.py --input sample_tickets.json --llm
    python ticket_triage.py --input sample_tickets.json --output report.md
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, asdict
from typing import List, Dict, Any


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

PRIORITIES = ["P0", "P1", "P2", "P3"]
PRIORITY_LABEL = {
    "P0": "Critical — drop everything",
    "P1": "High — fix this sprint",
    "P2": "Medium — schedule normally",
    "P3": "Low — backlog",
}

CATEGORIES = ["bug", "security", "performance", "feature_request", "question", "data_issue"]

TEAM_MAP = {
    "security": "Security / AppSec",
    "performance": "Platform / Infra",
    "data_issue": "Data Engineering",
    "bug": "Owning Feature Team",
    "feature_request": "Product",
    "question": "Support / Docs",
}


@dataclass
class Triage:
    id: str
    title: str
    priority: str
    category: str
    team: str
    reasoning: str


# --------------------------------------------------------------------------
# Mode 1: heuristic classifier (no API key required)
# --------------------------------------------------------------------------

SECURITY_KEYWORDS = ["breach", "exploit", "vulnerability", "unauthorized", "leaked", "injection",
                      "xss", "csrf", "password", "credential", "auth bypass", "security"]
CRITICAL_KEYWORDS = ["down", "outage", "cannot login", "can't login", "data loss", "crash",
                      "production", "prod is", "500 error", "unable to process payment",
                      "money", "balance is wrong", "all users"]
PERFORMANCE_KEYWORDS = ["slow", "timeout", "latency", "lag", "hang", "freezes", "high cpu",
                         "memory leak", "took", "seconds to load"]
DATA_KEYWORDS = ["incorrect data", "wrong balance", "duplicate records", "missing rows",
                  "data mismatch", "corrupted", "out of sync"]
FEATURE_KEYWORDS = ["would be nice", "feature request", "please add", "can we get", "suggestion",
                     "it would help if"]
QUESTION_KEYWORDS = ["how do i", "how do we", "is it possible", "documentation", "not sure how"]


def _matches_any(text: str, keywords: List[str]) -> bool:
    text = text.lower()
    return any(kw in text for kw in keywords)


def heuristic_classify(ticket: Dict[str, Any]) -> Triage:
    text = f"{ticket.get('title', '')} {ticket.get('description', '')}"

    if _matches_any(text, SECURITY_KEYWORDS):
        category = "security"
        priority = "P0" if _matches_any(text, ["breach", "leaked", "unauthorized", "exploit"]) else "P1"
    elif _matches_any(text, CRITICAL_KEYWORDS):
        category = "bug"
        priority = "P0"
    elif _matches_any(text, DATA_KEYWORDS):
        category = "data_issue"
        priority = "P1"
    elif _matches_any(text, PERFORMANCE_KEYWORDS):
        category = "performance"
        priority = "P2"
    elif _matches_any(text, FEATURE_KEYWORDS):
        category = "feature_request"
        priority = "P3"
    elif _matches_any(text, QUESTION_KEYWORDS):
        category = "question"
        priority = "P3"
    else:
        category = "bug"
        priority = "P2"

    reasoning = f"Matched keyword pattern for '{category}'; defaulted priority to {priority} based on severity signal in the text."

    return Triage(
        id=str(ticket.get("id", "?")),
        title=ticket.get("title", "(no title)"),
        priority=priority,
        category=category,
        team=TEAM_MAP.get(category, "Unassigned"),
        reasoning=reasoning,
    )


# --------------------------------------------------------------------------
# Mode 2: LLM classifier (Claude)
# --------------------------------------------------------------------------

LLM_SYSTEM_PROMPT = f"""You are a triage engineer sorting incoming support/bug tickets.
For the ticket you're given, classify it and respond ONLY with a JSON object
(no markdown fences, no prose) with exactly these keys:
"priority" (one of {PRIORITIES}),
"category" (one of {CATEGORIES}),
"team" (short team name this should route to),
"reasoning" (one sentence, specific, explaining the priority/category call).

Priority guide: P0 = production down / security breach / data loss / money-affecting.
P1 = broken functionality affecting many users, no workaround. P2 = broken but has a
workaround or affects few users. P3 = cosmetic, question, or feature request.
"""


def llm_classify(ticket: Dict[str, Any]) -> Triage:
    import anthropic

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ANTHROPIC_API_KEY not set — falling back to heuristic mode for this ticket.", file=sys.stderr)
        return heuristic_classify(ticket)

    client = anthropic.Anthropic(api_key=api_key)
    ticket_text = f"Title: {ticket.get('title', '')}\nDescription: {ticket.get('description', '')}"
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=300,
        system=LLM_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": ticket_text}],
    )
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(json)?", "", text).rsplit("```", 1)[0].strip()

    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        print(f"Model returned non-JSON for ticket {ticket.get('id')}, falling back to heuristic.", file=sys.stderr)
        return heuristic_classify(ticket)

    return Triage(
        id=str(ticket.get("id", "?")),
        title=ticket.get("title", "(no title)"),
        priority=result.get("priority", "P2"),
        category=result.get("category", "bug"),
        team=result.get("team", TEAM_MAP.get(result.get("category", "bug"), "Unassigned")),
        reasoning=result.get("reasoning", ""),
    )


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------

def build_report(triages: List[Triage]) -> str:
    order = {p: i for i, p in enumerate(PRIORITIES)}
    triages = sorted(triages, key=lambda t: order.get(t.priority, 99))

    lines = [f"# Ticket Triage Report\n", f"{len(triages)} tickets triaged.\n"]
    counts = {}
    for t in triages:
        counts[t.priority] = counts.get(t.priority, 0) + 1
    lines.append("| Priority | Count |")
    lines.append("|---|---|")
    for p in PRIORITIES:
        lines.append(f"| {p} — {PRIORITY_LABEL[p]} | {counts.get(p, 0)} |")
    lines.append("")

    lines.append("| ID | Priority | Category | Team | Title | Reasoning |")
    lines.append("|---|---|---|---|---|---|")
    for t in triages:
        lines.append(f"| {t.id} | {t.priority} | {t.category} | {t.team} | {t.title} | {t.reasoning} |")

    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="AI-assisted ticket triage")
    parser.add_argument("--input", required=True, help="Path to JSON file: list of {id, title, description}")
    parser.add_argument("--output", help="Write markdown report to this path (default: print to stdout)")
    parser.add_argument("--llm", action="store_true", help="Use Claude instead of the heuristic classifier")
    parser.add_argument("--json", action="store_true", help="Output raw JSON instead of a markdown report")
    args = parser.parse_args()

    with open(args.input) as f:
        tickets = json.load(f)

    classify = llm_classify if args.llm else heuristic_classify
    triages = [classify(t) for t in tickets]

    if args.json:
        output = json.dumps([asdict(t) for t in triages], indent=2)
    else:
        output = build_report(triages)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Wrote report to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()
