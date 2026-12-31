from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil

import pymupdf

from app.config import (
    OCR_DPI,
    OCR_LANG,
    OCR_LANGUAGE_ERROR,
    OCR_UNAVAILABLE_ERROR,
)


class OcrError(RuntimeError):
    pass


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float | None


WINDOWS_TESSERACT_CANDIDATES = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
)


def resolve_tesseract_cmd() -> str | None:
    configured = os.environ.get("LOCALDESK_TESSERACT", "").strip()
    if configured and Path(configured).exists():
        return configured
    found = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if found:
        return found
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates = list(WINDOWS_TESSERACT_CANDIDATES)
        if local_app_data:
            candidates.append(Path(local_app_data) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
    return None


def tesseract_available() -> bool:
    return resolve_tesseract_cmd() is not None


def required_ocr_languages() -> list[str]:
    return [part.strip() for part in OCR_LANG.split("+") if part.strip()]


def installed_ocr_languages() -> list[str]:
    command = resolve_tesseract_cmd()
    if not command:
        return []
    try:
        import pytesseract
    except ImportError:
        return []
    pytesseract.pytesseract.tesseract_cmd = command
    try:
        return [str(lang) for lang in pytesseract.get_languages(config="")]
    except Exception:  # noqa: BLE001 - language listing depends on local Tesseract install
        return []


def missing_ocr_languages() -> list[str]:
    installed = set(installed_ocr_languages())
    return [lang for lang in required_ocr_languages() if lang not in installed]


def ocr_ready() -> bool:
    return tesseract_available() and not missing_ocr_languages()


def ocr_page(page: pymupdf.Page) -> OcrResult:
    command = resolve_tesseract_cmd()
    if not command:
        raise OcrError(OCR_UNAVAILABLE_ERROR)

    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise OcrError(OCR_UNAVAILABLE_ERROR) from exc

    pytesseract.pytesseract.tesseract_cmd = command
    missing = missing_ocr_languages()
    if missing:
        raise OcrError(OCR_LANGUAGE_ERROR)

    pixmap = page.get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csRGB, alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    try:
        data = pytesseract.image_to_data(image, lang=OCR_LANG, output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError as exc:
        raise OcrError("Yerel OCR bu sayfayı okuyamadı.") from exc

    words: list[str] = []
    scores: list[float] = []
    for text, conf in zip(data.get("text", []), data.get("conf", []), strict=False):
        token = str(text).strip()
        if not token:
            continue
        words.append(token)
        try:
            value = float(conf)
        except (TypeError, ValueError):
            continue
        if value >= 0:
            scores.append(value)
    confidence = round(sum(scores) / len(scores), 2) if scores else None
    return OcrResult(text=" ".join(words).strip(), confidence=confidence)
