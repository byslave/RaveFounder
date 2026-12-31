from __future__ import annotations

import re

from app.config import NOT_FOUND_ANSWER
from app.retrieval import Chunk
from app.turkish import turkish_lower


PERCENT_RE = re.compile(r"(?:yüzde\s*|%\s*)(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%", re.IGNORECASE)
MONEY_RE = re.compile(r"(\d{1,3}(?:[.\s]\d{3})*(?:[.,]\d+)?|\d+(?:[.,]\d+)?)\s*(?:tl|try|₺)", re.IGNORECASE)


def unique_sources(chunks: list[Chunk]) -> list[dict[str, object]]:
    seen: set[tuple[str, int]] = set()
    sources: list[dict[str, object]] = []
    for chunk in chunks:
        key = (chunk.filename, chunk.page)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            {
                "filename": chunk.filename,
                "page": chunk.page,
                "excerpt": chunk.text[:240],
                "document_id": chunk.document_id,
            }
        )
    return sources


def format_citations(sources: list[dict[str, object]]) -> str:
    lines = []
    for source in sources:
        filename = str(source.get("filename") or "belge.pdf")
        page = source.get("page")
        lines.append(f"Kaynak: {filename}, Sayfa {page}.")
    return "\n".join(lines)


def attach_citations(answer: str, sources: list[dict[str, object]]) -> str:
    cleaned = _strip_model_citations(answer).strip()
    if not sources:
        return cleaned
    citations = format_citations(sources)
    if citations in cleaned:
        return cleaned
    return f"{cleaned}\n\n{citations}"


def detect_conflict(question: str, chunks: list[Chunk]) -> str | None:
    by_file: dict[str, set[str]] = {}
    for chunk in chunks:
        values = _percentages(chunk.text)
        if not values:
            continue
        by_file.setdefault(chunk.filename or chunk.document_id, set()).update(values)
    distinct = {frozenset(values) for values in by_file.values() if values}
    if len(by_file) < 2 or len(distinct) < 2:
        return None
    if not _asks_about_rate_or_amount(question):
        return None
    lines = ["Yüklenen belgelerde çelişen bilgi var."]
    for chunk in chunks:
        values = sorted(_percentages(chunk.text))
        if not values:
            continue
        lines.append(
            f"{chunk.filename or 'belge.pdf'}, Sayfa {chunk.page}: {', '.join(values)}"
        )
    return "\n".join(dict.fromkeys(lines))


def answer_is_grounded(answer: str, chunks: list[Chunk]) -> bool:
    evidence = turkish_lower(" ".join(chunk.text for chunk in chunks))
    for value in _percentages(answer):
        if value not in evidence and value.replace(".", ",") not in evidence:
            if f"yüzde {value}" not in evidence and f"%{value}" not in evidence and f"{value}%" not in evidence:
                return False
    return True


def normalize_not_found(answer: str) -> str:
    lowered = turkish_lower(answer)
    if "bulunamadı" in lowered or "bulunamadi" in lowered:
        return NOT_FOUND_ANSWER
    return answer.strip()


def _strip_model_citations(answer: str) -> str:
    lines = []
    for line in answer.splitlines():
        if turkish_lower(line).startswith("kaynak:"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _percentages(text: str) -> set[str]:
    values: set[str] = set()
    for match in PERCENT_RE.finditer(text):
        raw = match.group(1) or match.group(2)
        if raw:
            values.add(raw.replace(",", "."))
    lowered = turkish_lower(text)
    for match in re.finditer(r"yüzde\s+(\d+(?:[.,]\d+)?)", lowered):
        values.add(match.group(1).replace(",", "."))
    return values


def _asks_about_rate_or_amount(question: str) -> bool:
    lowered = turkish_lower(question)
    return any(token in lowered for token in ("kdv", "oran", "vergi", "tutar", "ücret", "ucret", "%"))
