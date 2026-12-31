from __future__ import annotations

from decimal import Decimal
import re

from app.accounting import AccountingError, invoice_totals, money, validate_invoice_totals
from app.store import DocumentRecord
from app.turkish import turkish_lower


TAX_RE = re.compile(r"\b(\d{10,11})\b")
INVOICE_NO_RE = re.compile(r"(?:fatura\s*(?:no|numarası|numarasi)|invoice\s*no)[:\s]*([A-Z0-9\-\/]+)", re.IGNORECASE)
DATE_RE = re.compile(r"\b(\d{1,2}[./]\d{1,2}[./]\d{2,4}|\d{4}-\d{2}-\d{2})\b")
MONEY_RE = re.compile(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})|\d+(?:[.,]\d{2})?)\s*(?:tl|try|₺)?", re.IGNORECASE)
RATE_RE = re.compile(r"(?:kdv|vat)[^\n%]{0,24}?(?:%|yüzde\s*)(\d+(?:[.,]\d+)?)|(?:%|yüzde\s*)(\d+(?:[.,]\d+)?)", re.IGNORECASE)


def analyze_invoice(record: DocumentRecord, pages: list[dict[str, object]]) -> dict[str, object]:
    text = "\n".join(str(page["text"]) for page in pages)
    fields = {
        "supplier": _field(_labeled(text, ("satıcı", "satici", "tedarikçi", "tedarikci", "unvan", "ünvan")), pages),
        "customer": _field(_labeled(text, ("alıcı", "alici", "müşteri", "musteri", "sayın", "sayin")), pages),
        "tax_number": _field(_first(TAX_RE, text), pages),
        "invoice_number": _field(_first(INVOICE_NO_RE, text), pages),
        "invoice_date": _field(_first(DATE_RE, text), pages),
        "currency": _field("TRY" if re.search(r"\b(tl|try|₺)\b", turkish_lower(text)) else None, pages),
        "vat_rate": _field(_rate(text), pages),
        "vat_amount": _field(_labeled_amount(text, ("kdv tutarı", "kdv tutari", "hesaplanan kdv", "kdv")), pages),
        "subtotal": _field(_labeled_amount(text, ("ara toplam", "kdv hariç", "kdv haric", "matrah")), pages),
        "grand_total": _field(_labeled_amount(text, ("genel toplam", "ödenecek", "odenecek", "toplam tutar")), pages),
        "amount_paid": _field(_labeled_amount(text, ("ödenen", "odenen", "tahsil")), pages),
    }
    lines = _extract_lines(text)
    calculated = None
    validation = None
    if lines and all(line.get("unit_price") for line in lines):
        try:
            calculated = invoice_totals(lines)
            if fields["grand_total"]["value"]:
                validation = validate_invoice_totals(fields["grand_total"]["value"], calculated["result"]["grand_total"])
        except AccountingError:
            calculated = None
    missing = [name for name, field in fields.items() if field["status"] != "belgeden_bulundu"]
    explanation = _explain(record.filename, fields, calculated, validation, missing)
    return {
        "document_id": record.document_id,
        "filename": record.filename,
        "fields": fields,
        "lines": lines,
        "calculated": calculated,
        "validation": validation,
        "missing_fields": missing,
        "legal_validity_claimed": False,
        "trust": "belgeden_bulundu" if not missing else "eksik_bilgi",
        "answer": explanation,
        "sources": [
            {
                "filename": record.filename,
                "page": page["page"],
                "document_id": record.document_id,
                "excerpt": str(page["text"])[:240],
            }
            for page in pages
        ],
    }


def _field(value: str | None, pages: list[dict[str, object]]) -> dict[str, object]:
    if not value:
        return {"value": None, "status": "bulunamadi", "label": "Bulunamadı"}
    page = next((item["page"] for item in pages if value.lower() in str(item["text"]).lower()), pages[0]["page"] if pages else None)
    return {"value": value, "status": "belgeden_bulundu", "label": value, "page": page}


def _labeled(text: str, labels: tuple[str, ...]) -> str | None:
    for line in text.splitlines():
        lowered = turkish_lower(line)
        for label in labels:
            if label in lowered and ":" in line:
                value = line.split(":", 1)[1].strip()
                if value:
                    return value
    return None


def _labeled_amount(text: str, labels: tuple[str, ...]) -> str | None:
    for line in text.splitlines():
        lowered = turkish_lower(line)
        if any(label in lowered for label in labels):
            match = MONEY_RE.search(line)
            if match:
                try:
                    return str(money(match.group(1)))
                except AccountingError:
                    return None
    return None


def _first(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    if not match:
        return None
    return next((group for group in match.groups() if group), match.group(0))


def _rate(text: str) -> str | None:
    match = RATE_RE.search(text)
    if not match:
        return None
    return next((group for group in match.groups() if group), None)


def _extract_lines(text: str) -> list[dict[str, str]]:
    lines = []
    for raw in text.splitlines():
        if "|" not in raw:
            continue
        parts = [part.strip() for part in raw.split("|") if part.strip()]
        if len(parts) < 3:
            continue
        numbers = [part for part in parts if MONEY_RE.fullmatch(part.replace(" TL", "").replace(" tl", ""))]
        if len(numbers) < 2:
            continue
        lines.append(
            {
                "description": parts[0],
                "quantity": numbers[0],
                "unit_price": numbers[1],
                "discount": "0",
                "vat_rate": None,
            }
        )
    return lines


def _explain(filename: str, fields: dict, calculated, validation, missing: list[str]) -> str:
    lines = [f"{filename} için fatura alanları belgeden okundu. Bu çıktı belgenin hukuken geçerli olduğunu göstermez."]
    labels = {
        "supplier": "Satıcı",
        "customer": "Müşteri",
        "tax_number": "Vergi numarası",
        "invoice_number": "Fatura numarası",
        "invoice_date": "Fatura tarihi",
        "currency": "Para birimi",
        "vat_rate": "KDV oranı",
        "vat_amount": "KDV tutarı",
        "subtotal": "Ara toplam",
        "grand_total": "Genel toplam",
        "amount_paid": "Ödenen tutar",
    }
    for key, title in labels.items():
        field = fields[key]
        lines.append(f"{title}: {field['label']}")
    if calculated:
        lines.append(f"Hesaplanan genel toplam: {calculated['result']['grand_total']}")
        lines.append(f"Formül: {calculated['formula']}")
    if validation:
        if validation["result"]["matches"]:
            lines.append("Belgedeki toplam ile hesaplanan toplam uyuşuyor.")
        else:
            lines.append(f"Toplam farkı: {validation['result']['difference']}")
    if missing:
        lines.append("Eksik veya doğrulanamayan alanlar: " + ", ".join(missing))
    return "\n".join(lines)


_ = Decimal
