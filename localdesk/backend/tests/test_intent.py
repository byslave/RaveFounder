from app.intent import expand_query_tokens, is_smalltalk
from app.retrieval import Chunk, retrieve


def test_smalltalk_detects_greeting_without_document_intent():
    assert is_smalltalk("nasılsın")
    assert is_smalltalk("Merhaba")
    assert not is_smalltalk("yüklenen pdf te sertifikaları bul ve şöyle")


def test_expand_query_maps_turkish_certificate_terms_to_english():
    tokens = expand_query_tokens("sertifikaları bul")
    assert "sertifikaları" in tokens or "sertifika" in tokens
    assert "certificate" in tokens or "certificates" in tokens


def test_retrieve_finds_english_certificates_for_turkish_question():
    chunks = [
        Chunk(page=1, text="Experience: software engineer. Certificates: AWS Cloud Practitioner, ISO 27001 Lead Auditor."),
        Chunk(page=1, text="Education: Computer Engineering."),
    ]
    hits = retrieve("yüklenen pdf te sertifikaları bul ve şöyle", chunks, limit=2)
    assert hits
    assert "Certificates" in hits[0].text
