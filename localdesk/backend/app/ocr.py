from __future__ import annotations

from dataclasses import dataclass
import shutil

import pymupdf

from app.config import OCR_DPI, OCR_LANG, OCR_UNAVAILABLE_ERROR


class OcrError(RuntimeError):
    pass


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float | None


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def ocr_page(page: pymupdf.Page) -> OcrResult:
    if not tesseract_available():
        raise OcrError(OCR_UNAVAILABLE_ERROR)

    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise OcrError(OCR_UNAVAILABLE_ERROR) from exc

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
