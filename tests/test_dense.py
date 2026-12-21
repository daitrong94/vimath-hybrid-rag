"""Tests for the dense index with a toy encoder: no model, no torch.

They need faiss, which is not in the default environment: CI and Colab install it.
"""

import re
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest

from vimath_rag.retrievers.dense import DenseRetriever
from vimath_rag.schemas import Chunk

pytest.importorskip("faiss")

VOCABULARY = ["tròn", "méo", "vuông", "góc"]


class ToyDense(DenseRetriever):
    """Embeds a text as normalized counts of the ``VOCABULARY`` words (plus a small bias)."""

    def encode(self, texts: Sequence[str], *, progress: bool = False) -> np.ndarray:
        self.encoded = list(texts)
        counts = [[re.findall(r"\w+", t.lower()).count(w) for w in VOCABULARY] for t in texts]
        vectors = np.array([[*c, 0.1] for c in counts], dtype=np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def count_truncated(self, texts: Sequence[str]) -> int:
        return sum(len(t.split()) > self.max_seq_length for t in texts)


def _chunk(chunk_id: str, text: str, title: str = "Bài") -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        grade=int(chunk_id[1]),
        volume=1,
        unit_id="-".join(chunk_id.split("-")[:2]),
        lesson_title=title,
        type="definition",
        text=text,
        page_start=1,
        page_end=1,
        extraction="ocr",
        source_file="x.pdf",
        corpus_version="t",
    )


ROUND, BOTH, ROUND8, SQUARE = (
    f"{unit}-definition-01" for unit in ("g6-b01", "g6-b02", "g8-b01", "g7-b01")
)
CHUNKS = [
    _chunk(ROUND, "Tròn, tròn, méo."),
    _chunk(BOTH, "Tròn, méo, méo."),
    _chunk(ROUND8, "Tròn."),
    _chunk(SQUARE, "Bốn cạnh.", title="Hình vuông"),
]


@pytest.fixture
def dense() -> ToyDense:
    retriever = ToyDense("toy", context_fields=["lesson_title"])
    retriever.build(CHUNKS)
    return retriever


def test_ranks_by_cosine_and_filters_by_grade(dense: ToyDense) -> None:
    results = dense.retrieve("tròn", k=3)
    assert [r.chunk_id for r in results] == [ROUND8, ROUND, BOTH]
    assert [r.rank for r in results] == [1, 2, 3]
    assert results[0].score == pytest.approx(1.0)
    # The filter applies before the top-k cut, and k may exceed the number of allowed chunks.
    assert [r.chunk_id for r in dense.retrieve("tròn", k=1, grade=6)] == [ROUND]
    assert [r.chunk_id for r in dense.retrieve("tròn", k=10, grade=6)] == [ROUND, BOTH]
    assert dense.retrieve("  ") == []


def test_context_fields_are_embedded(dense: ToyDense) -> None:
    assert dense.retrieve("vuông", k=1)[0].chunk_id == SQUARE


def test_save_and_load(dense: ToyDense, tmp_path: Path) -> None:
    dense.save(tmp_path)
    loaded = ToyDense.load(tmp_path, grade_filter="eq")
    assert loaded.retrieve("méo", grade=6) == dense.retrieve("méo", grade=6)
    assert [r.chunk_id for r in loaded.retrieve("tròn", grade=8)] == [ROUND8]
    assert loaded.context_fields == ("lesson_title",)
    assert "Tròn" not in (tmp_path / "meta.json").read_text("utf-8")


def test_rebuild_encodes_only_changed_chunks(dense: ToyDense) -> None:
    # One chunk edited, one removed, the order changed.
    chunks = [CHUNKS[3], _chunk(ROUND, "Góc."), CHUNKS[2]]
    rebuilt = ToyDense("toy", context_fields=["lesson_title"])
    rebuilt.build(chunks, previous=dense)
    assert rebuilt.encoded == ["Bài\nGóc."]
    assert rebuilt.n_encoded == 1
    fresh = ToyDense("toy", context_fields=["lesson_title"])
    fresh.build(chunks)
    for query in ("tròn", "góc", "vuông"):
        assert rebuilt.retrieve(query) == fresh.retrieve(query)


def test_rebuild_ignores_vectors_of_another_model(dense: ToyDense) -> None:
    other = ToyDense("other-model", context_fields=["lesson_title"])
    other.build(CHUNKS, previous=dense)
    assert other.n_encoded == len(CHUNKS)


def test_counts_truncated_chunks() -> None:
    retriever = ToyDense("toy", max_seq_length=2)
    retriever.build(CHUNKS)
    assert retriever.n_truncated == 2
