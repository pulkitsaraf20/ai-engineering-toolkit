# PR Review Bot

A small AI-assisted code review agent. Feed it a diff (local file or a live
GitHub PR) and it flags bugs, security issues, missing tests, and style
problems — each tied to a specific file and line.

**Why it's a real agent, not a wrapper:** it parses the diff itself, applies
either a rule-based static-analysis engine or Claude (your choice), and can
optionally post the review directly back to the PR as a GitHub comment.

## Quickstart (no API keys needed)

```bash
pip install -r ../requirements.txt
python pr_review_bot.py --diff-file sample_diff.patch
```

The bundled `sample_diff.patch` contains a hardcoded API key, a SQL-injection
pattern, a swallowed exception, and a leftover `print()` — on purpose, so you
can see the bot catch real issues immediately.

## With Claude doing the actual reasoning

```bash
export ANTHROPIC_API_KEY=sk-...
python pr_review_bot.py --diff-file sample_diff.patch --llm
```

## Against a live GitHub PR

```bash
export GITHUB_TOKEN=ghp_...
python pr_review_bot.py --repo yourname/yourrepo --pr 42 --llm

# and to post the review as a PR comment:
python pr_review_bot.py --repo yourname/yourrepo --pr 42 --llm --post
```

## How it works

1. `parse_unified_diff()` walks the raw diff and extracts added lines per
   file with approximate new-file line numbers.
2. **Heuristic mode** runs a table of regex rules (hardcoded secrets, SQL
   injection patterns, bare `except:`, leftover debug statements, missing
   test coverage signal, etc.) against every added line.
3. **LLM mode** sends the raw diff to Claude with a system prompt constraining
   it to structured JSON output, so results are formatted identically
   regardless of mode.
4. Findings are sorted by severity (blocker → warning → nit) and formatted
   as a markdown review, ready to paste into a PR comment or Slack.

## Extending it

- Add more heuristic rules to `HEURISTIC_RULES` — it's a flat list of
  `(regex, category, severity, message)` tuples.
- Swap the model in `llm_review()` if you want to try a different model.
- The `--post` path uses the standard GitHub REST API, so it works with any
  repo your `GITHUB_TOKEN` has access to.
