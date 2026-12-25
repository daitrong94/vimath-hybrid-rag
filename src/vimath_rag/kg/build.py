"""Build the curriculum KG and read/write it as node-link JSON.

Inputs (CSV, committed; docs/DATA.md, section 6.3):

- ``curated/concepts.csv``, ``curated/edges.csv``: edited by hand, one ``status`` per row.
- ``derived/lessons.csv``, ``derived/usage.csv``: written from the corpus by ``derive_*`` below.

File format (``data/kg/example_graph.json``, ``data/kg/graph.json``)::

    {"graph": {...}, "nodes": [{"id": ..., "type": ..., ...}],
     "edges": [{"source": ..., "target": ..., "type": ..., ...}]}

Edges are stored in a ``MultiDiGraph`` keyed by their type, so each (source, target, type)
appears at most once.
"""

import csv
import json
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import networkx as nx

from vimath_rag.kg.linking import introduced_in, lesson_order, link_chunks_to_concepts
from vimath_rag.schemas import Chunk

STATUSES = ("candidate", "accepted", "rejected")
CONCEPT_FIELDS = ("id", "name", "kind", "grade_introduced", "introduced_in", "aliases", "status")
EDGE_FIELDS = ("source", "type", "target", "status")
LESSON_FIELDS = ("id", "grade", "volume", "number", "title", "chapter", "chapter_title")
USAGE_FIELDS = ("concept", "lesson", "n_chunks")


def load_graph(path: str | Path) -> nx.MultiDiGraph:
    """Load a node-link JSON graph; rejects duplicate nodes/edges and dangling endpoints."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    graph = nx.MultiDiGraph()
    graph.graph.update(data.get("graph", {}))
    for node in data["nodes"]:
        attrs = dict(node)
        node_id = attrs.pop("id")
        if node_id in graph:
            raise ValueError(f"{path}: duplicate node id {node_id!r}")
        graph.add_node(node_id, **attrs)
    for edge in data["edges"]:
        attrs = dict(edge)
        u, v = attrs.pop("source"), attrs.pop("target")
        for endpoint in (u, v):
            if endpoint not in graph:
                raise ValueError(f"{path}: edge references unknown node {endpoint!r}")
        etype = attrs.get("type")
        if graph.has_edge(u, v, key=etype):
            raise ValueError(f"{path}: duplicate edge {u!r} -[{etype}]-> {v!r}")
        graph.add_edge(u, v, key=etype, **attrs)
    return graph


def save_graph(graph: nx.MultiDiGraph, path: str | Path) -> None:
    """Write ``graph`` in the same node-link JSON format as :func:`load_graph` reads."""
    data = {
        "graph": dict(graph.graph),
        "nodes": [{"id": n, **attrs} for n, attrs in graph.nodes(data=True)],
        "edges": [{"source": u, "target": v, **attrs} for u, v, attrs in graph.edges(data=True)],
    }
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_rows(path: Path, fields: Sequence[str]) -> list[dict[str, str]]:
    """Read a CSV file (UTF-8, with or without the BOM Excel adds) and check its header."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != tuple(fields):
            raise ValueError(f"{path}: expected columns {list(fields)}, got {reader.fieldnames}")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path}, line {reader.line_num}: wrong number of cells")
            rows.append({k: v.strip() for k, v in row.items()})
    return rows


def write_rows(path: Path, fields: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _with_status(path: Path, fields: Sequence[str], keep: Collection[str]) -> list[dict[str, str]]:
    rows = read_rows(path, fields)
    for number, row in enumerate(rows, start=2):
        if row["status"] not in STATUSES:
            raise ValueError(f"{path}, line {number}: status {row['status']!r} not in {STATUSES}")
    return [row for row in rows if row["status"] in keep]


def derive_lessons(chunks: Sequence[Chunk]) -> list[dict[str, Any]]:
    """One row per lesson with its chapter, in textbook order (titles come from the table of
    contents)."""
    lessons: dict[str, dict[str, Any]] = {}
    for c in chunks:
        if c.lesson is not None:
            lessons.setdefault(
                c.unit_id,
                {
                    "id": c.unit_id,
                    "grade": c.grade,
                    "volume": c.volume,
                    "number": c.lesson,
                    "title": c.lesson_title,
                    "chapter": c.chapter,
                    "chapter_title": c.chapter_title,
                },
            )
    return list(lessons.values())


def derive_usage(
    graph: nx.MultiDiGraph, chunks: Sequence[Chunk], *, min_chunks: int
) -> list[dict[str, Any]]:
    """Lessons that use a concept introduced elsewhere: at least ``min_chunks`` of the lesson's
    chunks name it. ``graph`` needs the concepts and lessons only."""
    links = link_chunks_to_concepts(graph, chunks)
    counts = Counter(
        (concept, c.unit_id)
        for c in chunks
        if c.lesson is not None
        for concept in links[c.chunk_id]
    )
    home = introduced_in(graph)
    return [
        {"concept": concept, "lesson": lesson, "n_chunks": n}
        for (concept, lesson), n in sorted(
            counts.items(), key=lambda kv: (lesson_order(graph, kv[0][1]), -kv[1], kv[0][0])
        )
        if n >= min_chunks and home.get(concept) != lesson
    ]


def build_graph(
    curated_dir: Path,
    derived_dir: Path,
    *,
    statuses: Collection[str] = ("accepted",),
    with_usage: bool = True,
) -> nx.MultiDiGraph:
    """Build the KG from the CSV files, keeping concept and edge rows whose status is in
    ``statuses``. Edges of a dropped concept are dropped too; edges to unknown ids raise."""
    graph = nx.MultiDiGraph(name="vimath-curriculum-kg")

    def add_edge(source: str, target: str, etype: str, **attrs: Any) -> None:
        if graph.has_edge(source, target, key=etype):
            raise ValueError(f"duplicate edge {source!r} -[{etype}]-> {target!r}")
        graph.add_edge(source, target, key=etype, type=etype, **attrs)

    for row in read_rows(derived_dir / "lessons.csv", LESSON_FIELDS):
        grade, number = int(row["grade"]), int(row["chapter"])
        chapter = f"g{grade}-c{number:02d}"
        if chapter not in graph:
            graph.add_node(
                chapter, type="chapter", grade=grade, number=number, title=row["chapter_title"]
            )
        graph.add_node(
            row["id"],
            type="lesson",
            grade=grade,
            volume=int(row["volume"]),
            chapter=number,
            number=int(row["number"]),
            title=row["title"],
        )
        add_edge(row["id"], chapter, "part_of")

    concepts_path, edges_path = curated_dir / "concepts.csv", curated_dir / "edges.csv"
    known = [row["id"] for row in read_rows(concepts_path, CONCEPT_FIELDS)]
    if repeated := [i for i, n in Counter(known).items() if n > 1]:
        raise ValueError(f"{concepts_path}: duplicate concept ids {repeated}")
    for row in _with_status(concepts_path, CONCEPT_FIELDS, statuses):
        if row["id"] in graph:
            raise ValueError(f"{concepts_path}: {row['id']!r} is also a lesson or chapter id")
        graph.add_node(
            row["id"],
            type="concept",
            name=row["name"],
            kind=row["kind"],
            grade_introduced=int(row["grade_introduced"]),
            aliases=[a.strip() for a in row["aliases"].split(";") if a.strip()],
            status=row["status"],
        )
        if lesson := row["introduced_in"]:
            if graph.nodes.get(lesson, {}).get("type") != "lesson":
                raise ValueError(f"{concepts_path}: {row['id']}: unknown lesson {lesson!r}")
            add_edge(row["id"], lesson, "appears_in_lesson", role="introduced")

    for row in _with_status(edges_path, EDGE_FIELDS, statuses):
        ends = row["source"], row["target"]
        if unknown := [i for i in ends if i not in known]:
            raise ValueError(f"{edges_path}: unknown concept ids {unknown}")
        if all(i in graph for i in ends):
            add_edge(*ends, row["type"], status=row["status"])

    if with_usage:
        for row in read_rows(derived_dir / "usage.csv", USAGE_FIELDS):
            if row["concept"] in graph:
                add_edge(
                    row["concept"],
                    row["lesson"],
                    "appears_in_lesson",
                    role="used",
                    n_chunks=int(row["n_chunks"]),
                )
    return graph


def graph_stats(graph: nx.MultiDiGraph) -> dict[str, int]:
    """Number of nodes and edges per type, and of rows nobody has reviewed yet."""
    stats = Counter(f"node:{t}" for _, t in graph.nodes(data="type"))
    for _, _, attrs in graph.edges(data=True):
        role = f":{attrs['role']}" if "role" in attrs else ""
        stats[f"edge:{attrs['type']}{role}"] += 1
    pending = [s for _, s in graph.nodes(data="status")]
    pending += [s for _, _, s in graph.edges(data="status")]
    stats["unreviewed"] = pending.count("candidate")
    return dict(stats)


def kg_review_sheet(graph: nx.MultiDiGraph) -> str:
    """Markdown list of the concepts of each lesson with their relations, for human review."""
    name = dict(graph.nodes(data="name"))
    home = introduced_in(graph)

    def related(concept: str, etype: str, *, incoming: bool) -> list[str]:
        edges = (
            graph.in_edges(concept, data="type")
            if incoming
            else graph.out_edges(concept, data="type")
        )
        return [name[u if incoming else v] for u, v, t in edges if t == etype and name[v]]

    def entry(concept: str) -> list[str]:
        node = graph.nodes[concept]
        lines = [f"- **{node['name']}** `{concept}` ({node['kind']}, {node['status']})"]
        for title, values in (
            ("tên khác", node["aliases"]),
            ("cần biết trước", related(concept, "prerequisite_of", incoming=True)),
            ("thuộc", related(concept, "part_of", incoming=False)),
            (
                "liên quan",
                related(concept, "related_to", incoming=False)
                + related(concept, "related_to", incoming=True),
            ),
        ):
            if values:
                lines.append(f"  - {title}: {'; '.join(values)}")
        return lines

    lines = ["# Duyệt đồ thị kiến thức", "", "## Khái niệm từ tiểu học", ""]
    for concept, attrs in graph.nodes(data=True):
        if attrs["type"] == "concept" and concept not in home:
            lines += entry(concept)
    by_lesson: dict[str, list[str]] = {}
    for concept, lesson in home.items():
        by_lesson.setdefault(lesson, []).append(concept)
    for lesson, attrs in graph.nodes(data=True):
        if attrs["type"] == "lesson":
            title = f"Toán {attrs['grade']}, Bài {attrs['number']}. {attrs['title']}"
            lines += ["", f"## {title} (`{lesson}`)", ""]
            for concept in by_lesson.get(lesson, []):
                lines += entry(concept)
    return "\n".join(lines) + "\n"
