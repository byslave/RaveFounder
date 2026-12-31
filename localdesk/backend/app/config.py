from pathlib import Path
import os
import sys
import tempfile


HOST = os.environ.get("LOCALDESK_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("LOCALDESK_BACKEND_PORT", "8765"))
OLLAMA_BASE_URL = os.environ.get("LOCALDESK_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("LOCALDESK_MODEL", "qwen3:4b")
EMBED_MODEL = os.environ.get("LOCALDESK_EMBED_MODEL", "bge-m3").strip()
NUM_CTX = int(os.environ.get("LOCALDESK_NUM_CTX", "4096"))
OCR_LANG = os.environ.get("LOCALDESK_OCR_LANG", "tur+eng")
OCR_DPI = int(os.environ.get("LOCALDESK_OCR_DPI", "200"))
MIN_PAGE_TEXT_CHARS = int(os.environ.get("LOCALDESK_MIN_PAGE_TEXT_CHARS", "20"))
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_EXTRACTED_CHARS = 400_000
MAX_CONTEXT_CHARS = 3_200
MAX_HISTORY_MESSAGES = 6
CHUNK_SIZE = int(os.environ.get("LOCALDESK_CHUNK_SIZE", "700"))
CHUNK_OVERLAP = int(os.environ.get("LOCALDESK_CHUNK_OVERLAP", "80"))
UPLOAD_DIR = Path(os.environ.get("LOCALDESK_UPLOAD_DIR", tempfile.gettempdir())) / "localdesk-uploads"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("LOCALDESK_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "LOCALDESK_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if origin.strip()
]
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx"}
INVALID_FILE_ERROR = "Yalnızca PDF, Word (.docx) veya Excel (.xlsx) dosyaları yüklenebilir."
DUPLICATE_FILE_MESSAGE = "Bu dosya daha önce yüklendi."
MISSING_ORIGINAL_ERROR = "Orijinal dosya bulunamadı veya bozulmuş. Belgeyi yeniden yükleyin."
INTERRUPTED_ERROR = "İşlem yarıda kesildi. Belgeyi yeniden işleyin."
DOCUMENTS_DIR_ERROR = "Belge depolama yolu geçersiz."
REQUEST_TIMEOUT_SECONDS = 240.0
NOT_FOUND_ANSWER = "Bu bilgi yüklenen belgelerde bulunamadı."
SCANNED_PDF_ERROR = "Bu PDF'den okunabilir metin çıkarılamadı. OCR da metin üretemedi."
OCR_UNAVAILABLE_ERROR = "Taranmış PDF için yerel Tesseract OCR bulunamadı. Tesseract kurup tur+eng dil paketlerini ekleyin."
OCR_LANGUAGE_ERROR = "Tesseract bulundu ancak tur veya eng dil paketi eksik. tessdata klasörüne tur.traineddata ve eng.traineddata ekleyin."
INVALID_PDF_ERROR = "Yalnızca geçerli PDF dosyaları yüklenebilir."


def _fs_path(value: str | Path) -> Path:
    if sys.platform.startswith("win"):
        return Path(value)
    from pathlib import PosixPath

    return PosixPath(value)


def data_dir() -> Path:
    configured = os.environ.get("LOCALDESK_DATA_DIR", "").strip()
    if configured:
        return _fs_path(configured)
    if sys.platform.startswith("win"):
        base = _fs_path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "LocalDesk AI"
    return _fs_path(Path.home() / ".local" / "share" / "localdesk-ai")


def database_path() -> Path:
    return data_dir() / "localdesk.sqlite3"


def documents_dir() -> Path:
    return data_dir() / "documents"


ENCRYPTED_PDF_ERROR = "Bu PDF parola korumalı. Parolayı kaldırıp yeniden yükleyin."
FILE_TOO_LARGE_ERROR = "Dosya boyutu 15 MB sınırını aşıyor."
OLLAMA_UNAVAILABLE_ERROR = "Ollama çalışmıyor. Yerel modeli kullanmak için Ollama'yı başlatın."
MODEL_UNAVAILABLE_ERROR = f"{OLLAMA_MODEL} modeli bulunamadı. Komut: ollama pull {OLLAMA_MODEL}"
