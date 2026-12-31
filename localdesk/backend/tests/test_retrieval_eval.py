from app.retrieval import Chunk, retrieve


CASES = [
    {
        "name": "exact_keyword",
        "question": "KDV oranı nedir?",
        "chunks": [
            Chunk(page=1, text="Şirket unvanı Marmara Denetim Ltd. Şti.", filename="a.pdf"),
            Chunk(page=2, text="Genel KDV oranı yüzde 20 olarak uygulanır.", filename="a.pdf"),
        ],
        "expected_page": 2,
    },
    {
        "name": "different_terminology",
        "question": "KDV oranı kaç?",
        "chunks": [
            Chunk(page=1, text="Katma değer vergisi oranı yüzde 20 olarak belirlenmiştir.", filename="a.pdf"),
        ],
        "expected_page": 1,
    },
    {
        "name": "turkish_synonym",
        "question": "sertifikaları listele",
        "chunks": [
            Chunk(page=1, text="Certificates: ISO 27001 Lead Auditor.", filename="cv.pdf"),
        ],
        "expected_page": 1,
    },
    {
        "name": "amount",
        "question": "danışmanlık tutarı nedir?",
        "chunks": [
            Chunk(page=3, text="Aylık danışmanlık tutarı 15000 TL olarak kararlaştırılmıştır.", filename="sozlesme.pdf"),
        ],
        "expected_page": 3,
    },
    {
        "name": "date",
        "question": "sözleşme tarihi nedir?",
        "chunks": [
            Chunk(page=1, text="Sözleşme tarihi 15 Mart 2025 olarak yazılmıştır.", filename="sozlesme.pdf"),
        ],
        "expected_page": 1,
    },
    {
        "name": "percentage",
        "question": "indirimli oran yüzde kaç?",
        "chunks": [
            Chunk(page=2, text="İndirimli KDV oranı yüzde 10 olan teslimler gıda ürünleridir.", filename="a.pdf"),
        ],
        "expected_page": 2,
    },
    {
        "name": "multi_page",
        "question": "özel denetim kodu nedir?",
        "chunks": [
            Chunk(page=1, text="Giriş bölümü genel açıklamadır.", filename="rapor.pdf"),
            Chunk(page=4, text="Özel denetim kodu LD-9041 olarak yazılmıştır.", filename="rapor.pdf"),
        ],
        "expected_page": 4,
    },
]


def test_retrieval_evaluation_hit_at_1():
    hits_at_1 = 0
    for case in CASES:
        hits = retrieve(case["question"], case["chunks"], limit=3)
        assert hits, case["name"]
        if hits[0].page == case["expected_page"]:
            hits_at_1 += 1
    accuracy = hits_at_1 / len(CASES)
    assert accuracy >= 0.85, f"retrieval hit@1={accuracy:.2f}"


def test_retrieval_finds_both_pages_in_multi_document_conflict():
    chunks = [
        Chunk(page=1, text="Genel KDV oranı yüzde 20 olarak uygulanır.", filename="kdv-a.pdf", document_id="a"),
        Chunk(page=1, text="Genel KDV oranı yüzde 18 olarak uygulanır.", filename="kdv-b.pdf", document_id="b"),
    ]
    hits = retrieve("KDV oranı kaç?", chunks, limit=4)
    filenames = {chunk.filename for chunk in hits}
    assert filenames == {"kdv-a.pdf", "kdv-b.pdf"}
