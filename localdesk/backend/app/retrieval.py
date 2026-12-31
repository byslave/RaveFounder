from __future__ import annotations

from dataclasses import dataclass
import math
import re

from app.config import CHUNK_OVERLAP, CHUNK_SIZE, MAX_CONTEXT_CHARS
from app.intent import synonyms_for
from app.pdf_extract import PageText
from app.turkish import tokenize, tokens_match


@dataclass(frozen=True)
class Chunk:
    page: int
    text: str
    document_id: str = ""
    filename: str = ""
    chunk_id: str = ""
    embedding: tuple[float, ...] | None = None


def chunks_from_pages(
    pages: list[PageText],
    *,
    document_id: str = "",
    filename: str = "",
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        pieces = _split_page(page.text)
        for index, piece in enumerate(pieces, start=1):
            chunks.append(
                Chunk(
                    page=page.page,
                    text=piece,
                    document_id=document_id,
                    filename=filename,
                    chunk_id=f"{document_id}:{page.page}:{index}" if document_id else f"{page.page}:{index}",
                )
            )
    return chunks


def retrieve(question: str, chunks: list[Chunk], limit: int = 3) -> list[Chunk]:
    query_tokens = tokenize(question)
    if not query_tokens or not chunks:
        return []

    document_tokens = [tokenize(chunk.text) for chunk in chunks]
    avg_len = sum(len(tokens) for tokens in document_tokens) / max(len(document_tokens), 1)
    doc_freq = _document_frequency(query_tokens, document_tokens)
    scored: list[tuple[float, float, Chunk]] = []

    for chunk, tokens in zip(chunks, document_tokens, strict=True):
        matched = _matched_query_tokens(query_tokens, tokens)
        coverage = len(matched) / len(query_tokens)
        if coverage < 0.5:
            continue
        score = _bm25(query_tokens, tokens, doc_freq, len(chunks), avg_len)
        if score <= 0:
            continue
        scored.append((score, coverage, chunk))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected: list[Chunk] = []
    used_chars = 0
    for _score, _coverage, chunk in scored[:limit]:
        if used_chars + len(chunk.text) > MAX_CONTEXT_CHARS and selected:
            break
        selected.append(chunk)
        used_chars += len(chunk.text)
    return selected


def _split_page(text: str) -> list[str]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", text) if part.strip()]
    if not paragraphs:
        paragraphs = [cleaned]
    pieces: list[str] = []
    for paragraph in paragraphs:
        pieces.extend(_split_paragraph(paragraph))
    return pieces


def _split_paragraph(paragraph: str) -> list[str]:
    compact = " ".join(paragraph.split())
    if len(compact) <= CHUNK_SIZE:
        return [compact]
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", compact) if part.strip()]
    if not sentences:
        sentences = [compact]
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > CHUNK_SIZE:
            pieces.append(current)
            overlap = current[-CHUNK_OVERLAP:] if CHUNK_OVERLAP < len(current) else current
            current = f"{overlap} {sentence}".strip()
        else:
            current = candidate
        if len(current) > CHUNK_SIZE:
            start = 0
            while start < len(current):
                end = min(len(current), start + CHUNK_SIZE)
                pieces.append(current[start:end])
                if end == len(current):
                    current = ""
                    break
                start = max(end - CHUNK_OVERLAP, start + 1)
    if current:
        pieces.append(current)
    return pieces


def _document_frequency(query_tokens: list[str], document_tokens: list[list[str]]) -> dict[str, int]:
    frequencies: dict[str, int] = {}
    for token in query_tokens:
        frequencies[token] = sum(
            1 for tokens in document_tokens if _token_matches_document(token, tokens)
        )
    return frequencies


def _matched_query_tokens(query_tokens: list[str], document_tokens: list[str]) -> set[str]:
    return {
        token
        for token in query_tokens
        if _token_matches_document(token, document_tokens)
    }


def _bm25(
    query_tokens: list[str],
    document_tokens: list[str],
    doc_freq: dict[str, int],
    corpus_size: int,
    avg_len: float,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    score = 0.0
    doc_len = max(len(document_tokens), 1)
    for token in query_tokens:
        tf = sum(1 for candidate in document_tokens if _token_matches_document(token, [candidate]))
        if tf == 0:
            continue
        df = doc_freq.get(token, 0)
        idf = math.log((corpus_size - df + 0.5) / (df + 0.5) + 1)
        denom = tf + k1 * (1 - b + b * doc_len / max(avg_len, 1))
        score += idf * (tf * (k1 + 1)) / denom
    return score


def _token_matches_document(query_token: str, document_tokens: list[str]) -> bool:
    candidates = [query_token, *synonyms_for(query_token)]
    return any(tokens_match(candidate, document_token) for candidate in candidates for document_token in document_tokens)
