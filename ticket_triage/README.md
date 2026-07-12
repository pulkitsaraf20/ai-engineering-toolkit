# Ticket Triage Agent

Takes a batch of raw support/bug tickets and produces a sorted, structured
triage report: priority (P0-P3), category, suggested owning team, and
reasoning for each ticket — the first-pass sorting a human triager does
manually every morning.

## Quickstart (no API keys needed)

```bash
pip install -r ../requirements.txt
python ticket_triage.py --input sample_tickets.json
```

## With Claude doing the classification

```bash
export ANTHROPIC_API_KEY=sk-...
python ticket_triage.py --input sample_tickets.json --llm
```

## Output as JSON (for piping into another system)

```bash
python ticket_triage.py --input sample_tickets.json --json
```

## Output to a file

```bash
python ticket_triage.py --input sample_tickets.json --output triage_report.md
```

## How it works

- **Heuristic mode**: keyword-matches ticket title+description against
  curated lists (security terms, outage/critical terms, performance terms,
  data-integrity terms, feature-request phrasing, question phrasing) and maps
  the match to a priority + category + owning team.
- **LLM mode**: sends each ticket to Claude with a system prompt defining the
  exact priority rubric (P0 = prod down / breach / data loss / money-affecting,
  down to P3 = cosmetic/question/feature request), and gets back structured
  JSON with real reasoning — handles ambiguous or oddly-worded tickets far
  better than keyword matching.

## Input format

A JSON array of objects with `id`, `title`, `description`:

```json
[
  {"id": "TCK-1001", "title": "...", "description": "..."}
]
```

## Extending it

- Point `--input` at a real export from Jira/Zendesk/Linear (most support
  their JSON export or a simple API pull into this shape).
- Add fields to `TEAM_MAP` / `CATEGORIES` to match your org's actual team
  structure.
- Wire the JSON output into a Slack webhook or a Jira bulk-create call for a
  fully automated pre-triage pass.
