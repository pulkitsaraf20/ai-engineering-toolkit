# AI Engineering Toolkit

Three small, real AI agents built to demonstrate applied AI engineering on
top of enterprise-relevant problems — not toy demos, tools that do the kind
of work a real engineering team does every week.

| Tool | What it does | Try it in |
|---|---|---|
| [`pr_review_bot`](pr_review_bot/) | Reviews a diff/PR for bugs, security issues, and missing tests | 30 seconds |
| [`ticket_triage`](ticket_triage/) | Classifies and prioritizes a batch of support/bug tickets | 30 seconds |
| [`notes_rag`](notes_rag/) | Answers questions over your own notes via retrieval-augmented generation | 30 seconds |

Each tool runs **with zero API keys** out of the box (heuristic/extractive
mode) so anyone can clone this and see it work immediately, and each tool
gets meaningfully better when you set `ANTHROPIC_API_KEY` and add `--llm`
(generative mode) — that dual-mode design is intentional: it's honest about
what's rule-based vs. what's actually AI-reasoned, which is a distinction
worth being deliberate about if you're claiming "AI engineering" as part of
your brand.

## Setup

```bash
git clone <this-repo>
cd ai-engineering-toolkit
pip install -r requirements.txt

# optional, unlocks --llm mode on all three tools:
export ANTHROPIC_API_KEY=sk-...
```

## Quick demo of all three

```bash
cd pr_review_bot   && python pr_review_bot.py --diff-file sample_diff.patch
cd ../ticket_triage && python ticket_triage.py --input sample_tickets.json
cd ../notes_rag     && python notes_rag.py --index --notes-dir sample_notes && \
                       python notes_rag.py --query "how should the fee pipeline scale?" --notes-dir sample_notes
```

## Why these three specifically

They map to three distinct, common shapes of "apply AI to real engineering
work" rather than three variations on the same trick:

- **PR review bot** = AI reasoning over code + optional external API
  integration (GitHub).
- **Ticket triage** = AI classification/structured-output over unstructured
  text, the pattern behind most "AI automates a manual sorting job" use cases.
- **Notes RAG** = retrieval-augmented generation, the pattern behind most
  real "AI over your own data" products.

Between them they cover code, structured classification, and retrieval —
the three building blocks most applied-AI engineering work is actually made
of.

---

## Using this as a LinkedIn Featured artifact

This toolkit was built specifically to fill the gap in the LinkedIn
positioning strategy: *"AI Agents" as a listed skill is unverifiable; a
working repo is not.* Suggested way to use it:

1. **Push this to a public GitHub repo** named something like
   `ai-engineering-toolkit` or `applied-ai-agents`.
2. **Pin it** on your GitHub profile.
3. **Add it to your LinkedIn Featured section** as a link, with a caption
   like: *"Three small AI agents I built to explore applied AI engineering —
   a PR review bot, a ticket-triage classifier, and a RAG tool over notes.
   All runnable with zero setup."*
4. **Turn it into 3 posts, one per tool**, following the "build in public"
   series structure from the content strategy (problem → build → result).
   Each README above already has the "how it works" explanation you need —
   you're mostly reformatting, not starting from scratch.
5. **Record a 30-60 second screen capture** of one tool running (the PR
   review bot against the sample diff is the most visually satisfying — it
   catches a hardcoded API key and a SQL injection pattern in under a
   second) and use that as a Featured video or post attachment.

Real, runnable, and defensible in an interview — which is the actual bar,
not "sounds impressive in a bullet point."
