"""Build the chunk corpus: probe PDFs -> Markdown (text layer / OCR) -> normalize -> chunks.

Examples:
    uv run python scripts/build_corpus.py --stage probe
    python scripts/build_corpus.py --stage convert --backend marker      # on Colab T4
    uv run python scripts/build_corpus.py --stage chunk --books g8v1 g8v2
"""

import argparse
import csv
from typing import Any

from vimath_rag.config import load_config, resolve_path
from vimath_rag.eval.tracking import CostTracker
from vimath_rag.generation.llm import get_llm_client
from vimath_rag.ingest.convert import convert_with_llm

STAGES = ("probe", "convert", "chunk", "all")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the textbook chunk corpus.")
    parser.add_argument("--config", default="configs/corpus.yaml", help="corpus config (YAML)")
    parser.add_argument("--stage", choices=STAGES, default="all")
    parser.add_argument("--books", nargs="+", metavar="BOOK_ID", help="subset, e.g. g8v1 g8v2")
    parser.add_argument(
        "--backend",
        choices=["vlm", "text_layer", "marker", "mineru"],
        help="override ocr.backend",
    )
    parser.add_argument("--max-usd", type=float, help="cost cap of this run (vlm backend)")
    return parser.parse_args(argv)


def _log_run(manifest: dict[str, Any], list_price_usd: float) -> None:
    """Append one row per conversion to ``results/tables/ocr_runs.csv`` (numbers only)."""
    path = resolve_path(load_config("eval")["output"]["tables_dir"]) / "ocr_runs.csv"
    columns = ["time", "book_id", "model", "prompt_version", "n_pages"]
    totals = ["input_tokens", "output_tokens", "seconds"]
    is_new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        if is_new:
            writer.writerow([*columns, "failed_pages", *totals, "list_price_usd"])
        failed = " ".join(str(p) for p in manifest["failed_pages"])
        row = [manifest[c] for c in columns] + [failed] + [manifest[c] for c in totals]
        writer.writerow([*row, f"{list_price_usd:.4f}"])


def convert(cfg: dict[str, Any], books: list[dict[str, Any]], max_usd: float | None) -> None:
    """OCR ``books`` with the vision LLM; needs the ``ingest`` and ``llm`` extras."""
    models = load_config("models")
    tracker = CostTracker.from_config(models, load_config("eval"))
    if max_usd is not None:
        tracker.run_budget_usd = max_usd
    spec = cfg["ocr"]["vlm"]
    client = get_llm_client(spec["llm"], models, tracker=tracker)
    incomplete = []
    for book in books:
        pdf = resolve_path(cfg["paths"]["raw_dir"]) / book["file"]
        if not pdf.exists():
            continue
        print(f"convert {book['book_id']} with {client.model}", flush=True)
        manifest = convert_with_llm(
            pdf,
            book["book_id"],
            resolve_path(cfg["paths"]["markdown_dir"]),
            resolve_path(cfg["ocr"]["pages_dir"]),
            client,
            max_tokens=spec["max_tokens"],
            max_consecutive_failures=spec["max_consecutive_failures"],
            workers=spec["workers"],
        )
        price = tracker.estimate(client.model, manifest["input_tokens"], manifest["output_tokens"])
        _log_run(manifest, price)
        print(f"  list price {price:.4f} USD, spent in this run {tracker.run_usd:.4f} USD")
        n_failed = len(manifest["failed_pages"])
        print(f"  done: {manifest['n_pages'] - n_failed}/{manifest['n_pages']} pages")
        if n_failed:
            incomplete.append(book["book_id"])
    if incomplete:
        raise SystemExit(f"incomplete: {incomplete}; rerun the same command to resume")


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    cfg = load_config(args.config)
    books = [b for b in cfg["books"] if not args.books or b["book_id"] in args.books]
    raw_dir = resolve_path(cfg["paths"]["raw_dir"])
    backend = args.backend or cfg["ocr"]["backend"]
    print(f"stage={args.stage} backend={backend} corpus_version={cfg['corpus_version']}")
    for book in books:
        status = "found" if (raw_dir / book["file"]).exists() else "missing"
        print(f"  {book['book_id']}: {raw_dir / book['file']} ({status})")
    if args.stage == "convert" and backend == "vlm":
        convert(cfg, books, args.max_usd)
        return
    # TODO(M1): probe   -> vimath_rag.ingest.probe.probe_pdf  -> data/processed/probe/{book_id}.json
    #           convert -> vimath_rag.ingest.convert.convert_pdf (+ manifest.json)
    #           chunk   -> vimath_rag.ingest.normalize + chunker.chunk_markdown -> chunks.jsonl
    raise SystemExit(
        f"[TODO] stage {args.stage!r} is not implemented yet (docs/ROADMAP.md, week 1)"
    )


if __name__ == "__main__":
    main()
