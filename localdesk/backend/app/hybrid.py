from __future__ import annotations

import math

from app.ollama_client import embed_texts
from app.retrieval import Chunk, _matched_query_tokens, retrieve
from app.turkish import tokenize


async def retrieve_hybrid(question: str, chunks: list[Chunk], limit: int = 4) -> list[Chunk]:
    lexical = retrieve(question, chunks, limit=max(limit * 2, 6))
    cached = [list(chunk.embedding) for chunk in chunks if chunk.embedding]
    if len(cached) == len(chunks) and chunks:
        query_vectors = await embed_texts([question])
        if not query_vectors:
            return _dedupe(lexical)[:limit]
        query_vector = query_vectors[0]
        chunk_vectors = cached
    else:
        vectors = await embed_texts([question, *[chunk.text for chunk in chunks]])
        if not vectors or len(vectors) != len(chunks) + 1:
            return _dedupe(lexical)[:limit]
        query_vector = vectors[0]
        chunk_vectors = vectors[1:]

    scored: list[tuple[float, Chunk]] = []
    lexical_ids = {chunk.chunk_id or f"{chunk.filename}:{chunk.page}:{chunk.text[:24]}" for chunk in lexical}
    for chunk, vector in zip(chunks, chunk_vectors, strict=True):
        semantic = _cosine(query_vector, vector)
        lexical_hit = (chunk.chunk_id or f"{chunk.filename}:{chunk.page}:{chunk.text[:24]}") in lexical_ids
        if not lexical_hit and not _semantic_accept(question, chunk, semantic):
            continue
        score = (0.7 * semantic) + (0.3 if lexical_hit else 0.0)
        scored.append((score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    ranked = [chunk for _score, chunk in scored]
    if not ranked:
        ranked = lexical
    return _dedupe(ranked)[:limit]


def _dedupe(chunks: list[Chunk]) -> list[Chunk]:
    seen: set[tuple[str, int, str]] = set()
    unique: list[Chunk] = []
    for chunk in chunks:
        key = (chunk.filename, chunk.page, chunk.text[:80])
        if key in seen:
            continue
        seen.add(key)
        unique.append(chunk)
    return unique


def _semantic_accept(question: str, chunk: Chunk, semantic: float) -> bool:
    if semantic >= 0.62:
        return True
    if semantic < 0.48:
        return False
    query_tokens = tokenize(question)
    if not query_tokens:
        return False
    document_tokens = tokenize(chunk.text)
    coverage = len(_matched_query_tokens(query_tokens, document_tokens)) / len(query_tokens)
    return coverage >= 0.5


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)
