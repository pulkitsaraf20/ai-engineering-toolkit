# Notes RAG

A small, real retrieval-augmented-generation tool over your own notes.
Point it at a folder of markdown/text files; it chunks and indexes them,
then answers questions by retrieving the most relevant chunks — either
returned directly (extractive) or synthesized into a direct answer by
Claude (generative).

## Quickstart (no API keys needed)

```bash
pip install -r ../requirements.txt

# Build the index once:
python notes_rag.py --index --notes-dir sample_notes

# Ask questions — retrieval works fully offline via TF-IDF:
python notes_rag.py --query "why did the SQL query get slow?" --notes-dir sample_notes
python notes_rag.py --query "how should the fee pipeline scale to 10x volume?" --notes-dir sample_notes
```

The bundled `sample_notes/` contains four realistic engineering notes (SQL
indexing, Angular vs React, an AI debugging workflow, and a system design
sketch) so retrieval quality is visible immediately.

## With Claude synthesizing the answer

```bash
export ANTHROPIC_API_KEY=sk-...
python notes_rag.py --query "how should the fee pipeline scale to 10x volume?" --notes-dir sample_notes --llm
```

This retrieves the same top-k chunks, then asks Claude to answer the
question directly, citing which note each part of the answer came from.

## How it works

1. **Chunking**: each note is split on paragraph boundaries and merged into
   ~120-word chunks, so each chunk carries enough context to stand alone.
2. **Indexing**: chunks are vectorized with TF-IDF (unigrams + bigrams,
   English stopwords removed) via scikit-learn — no model download, no API
   key, works instantly on a laptop.
3. **Retrieval**: the query is vectorized the same way and ranked against all
   chunks by cosine similarity; top-k are returned.
4. **Generation (optional)**: retrieved chunks are passed to Claude as
   grounding context with a system prompt that requires citations and
   forbids answering beyond what's in the context.

## Why TF-IDF instead of embeddings

This is a deliberate choice, not a shortcut: TF-IDF needs no model download,
no GPU, and no API key, so the tool is instantly runnable by anyone who
clones the repo — which matters if this is a portfolio artifact people will
actually try. For a larger or more semantically fuzzy note collection, swap
`TfidfVectorizer` for a real embedding model (OpenAI/Anthropic/local
sentence-transformers) — the chunking and retrieval interface stays the same.

## Extending it

- Point `--notes-dir` at your real Obsidian/Notion-exported/plain-markdown
  notes folder.
- Swap in real embeddings for semantic (not just keyword-overlap) retrieval.
- Add a `--top-k` sweep or a reranking step for larger note collections.
