"""Tests for concept matching, KG building, the curriculum rules and the committed graph."""

import json
from pathlib import Path

import networkx as nx
import pytest

from vimath_rag.config import load_config, resolve_path
from vimath_rag.kg.build import (
    CONCEPT_FIELDS,
    EDGE_FIELDS,
    LESSON_FIELDS,
    build_graph,
    derive_lessons,
    derive_usage,
    graph_stats,
    kg_review_sheet,
    load_graph,
    save_graph,
    write_rows,
)
from vimath_rag.kg.linking import ConceptMatcher, link_chunks_to_concepts
from vimath_rag.kg.schema import KGValidationError, load_kg_schema, validate_graph
from vimath_rag.schemas import Chunk, load_golden_set

CFG = load_config("corpus")["kg_build"]
SCHEMA = load_kg_schema(resolve_path(CFG["schema"]))


def _chunk(unit: str, n: int, text: str, lesson: int | None = 1) -> Chunk:
    return Chunk(
        chunk_id=f"{unit}-explanation-{n:02d}",
        grade=6,
        volume=1,
        unit_id=unit,
        chapter=1,
        chapter_title="SỐ VUI",
        lesson=lesson,
        lesson_title=f"Bài {lesson}",
        type="explanation",
        text=text,
        page_start=1,
        page_end=1,
        extraction="ocr",
        source_file="toan6_tap1.pdf",
        corpus_version="t",
    )


CHUNKS = [
    _chunk("g6-b01", 1, "Số tròn là số vui. Sau này ta học số méo."),
    _chunk("g6-b02", 1, "Số méo không phải là số tròn.", lesson=2),
    _chunk("g6-b02", 2, "Số tròn và số méo.", lesson=2),
    _chunk("g6-c01-btcc", 1, "Tìm số méo.", lesson=None),
]


def _concept(cid: str, name: str, lesson: str, **extra: str) -> dict[str, str]:
    row = dict.fromkeys(CONCEPT_FIELDS, "")
    row |= {"id": cid, "name": name, "kind": "concept", "grade_introduced": "6"}
    return row | {"introduced_in": lesson, "status": "accepted"} | extra


def _write(tmp_path: Path, concepts: list[dict], edges: list[tuple]) -> tuple[Path, Path]:
    curated, derived = tmp_path / "curated", tmp_path / "derived"
    write_rows(curated / "concepts.csv", CONCEPT_FIELDS, concepts)
    rows = [dict(zip(EDGE_FIELDS, e, strict=True)) for e in edges]
    write_rows(curated / "edges.csv", EDGE_FIELDS, rows)
    write_rows(derived / "lessons.csv", LESSON_FIELDS, derive_lessons(CHUNKS))
    return curated, derived


ROUND = _concept("so-tron", "Số tròn", "g6-b01", aliases="số vui; con số vui")
WARPED = _concept("so-meo", "Số méo", "g6-b02")


def _graph(tmp_path: Path, concepts=(ROUND, WARPED), edges=()) -> nx.MultiDiGraph:
    return build_graph(*_write(tmp_path, list(concepts), list(edges)), with_usage=False)


def test_matcher_prefers_the_longest_name() -> None:
    matcher = ConceptMatcher({"uoc": ["ước"], "ucln": ["ước chung lớn nhất", "ƯCLN"]})
    assert matcher.find("Tìm Ước chung  lớn nhất") == ["ucln"]
    assert matcher.find("ƯCLN là một ước") == ["ucln", "uoc"]
    assert matcher.find("nước") == []


def test_matcher_ignores_spelling_variants() -> None:
    matcher = ConceptMatcher({"ti-so": ["tỉ số"], "luy-thua": ["luỹ thừa"]})
    assert matcher.find("tỷ số của lũy thừa") == ["ti-so", "luy-thua"]


def test_matcher_rejects_shared_names() -> None:
    with pytest.raises(ValueError, match="names both a and b"):
        ConceptMatcher({"a": ["số tròn"], "b": ["Số Tròn"]})


def test_chunks_link_only_to_concepts_already_introduced(tmp_path: Path) -> None:
    links = link_chunks_to_concepts(_graph(tmp_path), CHUNKS)
    assert list(links.values()) == [
        ["so-tron"],
        ["so-meo", "so-tron"],
        ["so-tron", "so-meo"],
        ["so-meo"],
    ]


def test_usage_needs_enough_chunks_outside_the_home_lesson(tmp_path: Path) -> None:
    graph = _graph(tmp_path)
    expected = [{"concept": "so-tron", "lesson": "g6-b02", "n_chunks": 2}]
    assert derive_usage(graph, CHUNKS, min_chunks=2) == expected
    assert derive_usage(graph, CHUNKS, min_chunks=3) == []


def test_build_keeps_requested_statuses(tmp_path: Path) -> None:
    edges = [("so-tron", "prerequisite_of", "so-meo", "candidate")]
    dirs = _write(tmp_path, [ROUND, WARPED | {"status": "candidate"}], edges)
    accepted = build_graph(*dirs, with_usage=False)
    assert "so-meo" not in accepted
    both = build_graph(*dirs, statuses=["accepted", "candidate"], with_usage=False)
    validate_graph(both, SCHEMA)
    assert both.has_edge("so-tron", "so-meo", key="prerequisite_of")
    assert both.nodes["so-tron"]["aliases"] == ["số vui", "con số vui"]
    assert graph_stats(both)["unreviewed"] == 2
    assert "cần biết trước: Số tròn" in kg_review_sheet(both)


def test_build_rejects_bad_rows(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown concept ids"):
        _graph(tmp_path, edges=[("so-tron", "related_to", "so-la", "accepted")])
    with pytest.raises(ValueError, match="status 'ok'"):
        _graph(tmp_path, [ROUND | {"status": "ok"}])
    with pytest.raises(ValueError, match="unknown lesson"):
        _graph(tmp_path, [ROUND | {"introduced_in": "g6-b99"}])
    with pytest.raises(ValueError, match="duplicate concept ids"):
        _graph(tmp_path, [ROUND, ROUND])


def test_prerequisite_must_not_be_introduced_later(tmp_path: Path) -> None:
    graph = _graph(tmp_path, edges=[("so-meo", "prerequisite_of", "so-tron", "accepted")])
    with pytest.raises(KGValidationError, match="'so-meo' is introduced later"):
        validate_graph(graph, SCHEMA)


def test_concept_needs_an_introducing_lesson_of_its_grade(tmp_path: Path) -> None:
    graph = _graph(tmp_path, [ROUND | {"introduced_in": ""}, WARPED | {"grade_introduced": "7"}])
    with pytest.raises(KGValidationError, match="2 KG schema violation"):
        validate_graph(graph, SCHEMA)


def test_committed_graph_is_valid_and_matches_the_csv_files(tmp_path: Path) -> None:
    graph = build_graph(
        resolve_path(CFG["curated_dir"]), resolve_path(CFG["derived_dir"]), statuses=CFG["statuses"]
    )
    validate_graph(graph, SCHEMA)
    ConceptMatcher.from_graph(graph)  # no ambiguous names
    save_graph(graph, tmp_path / "graph.json")
    committed = resolve_path(CFG["output"])
    rebuilt = json.loads((tmp_path / "graph.json").read_text(encoding="utf-8"))
    assert rebuilt == json.loads(committed.read_text(encoding="utf-8")), (
        "run: uv run python scripts/build_kg.py"
    )
    assert nx.utils.graphs_equal(load_graph(committed), graph)


def test_golden_concepts_exist_in_the_graph() -> None:
    graph = load_graph(resolve_path(CFG["output"]))
    items = load_golden_set(resolve_path(load_config("eval")["golden_set"]))
    unknown = {c for item in items for c in item.gold_concept_ids if c not in graph}
    assert unknown == set()
