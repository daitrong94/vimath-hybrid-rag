"""Search the chunks from the command line, e.g. to find gold chunk ids while annotating.

Examples:
    uv run python scripts/search.py "số nguyên tố là gì" --grade 6
    uv run python scripts/search.py "chia hết" --type theorem --full
    uv run python scripts/search.py --unit g6-b10          # list a whole lesson

Use several queries and also read the lesson (``--unit``) when annotating: gold chunks found with a
single method would favour that method in the benchmark (docs/DATA.md, section 5.4).
"""

import argparse
import sys
import textwrap

from vimath_rag.api import retrieve
from vimath_rag.config import load_config, resolve_path
from vimath_rag.schemas import Chunk, ChunkType, read_jsonl


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Search textbook chunks.")
    parser.add_argument("query", nargs="?", help="question or keywords")
    parser.add_argument("--grade", type=int, choices=[6, 7, 8, 9])
    parser.add_argument("--method", default="bm25")
    parser.add_argument("--type", choices=[t.value for t in ChunkType], help="keep one chunk type")
    parser.add_argument("--unit", help="list the chunks of one unit, e.g. g6-b10")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--full", action="store_true", help="print whole chunks")
    return parser.parse_args(argv)


def show(chunk: Chunk, prefix: str, *, full: bool) -> None:
    lesson = f"Bài {chunk.lesson}. " if chunk.lesson else ""
    label = f" [{chunk.label}]" if chunk.label else ""
    print(
        f"{prefix}{chunk.chunk_id}{label}  {lesson}{chunk.lesson_title}, tr. PDF {chunk.page_start}"
    )
    text = chunk.text if full else textwrap.shorten(chunk.text, 220, placeholder=" ...")
    print(textwrap.indent(text, "    ") + "\n")


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    if args.unit:
        path = resolve_path(load_config("retrievers")["chunks_path"])
        chunks = [c for c in read_jsonl(path, Chunk) if c.unit_id == args.unit]
        for chunk in chunks:
            if args.type in (None, chunk.type):
                show(chunk, "", full=args.full)
    elif args.query:
        depth = args.k if args.type is None else 1000
        results = retrieve(args.query, grade=args.grade, method=args.method, k=depth)
        kept = [r for r in results if r.chunk and args.type in (None, r.chunk.type)][: args.k]
        for r in kept:
            assert r.chunk is not None
            show(r.chunk, f"{r.rank}. ({r.score:.2f}) ", full=args.full)
    else:
        raise SystemExit("give a query or --unit")


if __name__ == "__main__":
    main()
