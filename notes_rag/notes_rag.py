#!/usr/bin/env python3
"""
notes_rag.py — A small, real RAG (retrieval-augmented generation) tool over
your own notes.

Point it at a folder of markdown/text notes. It chunks them, indexes them
with TF-IDF (no API key, no heavyweight model download required — this is
what makes it runnable as a portfolio demo instantly), and answers questions
by retrieving the most relevant chunks.

Two modes:

1. EXTRACTIVE MODE (default, no API key needed)
   Retrieves the top-k most relevant chunks via TF-IDF cosine similarity
   and prints them directly, with sources. This alone is a real, useful
   "search my notes semantically-ish" tool.

2. GENERATIVE MODE (set ANTHROPIC_API_KEY, pass --llm)
   Takes the retrieved chunks and asks Claude to synthesize a direct answer
   grounded in them, citing which note each part came from. This is the
   "real RAG" experience — retrieval + generation.

Usage
-----
    # Build the index once:
    python notes_rag.py --index --notes-dir sample_notes

    # Ask a question (extractive, no API key):
    python notes_rag.py --query "why did the SQL query get slow?" --notes-dir sample_notes

    # Ask a question with Claude synthesizing the answer:
    export ANTHROPIC_API_KEY=sk-...
    python notes_rag.py --query "how should I redesign the fee pipeline for scale?" --notes-dir sample_notes --llm
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Dict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


INDEX_FILENAME = ".notes_rag_index.json"


# --------------------------------------------------------------------------
# Chunking
# --------------------------------------------------------------------------

def chunk_text(text: str, source: str, max_words: int = 120) -> List[Dict]:
    """Split into paragraph-based chunks, merging short paragraphs up to
    max_words so each chunk carries enough context to be useful standalone."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    buffer = ""
    for para in paragraphs:
        candidate = (buffer + "\n\n" + para).strip() if buffer else para
        if len(candidate.split()) > max_words and buffer:
            chunks.append({"source": source, "text": buffer.strip()})
            buffer = para
        else:
            buffer = candidate
    if buffer:
        chunks.append({"source": source, "text": buffer.strip()})
    return chunks


def load_notes(notes_dir: str) -> List[Dict]:
    chunks = []
    for path in sorted(Path(notes_dir).glob("**/*")):
        if path.suffix.lower() in (".md", ".txt") and path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore")
            chunks.extend(chunk_text(text, source=str(path.name)))
    return chunks


# --------------------------------------------------------------------------
# Index build / load
# --------------------------------------------------------------------------

def build_index(notes_dir: str) -> Dict:
    chunks = load_notes(notes_dir)
    if not chunks:
        print(f"No .md/.txt files found in {notes_dir}", file=sys.stderr)
        sys.exit(1)

    texts = [c["text"] for c in chunks]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(texts)

    index = {
        "notes_dir": str(notes_dir),
        "chunks": chunks,
        "vocabulary": vectorizer.vocabulary_,
        "idf": vectorizer.idf_.tolist(),
    }
    index_path = Path(notes_dir) / INDEX_FILENAME
    with open(index_path, "w") as f:
        # store vocabulary keys as-is; numpy types -> lists already handled
        json.dump({
            "notes_dir": index["notes_dir"],
            "chunks": index["chunks"],
            "vocabulary": {k: int(v) for k, v in index["vocabulary"].items()},
            "idf": index["idf"],
        }, f)
    print(f"Indexed {len(chunks)} chunk(s) from {len(set(c['source'] for c in chunks))} file(s) -> {index_path}")
    return index


def load_index(notes_dir: str) -> Dict:
    index_path = Path(notes_dir) / INDEX_FILENAME
    if not index_path.exists():
        print("No index found, building one now...", file=sys.stderr)
        return build_index(notes_dir)
    with open(index_path) as f:
        return json.load(f)


# --------------------------------------------------------------------------
# Retrieval
# --------------------------------------------------------------------------

def retrieve(query: str, index: Dict, top_k: int = 3) -> List[Dict]:
    chunks = index["chunks"]
    texts = [c["text"] for c in chunks]

    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    doc_matrix = vectorizer.fit_transform(texts)
    query_vec = vectorizer.transform([query])

    sims = cosine_similarity(query_vec, doc_matrix)[0]
    ranked_idx = np.argsort(sims)[::-1][:top_k]

    results = []
    for i in ranked_idx:
        if sims[i] <= 0:
            continue
        results.append({**chunks[i], "score": float(sims[i])})
    return results


# --------------------------------------------------------------------------
# Generation (Claude)
# --------------------------------------------------------------------------

RAG_SYSTEM_PROMPT = """You answer questions using ONLY the provided note excerpts as context.
Be direct and specific. After each claim, cite the source note it came from in
square brackets, e.g. [sql_server_indexing.md]. If the excerpts don't contain
enough information to answer, say so plainly rather than guessing.
"""


def generate_answer(query: str, retrieved: List[Dict]) -> str:
    try:
        import anthropic
    except ImportError:
        print("anthropic package not installed. Run: pip install anthropic", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ANTHROPIC_API_KEY not set — showing extractive results instead.\n", file=sys.stderr)
        return format_extractive(retrieved)

    context = "\n\n".join(f"[{r['source']}]\n{r['text']}" for r in retrieved)
    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=600,
        system=RAG_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}],
    )
    return "".join(block.text for block in response.content if block.type == "text")


# --------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------

def format_extractive(retrieved: List[Dict]) -> str:
    if not retrieved:
        return "No relevant notes found for that query."
    lines = []
    for r in retrieved:
        lines.append(f"— {r['source']}  (relevance {r['score']:.2f})")
        lines.append(f"  {r['text'][:400]}{'...' if len(r['text']) > 400 else ''}\n")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="RAG over your own notes")
    parser.add_argument("--notes-dir", default="sample_notes", help="Folder of .md/.txt notes")
    parser.add_argument("--index", action="store_true", help="(Re)build the index and exit")
    parser.add_argument("--query", help="Question to ask")
    parser.add_argument("--top-k", type=int, default=3, help="Number of chunks to retrieve")
    parser.add_argument("--llm", action="store_true", help="Synthesize an answer with Claude instead of extractive results")
    args = parser.parse_args()

    if args.index:
        build_index(args.notes_dir)
        return

    if not args.query:
        parser.error("--query is required unless using --index")

    index = load_index(args.notes_dir)
    retrieved = retrieve(args.query, index, top_k=args.top_k)

    if args.llm:
        print(generate_answer(args.query, retrieved))
    else:
        print(format_extractive(retrieved))


if __name__ == "__main__":
    main()
