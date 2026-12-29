from pathlib import Path
import os
import tempfile


HOST = "127.0.0.1"
PORT = int(os.environ.get("LOCALDESK_BACKEND_PORT", "8765"))
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
OLLAMA_MODEL = "qwen3:4b"
NUM_CTX = 4096
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_EXTRACTED_CHARS = 80_000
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
REQUEST_TIMEOUT_SECONDS = 180.0
NOT_FOUND_ANSWER = "Bu bilgi belgede bulunamadı."
SCANNED_PDF_ERROR = "Bu PDF taranmış görünüyor. v0.1 metin katmanı olmayan belgelerde OCR yapmaz."
INVALID_PDF_ERROR = "Yalnızca geçerli PDF dosyaları yüklenebilir."
FILE_TOO_LARGE_ERROR = "PDF boyutu 15 MB sınırını aşıyor."
OLLAMA_UNAVAILABLE_ERROR = "Ollama çalışmıyor. Yerel modeli kullanmak için Ollama'yı başlatın."
MODEL_UNAVAILABLE_ERROR = "qwen3:4b modeli bulunamadı. Komut: ollama pull qwen3:4b"
