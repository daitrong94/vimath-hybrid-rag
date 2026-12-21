"""Run the retrieval / generation benchmark on the golden set.

Examples:
    uv run python scripts/run_eval.py --golden data/golden_set/examples.jsonl --split all --check
    uv run python scripts/run_eval.py --methods bm25 dense --split dev
    uv run python scripts/run_eval.py --split test
"""

import argparse
import csv
import json
import platform
import subprocess
import time
from collections import Counter
from importlib import metadata
from pathlib import Path

import yaml

from vimath_rag.config import PROJECT_ROOT, load_config, resolve_path
from vimath_rag.eval.retrieval_eval import evaluate_retriever, missing_gold_ids, summarize
from vimath_rag.retrievers import get_retriever
from vimath_rag.schemas import Chunk, load_golden_set, read_jsonl


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate retrieval methods on the golden set.")
    parser.add_argument("--config", default="configs/eval.yaml", help="evaluation config")
    parser.add_argument("--golden", help="override the golden-set path from the config")
    parser.add_argument("--methods", nargs="+", help="override the methods from the config")
    parser.add_argument("--split", choices=["dev", "test", "all"], help="override the split")
    parser.add_argument("--check", action="store_true", help="only validate the golden-set file")
    parser.add_argument("--no-generation", action="store_true", help="retrieval metrics only")
    parser.add_argument("--limit", type=int, help="evaluate only the first N questions")
    parser.add_argument("--run-id", help="name of results/runs/<run_id> (default: timestamp)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    cfg = load_config(args.config)
    golden_path = resolve_path(args.golden or cfg["golden_set"])
    if not golden_path.exists():
        raise SystemExit(
            f"golden set not found: {golden_path}\n"
            "try the format check: --golden data/golden_set/examples.jsonl --split all --check"
        )
    items = load_golden_set(golden_path)
    split = args.split or cfg["split"]
    if split != "all":
        items = [item for item in items if item.split == split]
    if args.limit:
        items = items[: args.limit]
    methods = args.methods or cfg["methods"]
    print(f"{len(items)} questions (split={split}) from {golden_path.name}; methods={methods}")
    print(f"  by type: {dict(Counter(item.qtype.value for item in items))}")
    print(f"  by grade: {dict(sorted(Counter(item.grade for item in items).items()))}")
    if args.check:
        return
    if not items:
        raise SystemExit("no questions selected")

    retrievers_cfg, models_cfg = load_config("retrievers"), load_config("models")
    chunks_path = resolve_path(retrievers_cfg["chunks_path"])
    if not chunks_path.exists():
        raise SystemExit("no chunks yet: run scripts/build_corpus.py --stage chunk")
    chunks = read_jsonl(chunks_path, Chunk)
    if missing := missing_gold_ids(items, {c.chunk_id for c in chunks}):
        raise SystemExit(f"gold ids not in the corpus, fix the golden set first: {missing}")

    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S")
    run_dir = resolve_path(cfg["output"]["runs_dir"]) / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    snapshot = {"eval": cfg, "retrievers": retrievers_cfg, "models": models_cfg, "args": vars(args)}
    (run_dir / "config_snapshot.yaml").write_text(
        yaml.safe_dump(snapshot, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (run_dir / "env.json").write_text(json.dumps(_environment(chunks), indent=2), encoding="utf-8")

    summaries = {}
    with (run_dir / "per_question.jsonl").open("w", encoding="utf-8") as f:
        for method in methods:
            retriever = get_retriever(method, retrievers_cfg, models_cfg)
            rows = evaluate_retriever(retriever, items, cfg["retrieval"])
            summaries[method] = summarize(rows)
            f.writelines(
                json.dumps({"method": method, **r}, ensure_ascii=False) + "\n" for r in rows
            )
    (run_dir / "metrics.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    table = resolve_path(cfg["output"]["tables_dir"]) / f"{run_id}_retrieval.csv"
    _write_table(table, summaries, split)
    print(f"run {run_id}: wrote {run_dir} and {table}")
    # TODO(M5): generation metrics for cfg["generation"]["methods"] within cfg["budget"];
    #           bootstrap confidence intervals between methods.


def _environment(chunks: list[Chunk]) -> dict[str, object]:
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=PROJECT_ROOT
    )
    packages = ["bm25s", "numpy", "faiss-cpu", "sentence-transformers", "torch"]
    installed = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    return {
        "commit": commit.stdout.strip() or None,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "packages": {p: installed[p] for p in packages if p in installed},
        "corpus_version": sorted({c.corpus_version for c in chunks}),
        "n_chunks": len(chunks),
    }


def _write_table(path: Path, summaries: dict[str, dict[str, dict[str, float]]], split: str) -> None:
    """One row per method and question group; also printed as the main columns."""
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = list(next(iter(summaries.values()))["all"])
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["method", "split", "group", *columns])
        for method, groups in summaries.items():
            for group, values in groups.items():
                cells = [values["n"], *(f"{values[c]:.4f}" for c in columns[1:])]
                writer.writerow([method, split, group, *cells])
                print(
                    f"  {method:14s} {group:13s} n={values['n']:<3d} "
                    + " ".join(
                        f"{c}={values[c]:.3f}"
                        for c in ("recall@5", "mrr@10", "ndcg@10", "unit_hit@5")
                        if c in values
                    )
                )


if __name__ == "__main__":
    main()
