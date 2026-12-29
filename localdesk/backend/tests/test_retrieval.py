from app.retrieval import Chunk, retrieve


def _chunks() -> list[Chunk]:
    return [
        Chunk(page=1, text="Şirket unvanı Marmara Denetim Ltd. Şti. olarak kayıtlıdır."),
        Chunk(page=2, text="2025 yılı için genel KDV oranı yüzde 20 olarak uygulanır."),
        Chunk(page=3, text="Yıllık izin süresi kıdemi bir yılı dolduran çalışan için 14 gündür."),
        Chunk(page=4, text="Ofis adresi İstanbul Kadıköy Rıhtım Caddesi No 18 şeklindedir."),
    ]


def test_retrieve_ranks_kdv_chunk_and_keeps_page_metadata():
    hits = retrieve("KDV oranı nedir?", _chunks(), limit=2)
    assert hits
    assert hits[0].page == 2
    assert "yüzde 20" in hits[0].text


def test_retrieve_matches_turkish_prefix_and_dotless_i():
    hits = retrieve("izin süresi", _chunks(), limit=2)
    assert hits
    assert hits[0].page == 3


def test_retrieve_returns_empty_when_question_is_absent():
    hits = retrieve("Şirketin Mars ofisi hangi kattadır?", _chunks(), limit=3)
    assert hits == []
