from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

from app.config import (
    EMBED_MODEL,
    MODEL_UNAVAILABLE_ERROR,
    NUM_CTX,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_UNAVAILABLE_ERROR,
    REQUEST_TIMEOUT_SECONDS,
)


THINK_CLOSE_RE = re.compile(r"</think>", re.IGNORECASE)
OLLAMA_SEMAPHORE = asyncio.Semaphore(2)


class OllamaError(RuntimeError):
    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code


def strip_thinking(content: str) -> str:
    parts = THINK_CLOSE_RE.split(content, maxsplit=1)
    cleaned = parts[-1] if parts else content
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    return cleaned.strip()


def build_chat_payload(
    messages: list[dict[str, str]],
    model: str = OLLAMA_MODEL,
    num_ctx: int = NUM_CTX,
) -> dict[str, Any]:
    return {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        "options": {
            "num_ctx": num_ctx,
            "temperature": 0.1,
        },
    }


async def get_ollama_status() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            response.raise_for_status()
    except httpx.HTTPError:
        return {
            "ollama_available": False,
            "model_available": False,
            "model": OLLAMA_MODEL,
            "embed_model": EMBED_MODEL or None,
        }

    models = [item.get("name", "") for item in response.json().get("models", [])]
    model_available = _has_model(models, OLLAMA_MODEL)
    return {
        "ollama_available": True,
        "model_available": model_available,
        "model": OLLAMA_MODEL,
        "embed_model": EMBED_MODEL or None,
        "embed_available": bool(EMBED_MODEL) and _has_model(models, EMBED_MODEL),
        "models": models,
    }


async def chat_with_ollama(messages: list[dict[str, str]]) -> str:
    status = await get_ollama_status()
    if not status["ollama_available"]:
        raise OllamaError(OLLAMA_UNAVAILABLE_ERROR)
    if not status["model_available"]:
        raise OllamaError(MODEL_UNAVAILABLE_ERROR)

    prepared = _with_no_think(messages)
    payload = build_chat_payload(prepared)
    try:
        async with OLLAMA_SEMAPHORE:
            async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
                response = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
                response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise OllamaError("Yerel model zaman aşımına uğradı. Daha kısa bir soru deneyin.") from exc
    except httpx.HTTPError as exc:
        raise OllamaError(OLLAMA_UNAVAILABLE_ERROR) from exc

    content = str(response.json().get("message", {}).get("content", ""))
    if "<think>" in content.lower() and "</think>" not in content.lower():
        raise OllamaError("Yerel model düşünme çıktısını tamamlayamadı. Soruyu kısaltıp yeniden deneyin.")
    cleaned = strip_thinking(content)
    if not cleaned:
        raise OllamaError("Yerel model boş yanıt döndürdü. Soruyu kısaltıp yeniden deneyin.")
    return cleaned


async def embed_texts(texts: list[str]) -> list[list[float]] | None:
    if not EMBED_MODEL or not texts:
        return None
    status = await get_ollama_status()
    if not status.get("embed_available"):
        return None
    try:
        async with OLLAMA_SEMAPHORE:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{OLLAMA_BASE_URL}/api/embed",
                    json={"model": EMBED_MODEL, "input": texts, "keep_alive": "5m"},
                )
                response.raise_for_status()
                payload = response.json()
    except httpx.HTTPError:
        return None
    embeddings = payload.get("embeddings")
    if not isinstance(embeddings, list) or len(embeddings) != len(texts):
        return None
    vectors: list[list[float]] = []
    for embedding in embeddings:
        if not isinstance(embedding, list):
            return None
        vectors.append([float(value) for value in embedding])
    return vectors


def _has_model(models: list[str], expected: str) -> bool:
    return any(name == expected or name.startswith(f"{expected}:") for name in models)


def _with_no_think(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    prepared: list[dict[str, str]] = []
    for index, message in enumerate(messages):
        item = dict(message)
        if index == 0 and item.get("role") == "system" and "/no_think" not in item.get("content", ""):
            item["content"] = f"{item['content'].rstrip()} /no_think"
        prepared.append(item)
    if prepared and prepared[0].get("role") != "system":
        prepared.insert(0, {"role": "system", "content": "/no_think"})
    return prepared
