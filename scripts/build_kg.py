"""Build and validate the curriculum knowledge graph.

Examples:
    uv run python scripts/build_kg.py                 # CSV files -> data/kg/graph.json
    uv run python scripts/build_kg.py --derive        # first refresh lessons/usage from the corpus
    uv run python scripts/build_kg.py --validate data/kg/example_graph.json

Every build also writes a review sheet (``data/processed/kg_review.md``). To review, edit
``data/kg/curated/*.csv``: set ``status`` to ``accepted`` or ``rejected``, then build again.
"""

import argparse
import sys
from typing import Any

import networkx as nx

from vimath_rag.config import load_config, resolve_path
from vimath_rag.kg.build import (
    LESSON_FIELDS,
    USAGE_FIELDS,
    build_graph,
    derive_lessons,
    derive_usage,
    graph_stats,
    kg_review_sheet,
    load_graph,
    save_graph,
    write_rows,
)
from vimath_rag.kg.linking import introduced_in, link_chunks_to_concepts
from vimath_rag.kg.schema import KGValidationError, load_kg_schema, validate_graph
from vimath_rag.schemas import Chunk, read_jsonl


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build / validate the curriculum KG.")
    parser.add_argument("--config", default="configs/corpus.yaml", help="config with kg_build")
    parser.add_argument("--validate", metavar="GRAPH_JSON", help="only validate this graph file")
    parser.add_argument(
        "--derive", action="store_true", help="recompute derived/*.csv from the chunks first"
    )
    return parser.parse_args(argv)


def derive(cfg: dict[str, Any]) -> None:
    """Write ``lessons.csv`` and ``usage.csv`` from the corpus and print linking gaps."""
    chunks = list(read_jsonl(resolve_path(load_config("retrievers")["chunks_path"]), Chunk))
    curated, derived = resolve_path(cfg["curated_dir"]), resolve_path(cfg["derived_dir"])
    write_rows(derived / "lessons.csv", LESSON_FIELDS, derive_lessons(chunks))
    graph = build_graph(curated, derived, statuses=cfg["statuses"], with_usage=False)
    usage = derive_usage(graph, chunks, min_chunks=cfg["usage_min_chunks"])
    write_rows(derived / "usage.csv", USAGE_FIELDS, usage)

    links = link_chunks_to_concepts(graph, chunks)
    linked = {(concept, c.unit_id) for c in chunks for concept in links[c.chunk_id]}
    home = introduced_in(graph)
    unseen = [concept for concept, lesson in home.items() if (concept, lesson) not in linked]
    lessons = {n for n, t in graph.nodes(data="type") if t == "lesson"}
    n_linked = sum(bool(v) for v in links.values())
    print(f"chunks linked to a concept: {n_linked}/{len(chunks)}")
    print(f"concepts never named in the lesson that introduces them: {unseen}")
    print(f"lessons that introduce no concept: {sorted(lessons - set(home.values()))}")


def check(graph: nx.MultiDiGraph, cfg: dict[str, Any]) -> None:
    try:
        validate_graph(graph, load_kg_schema(resolve_path(cfg["schema"])))
    except KGValidationError as exc:
        raise SystemExit(str(exc)) from exc


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    cfg = load_config(args.config)["kg_build"]
    if args.validate:
        graph = load_graph(resolve_path(args.validate))
        check(graph, cfg)
        print(
            f"OK {args.validate}: {graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges"
        )
        return
    if args.derive:
        derive(cfg)
    graph = build_graph(
        resolve_path(cfg["curated_dir"]), resolve_path(cfg["derived_dir"]), statuses=cfg["statuses"]
    )
    check(graph, cfg)
    save_graph(graph, resolve_path(cfg["output"]))
    review = resolve_path(cfg["review_sheet"])
    review.parent.mkdir(parents=True, exist_ok=True)
    review.write_text(kg_review_sheet(graph), encoding="utf-8")
    for key, n in graph_stats(graph).items():
        print(f"{key:40} {n}")
    print(f"wrote {cfg['output']} and {cfg['review_sheet']}")


if __name__ == "__main__":
    main()
