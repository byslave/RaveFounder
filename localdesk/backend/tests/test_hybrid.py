import pytest

from app.hybrid import retrieve_hybrid
from app.ollama_client import get_ollama_status
from app.retrieval import Chunk


@pytest.mark.asyncio
async def test_hybrid_retrieval_finds_paraphrased_amount_when_embeddings_available():
    status = await get_ollama_status()
    if not status.get("embed_available"):
        pytest.skip("bge-m3 yüklü değil")
    chunks = [
        Chunk(
            page=3,
            text="Aylık danışmanlık tutarı 15000 TL olarak kararlaştırılmıştır.",
            filename="sozlesme.pdf",
            chunk_id="s:3:1",
        )
    ]
    hits = await retrieve_hybrid("sözleşme bedeli nedir?", chunks, limit=1)
    assert hits
    assert hits[0].page == 3
    assert "15000" in hits[0].text


@pytest.mark.asyncio
async def test_hybrid_retrieval_does_not_invent_missing_invoice_limit():
    status = await get_ollama_status()
    if not status.get("embed_available"):
        pytest.skip("bge-m3 yüklü değil")
    chunks = [
        Chunk(
            page=2,
            text="2025 yılı için genel KDV oranı yüzde 20 olarak uygulanır.",
            filename="ornek-belge.pdf",
            chunk_id="d:2:1",
        )
    ]
    hits = await retrieve_hybrid("E-fatura zorunluluk limiti kaç TL'dir?", chunks, limit=3)
    assert hits == []


@pytest.mark.asyncio
async def test_hybrid_retrieval_matches_english_chunk_for_turkish_question():
    status = await get_ollama_status()
    if not status.get("embed_available"):
        pytest.skip("bge-m3 yüklü değil")
    chunks = [
        Chunk(
            page=1,
            text="The office employs 16 people.",
            filename="office.pdf",
            chunk_id="e:1:1",
        )
    ]
    hits = await retrieve_hybrid("ofiste kaç kişi çalışıyor?", chunks, limit=1)
    assert hits
    assert "16" in hits[0].text
