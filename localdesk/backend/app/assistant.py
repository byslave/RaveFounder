from __future__ import annotations

import re

from app.accounting import AccountingError, extract_vat_from_inclusive, vat_from_exclusive
from app.compare import compare_documents, find_duplicate_invoice_numbers
from app.excel_analysis import analyze_workbook
from app.invoice import analyze_invoice
from app.store import DocumentRecord, store
from app.turkish import turkish_lower


AMOUNT_RE = re.compile(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})|\d+(?:[.,]\d+)?)")
RATE_RE = re.compile(r"(?:%|yüzde\s*)(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%")


def ready_documents() -> list[DocumentRecord]:
    return [record for record in store.list() if record.status == "ready" and not record.missing_original]


def pages_for(record: DocumentRecord) -> list[dict[str, object]]:
    from app.db import get_connection

    rows = get_connection().execute(
        "SELECT page, text, source FROM pages WHERE document_id = ? ORDER BY page",
        (record.document_id,),
    ).fetchall()
    return [{"page": int(row["page"]), "text": str(row["text"]), "source": str(row["source"])} for row in rows]


def route_accounting(question: str) -> dict[str, object] | None:
    lowered = turkish_lower(question)
    documents = ready_documents()
    if _is_calculation(lowered):
        return _calculation_answer(question, lowered)
    if not documents:
        return None
    if _is_compare(lowered):
        return _compare_answer(documents)
    if _is_excel(lowered):
        return _excel_answer(documents)
    if _is_invoice(lowered):
        return _invoice_answer(documents)
    if _is_multi_summary(lowered):
        return _multi_summary(documents, lowered)
    return None


def _is_calculation(lowered: str) -> bool:
    return any(token in lowered for token in ("kdv dahil", "kdv hariç", "kdv haric", "hariç tutar", "haric tutar")) and bool(AMOUNT_RE.search(lowered))


def _is_compare(lowered: str) -> bool:
    return "karşılaştır" in lowered or "karsilastir" in lowered


def _is_excel(lowered: str) -> bool:
    return any(token in lowered for token in ("excel", "xlsx", "çalışma sayfa", "calisma sayfa", "tabloyu özet", "tabloyu ozet"))


def _is_invoice(lowered: str) -> bool:
    return "fatura" in lowered and any(token in lowered for token in ("analiz", "kdv", "toplam", "bakiye", "özet", "ozet"))


def _is_multi_summary(lowered: str) -> bool:
    return any(token in lowered for token in ("toplam kdv", "aynı fatura", "ayni fatura", "vergi numarası aynı", "vergi numarasi ayni", "ödeme bakiyesi", "odeme bakiyesi"))


def _calculation_answer(question: str, lowered: str) -> dict[str, object]:
    amount_match = AMOUNT_RE.search(question)
    rate_match = RATE_RE.search(question)
    if not amount_match:
        return _missing("Hesap için tutar bulunamadı.")
    if not rate_match:
        return _missing("KDV oranı belgede veya soruda yok. Oranı yazar mısınız? Varsayılan bir oran kullanılmadı.")
    rate = next(group for group in rate_match.groups() if group)
    amount = amount_match.group(1)
    try:
        wants_exclusive = any(token in lowered for token in ("hariç tutar", "haric tutar", "kdv hariç tutar", "kdv haric tutar"))
        source_is_inclusive = "kdv dahil" in lowered and not wants_exclusive
        if "hariç" in lowered or "haric" in lowered:
            source_is_inclusive = "dahil" in lowered and ("hariç tutar" in lowered or "haric tutar" in lowered or "hariç karşılık" in lowered)
        if source_is_inclusive:
            calculation = extract_vat_from_inclusive(amount, rate)
            answer = (
                f"KDV dahil {calculation['inputs']['amount_inclusive']} tutarının KDV hariç karşılığı "
                f"{calculation['result']['amount_exclusive']}, KDV tutarı {calculation['result']['vat']}.\n"
                f"Formül: {calculation['formula']}\n"
                + "\n".join(calculation["steps"])
            )
        else:
            calculation = vat_from_exclusive(amount, rate)
            answer = (
                f"KDV hariç {calculation['inputs']['amount_exclusive']} için KDV {calculation['result']['vat']}, "
                f"KDV dahil tutar {calculation['result']['amount_inclusive']}.\n"
                f"Formül: {calculation['formula']}\n"
                + "\n".join(calculation["steps"])
            )
    except AccountingError as exc:
        return _missing(str(exc))
    return {
        "answer": answer,
        "pages": [],
        "sources": [],
        "trust": "hesaplandi",
        "calculation": calculation,
    }


def _invoice_answer(documents: list[DocumentRecord]) -> dict[str, object]:
    analyses = [analyze_invoice(record, pages_for(record)) for record in documents]
    answer = "\n\n".join(item["answer"] for item in analyses)
    sources = [source for item in analyses for source in item["sources"]]
    return {"answer": answer, "pages": sorted({source["page"] for source in sources}), "sources": sources, "trust": "belgeden_bulundu", "analyses": analyses}


def _excel_answer(documents: list[DocumentRecord]) -> dict[str, object]:
    workbooks = [record for record in documents if record.file_format == "xlsx"]
    if not workbooks:
        return _missing("Yüklü Excel dosyası yok.")
    analyses = [analyze_workbook(record) for record in workbooks]
    answer = "\n\n".join(item["answer"] for item in analyses)
    sources = [source for item in analyses for source in item["sources"]]
    return {"answer": answer, "pages": [], "sources": sources, "trust": "hesaplandi", "analyses": analyses}


def _compare_answer(documents: list[DocumentRecord]) -> dict[str, object]:
    if len(documents) < 2:
        return _missing("Karşılaştırma için en az iki hazır belge gerekli.")
    left, right = documents[-1], documents[-2]
    comparison = compare_documents(left, pages_for(left), right, pages_for(right))
    return {
        "answer": comparison["answer"],
        "pages": sorted({source["page"] for source in comparison["sources"]}),
        "sources": comparison["sources"],
        "trust": "karsilastirildi",
        "comparison": comparison,
    }


def _multi_summary(documents: list[DocumentRecord], lowered: str) -> dict[str, object]:
    analyses = [analyze_invoice(record, pages_for(record)) for record in documents]
    included = []
    excluded = []
    for analysis in analyses:
        total = analysis["fields"]["grand_total"]["value"]
        vat = analysis["fields"]["vat_amount"]["value"]
        if "kdv" in lowered and not vat:
            excluded.append(f"{analysis['filename']}: KDV tutarı Bulunamadı")
        elif not total and "kdv" not in lowered:
            excluded.append(f"{analysis['filename']}: genel toplam Bulunamadı")
        else:
            included.append(analysis)
    duplicates = find_duplicate_invoice_numbers(analyses)
    lines = ["Özet yalnızca doğrulanabilen belgelerle hazırlandı. Yükleme tarihi fatura tarihi sayılmadı."]
    if "kdv" in lowered:
        values = [item["fields"]["vat_amount"]["value"] for item in included]
        if excluded:
            lines.append("Eksik belge olduğu için kesin toplam verilmedi.")
        elif values:
            from app.accounting import money

            total = sum((money(value) for value in values), money("0"))
            lines.append(f"Dahil edilen belgelerdeki KDV toplamı: {total}")
    if "fatura" in lowered and ("aynı" in lowered or "ayni" in lowered):
        lines.append("Tekrarlayan fatura numaraları: " + (", ".join(duplicates) if duplicates else "Bulunamadı"))
    if "vergi" in lowered:
        numbers = {item["fields"]["tax_number"]["value"] for item in analyses}
        if None in numbers or len(numbers) != 1:
            lines.append("Vergi numaraları aynı değil veya bazı belgelerde Bulunamadı.")
        else:
            lines.append(f"Vergi numaraları aynı: {next(iter(numbers))}")
    lines.append("Dahil edilenler: " + (", ".join(item["filename"] for item in included) or "Yok"))
    lines.append("Hariç tutulanlar: " + (", ".join(excluded) if excluded else "Yok"))
    sources = [source for item in analyses for source in item["sources"]]
    return {"answer": "\n".join(lines), "pages": [], "sources": sources, "trust": "karsilastirildi" if len(documents) > 1 else "belgeden_bulundu"}


def _missing(message: str) -> dict[str, object]:
    return {"answer": message, "pages": [], "sources": [], "trust": "eksik_bilgi"}
