from pathlib import Path

from app.ocr import missing_ocr_languages, ocr_ready, resolve_tesseract_cmd, tesseract_available


def test_tesseract_is_resolved_on_this_machine():
    assert tesseract_available()
    assert resolve_tesseract_cmd()
    assert ocr_ready()
    assert missing_ocr_languages() == []


def test_windows_default_tesseract_path_is_used_when_path_is_empty(monkeypatch, tmp_path: Path):
    fake = tmp_path / "tesseract.exe"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setattr("app.ocr.os.name", "nt")
    monkeypatch.setattr("app.ocr.shutil.which", lambda _name: None)
    monkeypatch.setattr("app.ocr.WINDOWS_TESSERACT_CANDIDATES", (fake,))
    monkeypatch.delenv("LOCALDESK_TESSERACT", raising=False)
    assert resolve_tesseract_cmd() == str(fake)


def test_missing_turkish_pack_is_reported(monkeypatch):
    monkeypatch.setattr("app.ocr.installed_ocr_languages", lambda: ["eng", "osd"])
    assert missing_ocr_languages() == ["tur"]
    assert ocr_ready() is False
