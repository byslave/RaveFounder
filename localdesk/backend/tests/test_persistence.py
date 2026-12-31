from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.db import database_path, initialize_database, reset_connection
from app.ingest import recover_interrupted_documents
from app.retrieval import retrieve
from app.store import store
from tests.conftest import write_sample_pdf


client = TestClient(app:=__import__("app.main", fromlist=["app"]).app, base_url="http://127.0.0.1")


def test_database_initializes_and_records_migration():
    initialize_database()
    assert database_path().exists()
    from app.db import get_connection

    version = get_connection().execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
    assert version == 2


def test_document_survives_restart(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    assert upload.status_code == 200
    document_id = upload.json()["document_id"]
    reset_connection()
    initialize_database()
    listed = client.get("/documents")
    ids = {item["document_id"] for item in listed.json()["documents"]}
    assert document_id in ids
    record = store.get(document_id)
    assert record is not None
    assert record.chunks
    assert Path(record.stored_path).exists()


def test_duplicate_upload_returns_existing_document(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        first = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    with sample_pdf.open("rb") as handle:
        second = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert second.json()["document_id"] == first.json()["document_id"]
    assert len(client.get("/documents").json()["documents"]) == 1


def test_deleted_document_leaves_search_and_storage(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    stored = Path(store.get(document_id).stored_path)
    deleted = client.delete(f"/documents/{document_id}")
    assert deleted.status_code == 200
    assert store.get(document_id) is None
    assert store.all_chunks() == []
    assert not stored.exists()


def test_chunks_and_embeddings_are_persisted(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    record = store.get(upload.json()["document_id"])
    assert record is not None
    assert record.chunks
    reset_connection()
    reloaded = store.get(record.document_id)
    assert reloaded is not None
    assert [chunk.chunk_id for chunk in reloaded.chunks] == [chunk.chunk_id for chunk in record.chunks]
    if record.chunks[0].embedding:
        assert reloaded.chunks[0].embedding == record.chunks[0].embedding


def test_hybrid_retrieval_works_after_restart(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    reset_connection()
    hits = retrieve("2025 yılı genel KDV oranı nedir?", store.all_chunks(), limit=3)
    assert hits
    assert hits[0].page == 2
    assert hits[0].filename == "ornek-belge.pdf"


def test_conversation_persists_across_restart(monkeypatch):
    async def fake_chat(messages, **_kwargs):
        return "Merhaba, nasıl yardımcı olabilirim?"

    monkeypatch.setattr("app.main.chat_with_ollama", fake_chat)
    created = client.post("/conversations")
    conversation_id = created.json()["conversation_id"]
    chat = client.post("/chat", json={"message": "Merhaba"})
    assert chat.status_code == 200
    reset_connection()
    opened = client.get(f"/conversations/{conversation_id}")
    assert opened.status_code == 200
    contents = [item["content"] for item in opened.json()["messages"]]
    assert "Merhaba" in contents
    listed = client.get("/conversations")
    assert any(item["conversation_id"] == conversation_id for item in listed.json()["conversations"])


def test_interrupted_processing_is_marked_failed(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    store.update_document(document_id, status="processing")
    recovered = recover_interrupted_documents()
    assert recovered == 1
    record = store.get(document_id)
    assert record is not None
    assert record.status == "failed"
    assert record.error_message


def test_missing_original_file_is_reported(sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("ornek-belge.pdf", handle, "application/pdf")})
    document_id = upload.json()["document_id"]
    Path(store.get(document_id).stored_path).unlink()
    listed = client.get("/documents").json()["documents"][0]
    assert listed["missing_original"] is True
    asked = client.post(f"/documents/{document_id}/ask", json={"question": "KDV oranı nedir?"})
    assert asked.status_code == 400


def test_docx_and_xlsx_uploads_are_searchable(tmp_path: Path):
    docx_path = tmp_path / "sozlesme.docx"
    document = Document()
    document.add_paragraph("Aylık danışmanlık tutarı 15000 TL olarak kararlaştırılmıştır.")
    document.save(docx_path)

    xlsx_path = tmp_path / "oranlar.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet["A1"] = "Kalem"
    sheet["B1"] = "Değer"
    sheet["A2"] = "KDV oranı"
    sheet["B2"] = "yüzde 20"
    workbook.save(xlsx_path)

    with docx_path.open("rb") as handle:
        docx_upload = client.post(
            "/documents",
            files={
                "file": (
                    "sozlesme.docx",
                    handle,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
    with xlsx_path.open("rb") as handle:
        xlsx_upload = client.post(
            "/documents",
            files={
                "file": (
                    "oranlar.xlsx",
                    handle,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
    assert docx_upload.status_code == 200
    assert xlsx_upload.status_code == 200
    chunks = store.all_chunks()
    amount_hits = retrieve("danışmanlık tutarı nedir?", chunks, limit=3)
    rate_hits = retrieve("KDV oranı nedir?", chunks, limit=3)
    assert amount_hits
    assert "15000" in amount_hits[0].text
    assert rate_hits
    assert "20" in rate_hits[0].text


def test_path_traversal_document_id_is_rejected():
    response = client.delete("/documents/../etc/passwd")
    assert response.status_code in {400, 404, 405}


def test_corrupt_database_is_quarantined(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "corrupt-data"
    data_dir.mkdir()
    monkeypatch.setenv("LOCALDESK_DATA_DIR", str(data_dir))
    reset_connection()
    database_path().write_bytes(b"this is not a sqlite database")
    initialize_database()
    assert database_path().exists()
    listed = client.get("/health", headers={"Authorization": ""})
    assert listed.status_code == 200
    quarantined = list(data_dir.glob("localdesk.sqlite3.corrupt-*"))
    assert quarantined
