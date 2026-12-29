"""Tests for the graph retriever on a small synthetic curriculum."""

from collections.abc import Sequence

import networkx as nx
import numpy as np
import pytest

from vimath_rag.retrievers.graph import GraphRetriever
from vimath_rag.schemas import Chunk


def _chunk(unit: str, kind: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=f"{unit}-{kind}-01",
        grade=int(unit[1]),
        volume=1,
        unit_id=unit,
        lesson=int(unit[-2:]),
        lesson_title="Bài",
        type=kind,
        text=text,
        page_start=1,
        page_end=1,
        extraction="ocr",
        source_file="x.pdf",
        corpus_version="t",
    )


CHUNKS = [
    _chunk("g6-b01", "definition", "Số tròn là số vui."),
    _chunk("g6-b01", "exercise", "Tìm số tròn."),
    _chunk("g6-b02", "definition", "Số méo là số buồn."),
    _chunk("g7-b01", "definition", "Số vuông có bốn góc."),
    _chunk("g7-b01", "explanation", "Nhắc lại số méo và số vuông."),
]
ROUND, ROUND_EXERCISE, WARPED, SQUARE, RECALL = (c.chunk_id for c in CHUNKS)


def _graph() -> nx.MultiDiGraph:
    """so-tron -> so-meo -> so-vuong (prerequisites), one lesson each."""
    graph = nx.MultiDiGraph()
    names = {"so-tron": "Số tròn", "so-meo": "Số méo", "so-vuong": "Số vuông"}
    for (concept, name), lesson in zip(names.items(), ("g6-b01", "g6-b02", "g7-b01"), strict=True):
        graph.add_node(lesson, type="lesson", grade=int(lesson[1]), number=int(lesson[-2:]))
        graph.add_node(concept, type="concept", name=name, aliases=[])
        graph.add_edge(concept, lesson, type="appears_in_lesson", role="introduced")
    graph.add_edge("so-tron", "so-meo", type="prerequisite_of")
    graph.add_edge("so-meo", "so-vuong", type="prerequisite_of")
    return graph


def _retriever(**overrides) -> GraphRetriever:
    options = {
        "type_weights": {"definition": 1.0, "explanation": 0.5, "exercise": 0.3},
        "prerequisite_cues": ["trước khi"],
    }
    return GraphRetriever(_graph(), CHUNKS, **(options | overrides))


def _ids(retriever: GraphRetriever, question: str, **kwargs) -> list[str]:
    return [r.chunk_id for r in retriever.retrieve(question, **kwargs)]


@pytest.mark.parametrize("expansion", ["ppr", "bfs"])
def test_linked_concept_comes_first_then_its_neighbours(expansion: str) -> None:
    retriever = _retriever(expansion=expansion)
    results = retriever.retrieve("Số méo là gì?")
    assert results[0].chunk_id == WARPED
    assert {r.chunk_id for r in results} == set(retriever._chunk_ids)
    assert [r.rank for r in results] == list(range(1, len(results) + 1))
    assert _ids(retriever, "số méo", k=2) == [r.chunk_id for r in results[:2]]


def test_ppr_scores_match_a_direct_solution() -> None:
    retriever = _retriever(ppr_alpha=0.4)
    n = len(retriever._nodes)
    start = np.eye(n)[retriever._row["so-meo"]]
    step = retriever._related / retriever._related.sum(axis=1, keepdims=True)
    expected = 0.6 * start @ np.linalg.inv(np.eye(n) - 0.4 * step)
    for concept, score in retriever.score_concepts("số méo").items():
        assert score == pytest.approx(expected[retriever._row[concept]])


def test_bfs_stops_after_max_hops() -> None:
    assert set(_retriever(expansion="bfs", max_hops=1).score_concepts("số tròn")) == {
        "so-tron",
        "so-meo",
    }


@pytest.mark.parametrize("expansion", ["ppr", "bfs"])
def test_prerequisite_questions_walk_backwards(expansion: str) -> None:
    retriever = _retriever(expansion=expansion)
    question = "Trước khi học số vuông, em cần học gì?"
    assert list(retriever.score_concepts(question)) == ["so-meo", "so-tron"]
    assert _ids(retriever, question, k=1) == [WARPED]
    assert SQUARE not in _ids(retriever, question)
    # Nothing comes before the first concept: answer with the concept itself.
    assert _ids(retriever, "Trước khi học số tròn cần gì?", k=1) == [ROUND]


def test_chunk_type_and_home_lesson_weights() -> None:
    ranked = _ids(_retriever(), "số tròn")
    assert ranked.index(ROUND) < ranked.index(ROUND_EXERCISE)
    ranked = _ids(_retriever(type_weights={}, concept_count_penalty=0), "số méo")
    assert ranked.index(WARPED) < ranked.index(RECALL)


def test_grade_filter_and_index_types() -> None:
    assert SQUARE not in _ids(_retriever(), "số vuông", grade=6)
    assert SQUARE in _ids(_retriever(), "số vuông", grade=7)
    assert ROUND_EXERCISE not in _ids(_retriever(index_types=["definition"]), "số tròn")


def test_embedding_fallback_only_when_no_name_matches() -> None:
    def encode(texts: Sequence[str]) -> np.ndarray:
        rows = [["tròn" in t.lower() or "bánh xe" in t, "méo" in t, 0.1] for t in texts]
        vectors = np.array(rows, dtype=np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    question = "Cái bánh xe là số gì?"
    assert _ids(_retriever(), question) == []
    retriever = _retriever(encoder=encode, fallback_top_m=1)
    assert [c for c, _ in retriever.link_concepts(question)] == ["so-tron"]
    assert _ids(retriever, question, k=1) == [ROUND]
    assert retriever.link_concepts("Số méo và bánh xe") == [("so-meo", 1.0)]
    assert _ids(retriever, " ") == []


def test_unknown_expansion() -> None:
    with pytest.raises(ValueError, match="unknown expansion"):
        _retriever(expansion="dfs")
