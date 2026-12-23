"""Tests for the golden-set checks and the review sheet."""

from vimath_rag.eval.golden import golden_problems, review_sheet
from vimath_rag.schemas import Chunk, GoldItem

A, B = "g6-b10-definition-01", "g6-b11-theorem-01"


def _item(qid: str, question: str, split: str = "dev", **kw: object) -> GoldItem:
    fields = {"grade": 6, "qtype": "definition", "gold_chunk_ids": [A], **kw}
    return GoldItem(qid=qid, question=question, split=split, **fields)


def _chunk(chunk_id: str, text: str) -> Chunk:
    unit, kind = "-".join(chunk_id.split("-")[:2]), chunk_id.split("-")[2]
    return Chunk(
        chunk_id=chunk_id,
        grade=6,
        volume=1,
        unit_id=unit,
        lesson_title="Bài",
        type=kind,
        text=text,
        page_start=3,
        page_end=3,
        extraction="ocr",
        source_file="x.pdf",
        corpus_version="t",
    )


def test_a_balanced_file_has_no_problems() -> None:
    items = [_item("q0001", "Số tròn là gì?"), _item("q0002", "Số méo là gì?", split="test")]
    assert golden_problems(items, {A}, {"dev": 1, "test": 1}) == []


def test_reports_unknown_ids_repeats_and_unbalanced_cells() -> None:
    items = [
        _item("q0001", "Số tròn là gì?", supporting_chunk_ids=[B]),
        _item("q0002", "  số TRÒN là gì "),
        _item("q0003", "Số méo?", qtype="formula", split="test"),
    ]
    problems = golden_problems(items, {A}, {"dev": 1, "test": 1})
    assert problems == [
        f"q0001: chunk ids not in the corpus: ['{B}']",
        "q0002: same question as q0001",
        "grade 6 definition dev: 2 questions, expected 1",
        "grade 6 definition test: 0 questions, expected 1",
        "grade 6 formula dev: 0 questions, expected 1",
    ]


def test_review_sheet_shows_the_labelled_chunks() -> None:
    item = _item("q0001", "Số tròn là gì?", supporting_chunk_ids=[B], reference_answer="Tròn.")
    sheet = review_sheet([item], {A: _chunk(A, "Số tròn là\nsố có dạng tròn.")})
    assert "**Số tròn là gì?**" in sheet
    assert f"- [gold] `{A}` (Bài, tr. PDF 3)" in sheet
    assert "  Số tròn là\n  số có dạng tròn." in sheet
    assert f"- [hỗ trợ] `{B}`: KHÔNG CÓ TRONG CORPUS" in sheet
