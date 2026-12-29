import json
from pathlib import Path

from app.pdf_extract import extract_pdf_pages
from app.retrieval import chunks_from_pages, retrieve


QUESTIONS_PATH = Path(__file__).resolve().parents[2] / "tests" / "questions.json"


def test_ten_turkish_questions_match_expected_pages(sample_pdf: Path):
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    assert len(questions) == 10
    pages = extract_pdf_pages(sample_pdf)
    chunks = chunks_from_pages(pages)

    missing = [item for item in questions if item["expected_pages"] == []]
    present = [item for item in questions if item["expected_pages"]]
    assert len(missing) == 2
    assert len(present) == 8

    for item in present:
        hits = retrieve(item["question"], chunks, limit=3)
        assert hits, item["question"]
        assert hits[0].page in item["expected_pages"], item["question"]
        for needle in item["expected_answer_contains"]:
            assert needle.lower() in hits[0].text.lower() or any(
                needle.lower() in hit.text.lower() for hit in hits
            )

    for item in missing:
        hits = retrieve(item["question"], chunks, limit=3)
        assert hits == [], item["question"]
