from __future__ import annotations

from app.invoice import analyze_invoice
from app.store import DocumentRecord


COMPARE_FIELDS = (
    ("supplier", "Satıcı"),
    ("customer", "Müşteri"),
    ("tax_number", "Vergi numarası"),
    ("invoice_number", "Fatura numarası"),
    ("invoice_date", "Fatura tarihi"),
    ("vat_rate", "KDV oranı"),
    ("vat_amount", "KDV tutarı"),
    ("grand_total", "Genel toplam"),
)


def compare_documents(left: DocumentRecord, left_pages: list[dict], right: DocumentRecord, right_pages: list[dict]) -> dict[str, object]:
    left_analysis = analyze_invoice(left, left_pages)
    right_analysis = analyze_invoice(right, right_pages)
    matches = []
    differences = []
    unverified = []
    for key, label in COMPARE_FIELDS:
        left_value = left_analysis["fields"][key]["value"]
        right_value = right_analysis["fields"][key]["value"]
        if not left_value or not right_value:
            unverified.append(f"{label}: Doğrulanamadı")
            continue
        if str(left_value) == str(right_value):
            matches.append(f"{label}: {left_value}")
        else:
            differences.append(f"{label}: {left.filename} = {left_value}; {right.filename} = {right_value}")
    duplicate = bool(
        left_analysis["fields"]["invoice_number"]["value"]
        and left_analysis["fields"]["invoice_number"]["value"] == right_analysis["fields"]["invoice_number"]["value"]
    )
    lines = [
        f"{left.filename} ile {right.filename} karşılaştırıldı.",
        "Eşleşenler:",
        *(matches or ["Yok"]),
        "Farklı olanlar:",
        *(differences or ["Yok"]),
        "Doğrulanamayanlar:",
        *(unverified or ["Yok"]),
    ]
    if duplicate:
        lines.append("Aynı fatura numarası iki belgede de geçiyor. Toplamlarda çift sayım yapılmamalıdır.")
    return {
        "trust": "karsilastirildi",
        "matches": matches,
        "differences": differences,
        "unverified": unverified,
        "duplicate_invoice_number": duplicate,
        "answer": "\n".join(lines),
        "sources": left_analysis["sources"] + right_analysis["sources"],
        "left": left_analysis,
        "right": right_analysis,
    }


def find_duplicate_invoice_numbers(analyses: list[dict[str, object]]) -> list[str]:
    seen: dict[str, list[str]] = {}
    for analysis in analyses:
        number = analysis["fields"]["invoice_number"]["value"]
        if not number:
            continue
        seen.setdefault(str(number), []).append(str(analysis["filename"]))
    return [f"{number}: {', '.join(names)}" for number, names in seen.items() if len(names) > 1]
