"""Tests for BM25, search-key normalization, retrieval metrics and the evaluation loop."""

import math
from pathlib import Path

import pytest

from vimath_rag.eval import retrieval_metrics as rm
from vimath_rag.eval.retrieval_eval import evaluate_retriever, missing_gold_ids, summarize
from vimath_rag.ingest.normalize import fold_i_y, normalize_tone_marks
from vimath_rag.retrievers.bm25 import BM25Retriever, TokenizerConfig, tokenize_vi
from vimath_rag.schemas import Chunk, GoldItem

A, B, C, D = (f"g6-b0{i}-definition-01" for i in (1, 2, 3, 4))
EVAL_CFG = {
    "k_values": [1, 3],
    "mrr_k": 10,
    "ndcg_k": 10,
    "relevance": {"gold": 2, "supporting": 1},
    "out_of_grade_before_filter": True,
}


def _chunk(chunk_id: str, text: str, title: str = "Bài") -> Chunk:
    unit = "-".join(chunk_id.split("-")[:2])
    return Chunk(
        chunk_id=chunk_id,
        grade=int(chunk_id[1]),
        volume=1,
        unit_id=unit,
        lesson_title=title,
        type="definition",
        text=text,
        page_start=1,
        page_end=1,
        extraction="ocr",
        source_file="x.pdf",
        corpus_version="t",
    )


CHUNKS = [
    _chunk(A, "Số tròn là số có dạng tròn."),
    _chunk(B, "Số méo là số không tròn, viết là $a \\vdots b$."),
    _chunk("g8-b01-definition-01", "Số tròn, số tròn, số tròn."),
    _chunk(D, "Hình vuông.", title="Tứ giác"),
]


@pytest.fixture
def bm25() -> BM25Retriever:
    retriever = BM25Retriever(context_fields=["lesson_title"])
    retriever.build(CHUNKS)
    return retriever


# --- metrics, computed by hand ------------------------------------------------------------------


def test_hit_recall_mrr() -> None:
    ranked = [C, A, D, B]
    assert [rm.hit_at_k(ranked, {A, B}, k) for k in (1, 2)] == [0.0, 1.0]
    assert [rm.recall_at_k(ranked, {A, B}, k) for k in (1, 2, 4)] == [0.0, 0.5, 1.0]
    assert rm.mrr_at_k(ranked, {A, B}) == 0.5
    assert rm.mrr_at_k(ranked, {B}, k=3) == 0.0


def test_ndcg_graded() -> None:
    # Gains 2^rel - 1: gold 3, supporting 1. Ranking: supporting, nothing, gold.
    dcg = 1 / math.log2(2) + 3 / math.log2(4)
    ideal = 3 / math.log2(2) + 1 / math.log2(3)
    assert rm.ndcg_at_k([B, C, A], {A: 2, B: 1}) == pytest.approx(dcg / ideal)
    assert rm.ndcg_at_k([A, B], {A: 2, B: 1}) == pytest.approx(1.0)
    assert rm.ndcg_at_k([], {A: 2}) == 0.0


def test_unit_hit_and_out_of_grade() -> None:
    assert rm.unit_hit_at_k(["g6-b01-example-05"], {"g6-b01"}, 1) == 1.0
    assert rm.unit_hit_at_k(["g6-b10-example-05"], {"g6-b01"}, 1) == 0.0
    assert rm.out_of_grade_at_k([6, 8, 9, 6], 7, 4) == 0.5
    assert rm.out_of_grade_at_k([], 7, 4) == 0.0


def test_metrics_reject_missing_gold_and_bad_k() -> None:
    with pytest.raises(ValueError, match="gold"):
        rm.recall_at_k([A], [], 5)
    with pytest.raises(ValueError, match="k must"):
        rm.hit_at_k([A], [A], 0)


# --- search keys --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("new", "old"),
    [("luỹ thừa", "lũy thừa"), ("hoà", "hòa"), ("quý", "quý"), ("loại", "loại"), ("khoẻ", "khỏe")],
)
def test_tone_marks(new: str, old: str) -> None:
    assert normalize_tone_marks(new) == old
    assert normalize_tone_marks(old, "new") == new


def test_fold_i_y_only_in_open_syllables() -> None:
    assert fold_i_y("định lý kỹ thuật mây ý tỷ") == "định lí kĩ thuật mây ý tỉ"


def test_tokenize_math_and_numbers() -> None:
    tokens = tokenize_vi(r"[Hình 1.2] $\frac{1}{2}$, $1\,985 \cdot 3,5$ và $a^2 \text{ cm}$ LUỸ")
    assert tokens == ["frac", "1", "2", "1985", "3,5", "và", "a", "2", "cm", "lũy"]
    assert "frac" not in tokenize_vi(r"$\frac12$", TokenizerConfig(keep_latex_commands=False))


# --- BM25 and evaluation ------------------------------------------------------------------------


def test_bm25_ranks_and_filters_by_grade(bm25: BM25Retriever) -> None:
    everything = [r.chunk_id for r in bm25.retrieve("số tròn")]
    assert everything[0] == "g8-b01-definition-01"
    filtered = bm25.retrieve("số tròn", grade=6)
    assert [r.chunk_id for r in filtered] == [A, B]
    assert [r.rank for r in filtered] == [1, 2]
    assert bm25.retrieve("???") == []
    assert bm25.retrieve("xyz") == []


def test_bm25_uses_context_fields(bm25: BM25Retriever) -> None:
    assert [r.chunk_id for r in bm25.retrieve("tứ giác")] == [D]


def test_bm25_save_and_load(bm25: BM25Retriever, tmp_path: Path) -> None:
    bm25.save(tmp_path)
    loaded = BM25Retriever.load(tmp_path)
    assert loaded.retrieve("số méo", grade=6) == bm25.retrieve("số méo", grade=6)
    assert loaded.context_fields == ("lesson_title",)
    assert not any("tròn, viết" in p.read_text("utf-8") for p in tmp_path.glob("*.json"))


def test_evaluation_loop(bm25: BM25Retriever) -> None:
    items = [
        GoldItem(
            qid="q0001",
            question="Số tròn?",
            grade=6,
            qtype="definition",
            gold_chunk_ids=[A],
            supporting_chunk_ids=[B],
            split="dev",
        )
    ]
    assert missing_gold_ids(items, {A}) == {"q0001": [B]}
    rows = evaluate_retriever(bm25, items, EVAL_CFG)
    assert rows[0]["retrieved"] == [A, B]
    assert rows[0]["ndcg@10"] == pytest.approx(1.0)
    assert rows[0]["out_of_grade@1"] == 1.0  # the grade 8 chunk comes first without the filter
    summary = summarize(rows)
    assert summary["all"]["recall@1"] == summary["definition"]["recall@1"] == 1.0
    assert summary["all"]["n"] == 1
