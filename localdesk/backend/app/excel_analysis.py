from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.accounting import AccountingError, money
from app.store import DocumentRecord
from app.turkish import turkish_lower


AMOUNT_HEADERS = ("tutar", "toplam", "satış", "satis", "bakiye", "borç", "borc", "alacak", "amount", "total", "kdv")
NAME_HEADERS = ("müşteri", "musteri", "cari", "satıcı", "satici", "tedarikçi", "tedarikci", "unvan", "ünvan", "customer", "supplier")
DATE_HEADERS = ("tarih", "date")
INVOICE_HEADERS = ("fatura", "invoice", "belge no", "evrak")


def analyze_workbook(record: DocumentRecord) -> dict[str, object]:
    path = Path(record.stored_path)
    if record.file_format != "xlsx" or not path.exists():
        return {
            "filename": record.filename,
            "trust": "dogrulanamadi",
            "answer": "Excel analizi için orijinal XLSX dosyası bulunamadı.",
            "sources": [],
        }
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=False, data_only=True)
    formula_book = load_workbook(path, read_only=False, data_only=False)
    sheets = []
    hidden = []
    try:
        for sheet in workbook.worksheets:
            state = sheet.sheet_state
            if state != "visible":
                hidden.append(sheet.title)
            sheets.append(_analyze_sheet(sheet, formula_book[sheet.title], record.filename))
    finally:
        workbook.close()
        formula_book.close()

    lines = [
        f"{record.filename} çalışma kitabı incelendi.",
        "Formüller ve makrolar çalıştırılmadı. Yalnızca dosyada kayıtlı hücre değerleri kullanıldı.",
    ]
    if hidden:
        lines.append("Gizli sayfalar analize dahil edildi ve ayrıca bildirildi: " + ", ".join(hidden))
    for sheet in sheets:
        lines.append(
            f"Sayfa {sheet['name']}: {sheet['row_count']} satır, {sheet['column_count']} sütun. "
            f"Sütunlar: {', '.join(sheet['columns']) or 'Bulunamadı'}."
        )
        if sheet["amount_total"] is not None:
            lines.append(f"{sheet['name']} tutar toplamı: {sheet['amount_total']} ({sheet['amount_column']}).")
        if sheet["missing_cells"]:
            lines.append(f"{sheet['name']} eksik hücre sayısı: {len(sheet['missing_cells'])}.")
        if sheet["duplicate_invoices"]:
            lines.append(f"{sheet['name']} tekrarlayan fatura numarası: {', '.join(sheet['duplicate_invoices'])}.")
        if sheet["formula_cells"]:
            lines.append(f"{sheet['name']} formül hücresi sayısı: {len(sheet['formula_cells'])}. Bu formüller çalıştırılmadı.")
    return {
        "filename": record.filename,
        "document_id": record.document_id,
        "sheets": sheets,
        "hidden_sheets": hidden,
        "trust": "hesaplandi",
        "answer": "\n".join(lines),
        "sources": [
            {
                "filename": record.filename,
                "page": index,
                "document_id": record.document_id,
                "excerpt": f"Çalışma sayfası: {sheet['name']}",
            }
            for index, sheet in enumerate(sheets, start=1)
        ],
    }


def _analyze_sheet(sheet, formula_sheet, filename: str) -> dict[str, object]:
    rows = list(sheet.iter_rows(values_only=True))
    headers = [str(value).strip() if value is not None else "" for value in (rows[0] if rows else [])]
    amount_index = _header_index(headers, AMOUNT_HEADERS)
    invoice_index = _header_index(headers, INVOICE_HEADERS)
    missing = []
    amounts: list[Decimal] = []
    invoices: dict[str, int] = {}
    formula_cells = []
    for row_number, row in enumerate(rows[1:], start=2):
        values = list(row)
        if all(value is None or str(value).strip() == "" for value in values):
            continue
        for column_index, value in enumerate(values, start=1):
            if value is None or str(value).strip() == "":
                missing.append({"sheet": sheet.title, "row": row_number, "column": column_index})
        if amount_index is not None and amount_index < len(values) and values[amount_index] not in (None, ""):
            try:
                amounts.append(money(values[amount_index]))
            except AccountingError:
                missing.append({"sheet": sheet.title, "row": row_number, "column": amount_index + 1, "reason": "sayı okunamadı"})
        if invoice_index is not None and invoice_index < len(values) and values[invoice_index] not in (None, ""):
            key = str(values[invoice_index]).strip()
            invoices[key] = invoices.get(key, 0) + 1
    for row in formula_sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                formula_cells.append({"sheet": sheet.title, "cell": cell.coordinate, "formula": cell.value})
    duplicates = sorted(key for key, count in invoices.items() if count > 1)
    total = str(sum(amounts, Decimal("0.00"))) if amounts else None
    return {
        "name": sheet.title,
        "state": sheet.sheet_state,
        "columns": headers,
        "row_count": max(len(rows) - 1, 0),
        "column_count": len(headers),
        "amount_column": headers[amount_index] if amount_index is not None else None,
        "amount_total": total,
        "missing_cells": missing[:50],
        "duplicate_invoices": duplicates,
        "formula_cells": formula_cells[:50],
        "source": {"workbook": filename, "worksheet": sheet.title},
    }


def _header_index(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    for index, header in enumerate(headers):
        lowered = turkish_lower(header)
        if any(candidate in lowered for candidate in candidates):
            return index
    return None
