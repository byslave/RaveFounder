from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.accounting import (
    AccountingError,
    extract_vat_from_inclusive,
    invoice_totals,
    money,
    multi_rate_vat,
    payment_balance,
    simple_interest,
    vat_difference,
    vat_from_exclusive,
)
from app.assistant import route_accounting
from app.excel_analysis import analyze_workbook
from app.invoice import analyze_invoice
from app.main import app
from app.store import store


client = TestClient(app, base_url="http://127.0.0.1")


def test_money_uses_decimal_and_turkish_separators():
    assert money("120.000,50") == Decimal("120000.50")
    assert money("1.250") == Decimal("1250.00")
    try:
        money(1.25)
        raise AssertionError("float kabul edilmemeli")
    except AccountingError:
        pass


def test_vat_exclusive_and_inclusive_calculations():
    exclusive = vat_from_exclusive("1000", "20")
    assert exclusive["result"]["vat"] == "200.00"
    assert exclusive["result"]["amount_inclusive"] == "1200.00"
    inclusive = extract_vat_from_inclusive("1200", "20")
    assert inclusive["result"]["amount_exclusive"] == "1000.00"
    assert inclusive["result"]["vat"] == "200.00"
    assert "varsayılan yasal oran" in exclusive["assumptions"][0]


def test_multiple_vat_rates_and_difference():
    result = multi_rate_vat(
        [
            {"amount_exclusive": "100", "vat_rate": "20"},
            {"amount_exclusive": "100", "vat_rate": "10"},
        ]
    )
    assert result["result"]["vat"] == "30.00"
    difference = vat_difference("30", "28")
    assert difference["result"]["difference"] == "-2.00"
    assert difference["result"]["matches"] is False


def test_invoice_totals_discounts_and_balance():
    result = invoice_totals(
        [
            {"quantity": "2", "unit_price": "100", "discount": "10", "vat_rate": "20"},
            {"quantity": "1", "unit_price": "50", "discount": "0", "vat_rate": "10"},
        ],
        invoice_discount="20",
        amount_paid="100",
    )
    assert result["result"]["subtotal"] == "240.00"
    assert result["result"]["vat_total"] == "43.00"
    assert result["result"]["grand_total"] == "263.00"
    assert result["result"]["outstanding"] == "163.00"
    assert payment_balance("263", "100")["result"]["outstanding"] == "163.00"


def test_rounding_half_up():
    result = vat_from_exclusive("10,005", "20")
    assert result["result"]["amount_exclusive"] == "10.01"
    assert result["rounding"].startswith("ROUND_HALF_UP")


def test_simple_interest_only_when_requested():
    result = simple_interest("1000", "10", "2")
    assert result["result"]["interest"] == "200.00"


def test_calculation_route_asks_for_missing_vat_rate():
    result = route_accounting("KDV dahil 120.000 TL'nin KDV hariç tutarı nedir?")
    assert result is not None
    assert result["trust"] == "eksik_bilgi"
    assert "oran" in result["answer"].lower()


def test_calculation_route_does_not_need_llm():
    result = route_accounting("KDV dahil 1200 TL yüzde 20 ise KDV hariç tutar nedir?")
    assert result is not None
    assert result["trust"] == "hesaplandi"
    assert "1000.00" in result["answer"]


def _write_invoice_pdf(path: Path, text: str) -> Path:
    import pymupdf
    from tests.conftest import _fontfile

    document = pymupdf.open()
    page = document.new_page()
    fontfile = _fontfile()
    if fontfile:
        page.insert_font(fontname="tr", fontfile=fontfile)
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), text, fontsize=11, fontname="tr")
    else:
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), text, fontsize=11)
    document.save(path)
    document.close()
    return path


def test_invoice_analysis_marks_missing_fields(tmp_path: Path):
    path = _write_invoice_pdf(
        tmp_path / "eksik-fatura.pdf",
        "Fatura No: FTR-100\nGenel toplam: 1200,00 TL\nKDV oranı: yüzde 20",
    )
    with path.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("eksik-fatura.pdf", handle, "application/pdf")})
    assert upload.status_code == 200
    record = store.get(upload.json()["document_id"])
    analysis = analyze_invoice(record, [{"page": 1, "text": "Fatura No: FTR-100\nGenel toplam: 1200,00 TL\nKDV oranı: yüzde 20"}])
    assert analysis["fields"]["invoice_number"]["value"] == "FTR-100"
    assert analysis["fields"]["supplier"]["status"] == "bulunamadi"
    assert analysis["legal_validity_claimed"] is False


def test_duplicate_invoice_numbers_across_documents(tmp_path: Path, monkeypatch):
    async def fail_chat(messages, **_kwargs):
        raise AssertionError("karşılaştırmada model çağrılmamalı")

    monkeypatch.setattr("app.main.chat_with_ollama", fail_chat)
    first = _write_invoice_pdf(tmp_path / "a.pdf", "Fatura No: FTR-100\nVergi No: 1234567890\nGenel toplam: 100,00 TL")
    second = _write_invoice_pdf(tmp_path / "b.pdf", "Fatura No: FTR-100\nVergi No: 1234567890\nGenel toplam: 200,00 TL")
    with first.open("rb") as handle:
        client.post("/documents", files={"file": ("a.pdf", handle, "application/pdf")})
    with second.open("rb") as handle:
        client.post("/documents", files={"file": ("b.pdf", handle, "application/pdf")})
    answer = client.post("/ask", json={"question": "Aynı fatura numarası birden fazla belgede geçiyor mu?"})
    assert answer.status_code == 200
    payload = answer.json()
    assert "FTR-100" in payload["answer"]
    assert payload["trust"] == "karsilastirildi"
    assert {source["filename"] for source in payload["sources"]} == {"a.pdf", "b.pdf"}


def test_excel_totals_missing_values_and_hidden_sheet(tmp_path: Path):
    path = tmp_path / "satis.xlsx"
    workbook = Workbook()
    visible = workbook.active
    visible.title = "Satis"
    visible["A1"] = "Müşteri"
    visible["B1"] = "Tutar"
    visible["C1"] = "Fatura No"
    visible["A2"] = "Deneme Ltd"
    visible["B2"] = 100
    visible["C2"] = "FTR-1"
    visible["A3"] = "Deneme Ltd"
    visible["B3"] = None
    visible["C3"] = "FTR-1"
    hidden = workbook.create_sheet("Gizli")
    hidden.sheet_state = "hidden"
    hidden["A1"] = "Tutar"
    hidden["A2"] = 50
    workbook.save(path)

    with path.open("rb") as handle:
        upload = client.post(
            "/documents",
            files={"file": ("satis.xlsx", handle, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    assert upload.status_code == 200
    record = store.get(upload.json()["document_id"])
    analysis = analyze_workbook(record)
    names = {sheet["name"] for sheet in analysis["sheets"]}
    assert names == {"Satis", "Gizli"}
    assert "Gizli" in analysis["hidden_sheets"]
    sales = next(sheet for sheet in analysis["sheets"] if sheet["name"] == "Satis")
    assert sales["amount_total"] == "100.00"
    assert sales["missing_cells"]
    assert sales["duplicate_invoices"] == ["FTR-1"]
    assert "Gizli" in analysis["answer"]


def test_ocr_invoice_values_are_extracted_from_scanned_page(tmp_path: Path):
    from tests.test_ocr import _image_pdf

    path = _image_pdf(
        tmp_path / "taranmis-fatura.pdf",
        "Fatura No: FTR-200 Genel toplam: 1200,00 TL KDV orani: yuzde 20",
    )
    with path.open("rb") as handle:
        upload = client.post("/documents", files={"file": ("taranmis-fatura.pdf", handle, "application/pdf")})
    assert upload.status_code == 200
    record = store.get(upload.json()["document_id"])
    pages = [{"page": 1, "text": record.chunks[0].text if record and record.chunks else ""}]
    analysis = analyze_invoice(record, pages)
    assert analysis["fields"]["invoice_number"]["value"]
    assert "FTR-200" in str(analysis["fields"]["invoice_number"]["value"])
    assert analysis["legal_validity_claimed"] is False


def test_ask_calculation_without_calling_model(monkeypatch):
    async def fail_chat(messages, **_kwargs):
        raise AssertionError("hesapta model çağrılmamalı")

    monkeypatch.setattr("app.main.chat_with_ollama", fail_chat)
    response = client.post("/chat", json={"message": "KDV hariç 1000 TL yüzde 20 ise KDV dahil tutar nedir?"})
    assert response.status_code == 200
    assert "1200.00" in response.json()["answer"]
