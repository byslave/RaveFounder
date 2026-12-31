from pathlib import Path

import pymupdf
import pytest


FONT_CANDIDATES = [
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("C:/Windows/Fonts/calibri.ttf"),
]

SAMPLE_PAGES = [
    "Şirket unvanı Marmara Denetim Ltd. Şti. mali müşavirlik ofisidir. Vergi kimlik numarası 1234567890 olarak kayıtlıdır.",
    "2025 yılı için genel KDV oranı yüzde 20 olarak uygulanır. İndirimli KDV oranı yüzde 10 olan teslimler gıda ürünleridir.",
    "Ofiste 16 çalışan vardır. Yıllık izin süresi kıdemi bir yılı dolduran çalışan için 14 gündür.",
    "Ofis adresi İstanbul Kadıköy Rıhtım Caddesi No 18 şeklindedir. Çalışma saatleri hafta içi 09:00-18:00 arasındadır.",
    "Kurumlar vergisi beyannamesi hesap dönemini izleyen dördüncü ayın son gününe kadar verilir. Bu belge yalnızca örnek ofis bilgilerini içerir.",
]


def _fontfile() -> str | None:
    for candidate in FONT_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    return None


def write_sample_pdf(path: Path) -> Path:
    document = pymupdf.open()
    fontfile = _fontfile()
    for text in SAMPLE_PAGES:
        page = document.new_page()
        if fontfile:
            page.insert_font(fontname="tr", fontfile=fontfile)
            page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), text, fontsize=12, fontname="tr")
        else:
            page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), text, fontsize=12)
    document.save(path)
    document.close()
    return path


def write_scanned_like_pdf(path: Path) -> Path:
    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect(pymupdf.Rect(72, 72, 300, 200), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
    document.save(path)
    document.close()
    return path


@pytest.fixture(autouse=True)
def clean_runtime_state():
    from app.main import CHAT_HISTORY
    from app.store import store

    store.clear()
    CHAT_HISTORY.clear()
    yield
    store.clear()
    CHAT_HISTORY.clear()


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    return write_sample_pdf(tmp_path / "ornek-belge.pdf")


@pytest.fixture
def scanned_pdf(tmp_path: Path) -> Path:
    return write_scanned_like_pdf(tmp_path / "taranmis.pdf")
