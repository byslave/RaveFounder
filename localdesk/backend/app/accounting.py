from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


TWOPLACES = Decimal("0.01")
ROUNDING_METHOD = "ROUND_HALF_UP, 2 ondalık basamak"


class AccountingError(ValueError):
    pass


def parse_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        raise AccountingError("Finansal hesapta kayan nokta kullanılamaz.")
    text = str(value).strip().replace(" ", "").replace("₺", "").replace("TL", "").replace("tl", "")
    if not text:
        raise AccountingError("Sayısal değer boş.")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    elif text.count(".") == 1:
        whole, fraction = text.split(".")
        if len(fraction) == 3 and whole.isdigit() and fraction.isdigit():
            text = whole + fraction
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise AccountingError(f"Sayı okunamadı: {value}") from exc


def money(value: Any) -> Decimal:
    return parse_decimal(value).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def rate_fraction(value: Any) -> Decimal:
    rate = parse_decimal(value)
    if rate > 1:
        rate = rate / Decimal("100")
    if rate < 0:
        raise AccountingError("Oran negatif olamaz.")
    return rate


def result_payload(
    *,
    inputs: dict[str, Any],
    formula: str,
    steps: list[str],
    result: dict[str, Any],
    assumptions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "inputs": inputs,
        "formula": formula,
        "steps": steps,
        "result": result,
        "rounding": ROUNDING_METHOD,
        "assumptions": assumptions or [],
        "trust": "hesaplandi",
    }


def vat_from_exclusive(amount_exclusive: Any, vat_rate: Any) -> dict[str, Any]:
    net = money(amount_exclusive)
    rate = rate_fraction(vat_rate)
    vat = money(net * rate)
    gross = money(net + vat)
    return result_payload(
        inputs={"amount_exclusive": str(net), "vat_rate": str(vat_rate)},
        formula="KDV = KDV hariç tutar × oran; KDV dahil = KDV hariç + KDV",
        steps=[
            f"KDV hariç tutar: {net}",
            f"Uygulanan oran: {rate}",
            f"KDV: {net} × {rate} = {vat}",
            f"KDV dahil: {net} + {vat} = {gross}",
        ],
        result={"vat": str(vat), "amount_exclusive": str(net), "amount_inclusive": str(gross)},
        assumptions=["Oran kullanıcıdan veya belgeden alınmıştır; varsayılan yasal oran kullanılmamıştır."],
    )


def extract_vat_from_inclusive(amount_inclusive: Any, vat_rate: Any) -> dict[str, Any]:
    gross = money(amount_inclusive)
    rate = rate_fraction(vat_rate)
    net = money(gross / (Decimal("1") + rate))
    vat = money(gross - net)
    return result_payload(
        inputs={"amount_inclusive": str(gross), "vat_rate": str(vat_rate)},
        formula="KDV hariç = KDV dahil / (1 + oran); KDV = KDV dahil − KDV hariç",
        steps=[
            f"KDV dahil tutar: {gross}",
            f"Uygulanan oran: {rate}",
            f"KDV hariç: {gross} / (1 + {rate}) = {net}",
            f"KDV: {gross} − {net} = {vat}",
        ],
        result={"vat": str(vat), "amount_exclusive": str(net), "amount_inclusive": str(gross)},
        assumptions=["Oran kullanıcıdan veya belgeden alınmıştır; varsayılan yasal oran kullanılmamıştır."],
    )


def vat_difference(expected_vat: Any, actual_vat: Any) -> dict[str, Any]:
    expected = money(expected_vat)
    actual = money(actual_vat)
    difference = money(actual - expected)
    return result_payload(
        inputs={"expected_vat": str(expected), "actual_vat": str(actual)},
        formula="Fark = gerçekleşen KDV − beklenen KDV",
        steps=[f"Beklenen KDV: {expected}", f"Gerçekleşen KDV: {actual}", f"Fark: {difference}"],
        result={"difference": str(difference), "matches": difference == Decimal("0.00")},
    )


def multi_rate_vat(lines: list[dict[str, Any]]) -> dict[str, Any]:
    if not lines:
        raise AccountingError("KDV satırı yok.")
    computed = []
    total_net = Decimal("0.00")
    total_vat = Decimal("0.00")
    steps = []
    for index, line in enumerate(lines, start=1):
        if line.get("vat_rate") in (None, ""):
            raise AccountingError(f"{index}. satırın KDV oranı bilinmiyor.")
        item = vat_from_exclusive(line["amount_exclusive"], line["vat_rate"])
        computed.append(item["result"] | {"vat_rate": str(line["vat_rate"])})
        total_net += money(item["result"]["amount_exclusive"])
        total_vat += money(item["result"]["vat"])
        steps.extend([f"Satır {index}: {step}" for step in item["steps"]])
    total_gross = money(total_net + total_vat)
    return result_payload(
        inputs={"lines": lines},
        formula="Her satır için KDV = hariç tutar × satır oranı; toplamlar satır sonuçlarının toplamıdır",
        steps=steps + [f"Toplam hariç: {money(total_net)}", f"Toplam KDV: {money(total_vat)}", f"Toplam dahil: {total_gross}"],
        result={
            "lines": computed,
            "amount_exclusive": str(money(total_net)),
            "vat": str(money(total_vat)),
            "amount_inclusive": str(total_gross),
        },
        assumptions=["Her satırın oranı ayrı verilmiştir; tek bir oran tüm satırlara uygulanmamıştır."],
    )


def invoice_totals(
    lines: list[dict[str, Any]],
    invoice_discount: Any = "0",
    amount_paid: Any = "0",
) -> dict[str, Any]:
    if not lines:
        raise AccountingError("Fatura satırı yok.")
    computed_lines = []
    subtotal = Decimal("0.00")
    line_discount_total = Decimal("0.00")
    vat_total = Decimal("0.00")
    steps = []
    for index, line in enumerate(lines, start=1):
        quantity = parse_decimal(line.get("quantity", "1"))
        unit_price = money(line["unit_price"])
        line_discount = money(line.get("discount", "0"))
        gross_line = money(quantity * unit_price)
        net_line = money(gross_line - line_discount)
        if net_line < 0:
            raise AccountingError(f"{index}. satır indirimi satır tutarını aşıyor.")
        vat_rate = line.get("vat_rate")
        vat_amount = Decimal("0.00")
        if vat_rate not in (None, ""):
            vat_amount = money(net_line * rate_fraction(vat_rate))
        elif line.get("vat_amount") not in (None, ""):
            vat_amount = money(line["vat_amount"])
        line_total = money(net_line + vat_amount)
        computed_lines.append(
            {
                "quantity": str(quantity),
                "unit_price": str(unit_price),
                "line_discount": str(line_discount),
                "net": str(net_line),
                "vat_rate": None if vat_rate in (None, "") else str(vat_rate),
                "vat": str(vat_amount),
                "line_total": str(line_total),
            }
        )
        subtotal += net_line
        line_discount_total += line_discount
        vat_total += vat_amount
        steps.append(
            f"Satır {index}: {quantity} × {unit_price} − {line_discount} = {net_line}; KDV {vat_amount}; satır toplamı {line_total}"
        )
    invoice_discount_amount = money(invoice_discount)
    discounted_subtotal = money(subtotal - invoice_discount_amount)
    if discounted_subtotal < 0:
        raise AccountingError("Fatura indirimi ara toplamı aşıyor.")
    grand_total = money(discounted_subtotal + vat_total)
    paid = money(amount_paid)
    outstanding = money(grand_total - paid)
    steps.extend(
        [
            f"Ara toplam: {money(subtotal)}",
            f"Satır indirimleri: {money(line_discount_total)}",
            f"Fatura indirimi: {invoice_discount_amount}",
            f"Toplam KDV: {money(vat_total)}",
            f"Genel toplam: {grand_total}",
            f"Ödenen: {paid}",
            f"Kalan: {outstanding}",
        ]
    )
    return result_payload(
        inputs={"lines": lines, "invoice_discount": str(invoice_discount_amount), "amount_paid": str(paid)},
        formula="Satır net = miktar × birim fiyat − satır indirimi; genel toplam = ara toplam − fatura indirimi + KDV",
        steps=steps,
        result={
            "lines": computed_lines,
            "subtotal": str(money(subtotal)),
            "line_discount_total": str(money(line_discount_total)),
            "invoice_discount": str(invoice_discount_amount),
            "total_discount": str(money(line_discount_total + invoice_discount_amount)),
            "vat_total": str(money(vat_total)),
            "grand_total": str(grand_total),
            "amount_paid": str(paid),
            "outstanding": str(outstanding),
        },
    )


def validate_invoice_totals(extracted_total: Any, calculated_total: Any) -> dict[str, Any]:
    extracted = money(extracted_total)
    calculated = money(calculated_total)
    difference = money(extracted - calculated)
    return result_payload(
        inputs={"extracted_total": str(extracted), "calculated_total": str(calculated)},
        formula="Fark = belgedeki toplam − hesaplanan toplam",
        steps=[f"Belgedeki toplam: {extracted}", f"Hesaplanan toplam: {calculated}", f"Fark: {difference}"],
        result={"difference": str(difference), "matches": difference == Decimal("0.00")},
    )


def percentage_of(amount: Any, rate: Any) -> dict[str, Any]:
    base = money(amount)
    fraction = rate_fraction(rate)
    value = money(base * fraction)
    return result_payload(
        inputs={"amount": str(base), "rate": str(rate)},
        formula="Sonuç = tutar × oran",
        steps=[f"{base} × {fraction} = {value}"],
        result={"value": str(value)},
    )


def apply_discount(amount: Any, discount_rate: Any | None = None, discount_amount: Any | None = None) -> dict[str, Any]:
    base = money(amount)
    if discount_amount not in (None, ""):
        discount = money(discount_amount)
    elif discount_rate not in (None, ""):
        discount = money(base * rate_fraction(discount_rate))
    else:
        raise AccountingError("İndirim oranı veya tutarı gerekli.")
    net = money(base - discount)
    return result_payload(
        inputs={"amount": str(base), "discount_rate": discount_rate, "discount_amount": discount_amount},
        formula="İndirimli tutar = tutar − indirim",
        steps=[f"İndirim: {discount}", f"İndirimli tutar: {net}"],
        result={"discount": str(discount), "net": str(net)},
    )


def payment_balance(total: Any, paid: Any) -> dict[str, Any]:
    grand = money(total)
    amount_paid = money(paid)
    outstanding = money(grand - amount_paid)
    return result_payload(
        inputs={"total": str(grand), "paid": str(amount_paid)},
        formula="Kalan = toplam − ödenen",
        steps=[f"Toplam: {grand}", f"Ödenen: {amount_paid}", f"Kalan: {outstanding}"],
        result={"outstanding": str(outstanding)},
    )


def simple_interest(principal: Any, rate: Any, periods: Any) -> dict[str, Any]:
    base = money(principal)
    fraction = rate_fraction(rate)
    count = parse_decimal(periods)
    interest = money(base * fraction * count)
    total = money(base + interest)
    return result_payload(
        inputs={"principal": str(base), "rate": str(rate), "periods": str(count)},
        formula="Faiz = anapara × oran × dönem; toplam = anapara + faiz",
        steps=[f"Faiz: {base} × {fraction} × {count} = {interest}", f"Toplam: {total}"],
        result={"interest": str(interest), "total": str(total)},
        assumptions=["Basit faiz hesabıdır; bileşik faiz veya yasal gecikme faizi uygulanmamıştır."],
    )
