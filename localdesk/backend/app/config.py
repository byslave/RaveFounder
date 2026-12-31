from pathlib import Path
import os
import tempfile


HOST = "127.0.0.1"
PORT = int(os.environ.get("LOCALDESK_BACKEND_PORT", "8765"))
OLLAMA_BASE_URL = os.environ.get("LOCALDESK_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("LOCALDESK_MODEL", "qwen3:4b")
EMBED_MODEL = os.environ.get("LOCALDESK_EMBED_MODEL", "").strip()
NUM_CTX = int(os.environ.get("LOCALDESK_NUM_CTX", "4096"))
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_EXTRACTED_CHARS = 400_000
MAX_CONTEXT_CHARS = 3_200
MAX_HISTORY_MESSAGES = 6
CHUNK_SIZE = 700
CHUNK_OVERLAP = 80
UPLOAD_DIR = Path(os.environ.get("LOCALDESK_UPLOAD_DIR", tempfile.gettempdir())) / "localdesk-uploads"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]
REQUEST_TIMEOUT_SECONDS = 240.0
NOT_FOUND_ANSWER = "Bu bilgi yüklenen belgelerde bulunamadı."
SCANNED_PDF_ERROR = "Bu PDF taranmış görünüyor. Metin katmanı olmayan belgelerde OCR yapılmaz."
INVALID_PDF_ERROR = "Yalnızca geçerli PDF dosyaları yüklenebilir."
ENCRYPTED_PDF_ERROR = "Bu PDF parola korumalı. Parolayı kaldırıp yeniden yükleyin."
FILE_TOO_LARGE_ERROR = "PDF boyutu 15 MB sınırını aşıyor."
OLLAMA_UNAVAILABLE_ERROR = "Ollama çalışmıyor. Yerel modeli kullanmak için Ollama'yı başlatın."
MODEL_UNAVAILABLE_ERROR = f"{OLLAMA_MODEL} modeli bulunamadı. Komut: ollama pull {OLLAMA_MODEL}"
