"""Check the golden set and write a review sheet with the text of every labelled chunk.

Examples:
    uv run python scripts/check_golden.py
    uv run python scripts/check_golden.py --golden data/golden_set/golden_v1.jsonl --no-review

The review sheet (default ``data/processed/golden_review.md``) contains textbook text and is
git-ignored; open it in an editor and compare each question with its chunks.
"""

import argparse
import sys

from vimath_rag.config import load_config, resolve_path
from vimath_rag.eval.golden import golden_problems, review_sheet
from vimath_rag.schemas import Chunk, load_golden_set, read_jsonl


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check the golden set.")
    parser.add_argument("--config", default="configs/eval.yaml", help="evaluation config")
    parser.add_argument("--golden", help="override the golden-set path from the config")
    parser.add_argument("--review", help="override the review-sheet path from the config")
    parser.add_argument("--no-review", action="store_true", help="only run the checks")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    cfg = load_config(args.config)
    items = load_golden_set(resolve_path(args.golden or cfg["golden_set"]))
    chunks_path = resolve_path(load_config("retrievers")["chunks_path"])
    chunks = {c.chunk_id: c for c in read_jsonl(chunks_path, Chunk)}
    problems = golden_problems(items, chunks, cfg["golden_design"]["per_cell"])
    print(f"{len(items)} questions, {len(problems)} problems")
    for problem in problems:
        print(f"  {problem}")
    if not args.no_review:
        path = resolve_path(args.review or cfg["golden_design"]["review_sheet"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(review_sheet(items, chunks), encoding="utf-8")
        print(f"review sheet: {path}")
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
