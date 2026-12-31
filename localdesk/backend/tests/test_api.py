from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app, base_url="http://127.0.0.1")


def test_health_endpoint_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "localdesk-backend"


def test_rejects_non_local_host_header():
    response = client.get("/health", headers={"Host": "evil.example"})
    assert response.status_code == 400


def test_upload_rejects_non_pdf(tmp_path: Path):
    response = client.post(
        "/documents",
        files={"file": ("notlar.txt", b"merhaba", "text/plain")},
    )
    assert response.status_code == 400
    assert "PDF" in response.json()["detail"]


def test_upload_and_ask_returns_page_references(sample_pdf: Path, monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "Belgeye göre genel KDV oranı yüzde 20'dir."

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)

    with sample_pdf.open("rb") as handle:
        upload = client.post(
            "/documents",
            files={"file": ("ornek-belge.pdf", handle, "application/pdf")},
        )
    assert upload.status_code == 200
    document_id = upload.json()["document_id"]

    answer = client.post(
        f"/documents/{document_id}/ask",
        json={"question": "2025 yılı genel KDV oranı nedir?"},
    )
    assert answer.status_code == 200
    payload = answer.json()
    assert payload["pages"] == [2]
    assert "yüzde 20" in payload["answer"]
    assert payload["sources"][0]["page"] == 2
    assert payload["sources"][0]["filename"] == "ornek-belge.pdf"
    assert "Kaynak: ornek-belge.pdf, Sayfa 2." in payload["answer"]


def test_smalltalk_with_loaded_document_uses_general_chat(sample_pdf: Path, monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "İyiyim, nasıl yardımcı olabilirim?"

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)

    with sample_pdf.open("rb") as handle:
        upload = client.post(
            "/documents",
            files={"file": ("ornek-belge.pdf", handle, "application/pdf")},
        )
    document_id = upload.json()["document_id"]
    answer = client.post(
        f"/documents/{document_id}/ask",
        json={"question": "nasılsın"},
    )
    assert answer.status_code == 200
    payload = answer.json()
    assert payload["answer"] == "İyiyim, nasıl yardımcı olabilirim?"
    assert payload["pages"] == []


def test_ask_returns_not_found_without_calling_model(sample_pdf: Path, monkeypatch):
    called = {"value": False}

    async def fake_chat(messages, **_kwargs):
        called["value"] = True
        return "uydurma"

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)

    with sample_pdf.open("rb") as handle:
        upload = client.post(
            "/documents",
            files={"file": ("ornek-belge.pdf", handle, "application/pdf")},
        )
    document_id = upload.json()["document_id"]
    answer = client.post(
        f"/documents/{document_id}/ask",
        json={"question": "E-fatura zorunluluk limiti kaç TL'dir?"},
    )
    assert answer.status_code == 200
    payload = answer.json()
    assert payload["answer"] == "Bu bilgi yüklenen belgelerde bulunamadı."
    assert payload["pages"] == []
    assert called["value"] is False


def test_chat_reports_ollama_unavailable(monkeypatch):
    async def fake_status():
        return {"ollama_available": False, "model_available": False, "model": "qwen3:4b"}

    monkeypatch.setattr("app.ollama_client.get_ollama_status", fake_status)
    response = client.post("/chat", json={"message": "Merhaba"})
    assert response.status_code == 503
    assert "Ollama" in response.json()["detail"]


def test_upload_deletes_temporary_pdf(sample_pdf: Path, tmp_path: Path, monkeypatch):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    monkeypatch.setattr("app.main.UPLOAD_DIR", uploads)

    with sample_pdf.open("rb") as handle:
        response = client.post(
            "/documents",
            files={"file": ("ornek-belge.pdf", handle, "application/pdf")},
        )
    assert response.status_code == 200
    assert list(uploads.iterdir()) == []
