"""Build the chunk corpus: probe PDFs -> Markdown (text layer / OCR) -> normalize -> chunks.

Examples:
    uv run python scripts/build_corpus.py --stage probe
    python scripts/build_corpus.py --stage convert --backend marker      # on Colab T4
    uv run python scripts/build_corpus.py --stage chunk --books g8v1 g8v2
"""

import argparse
import csv
from collections import Counter
from typing import Any

import yaml

from vimath_rag.config import load_config, resolve_path
from vimath_rag.eval.tracking import CostTracker
from vimath_rag.generation.llm import get_llm_client
from vimath_rag.ingest.chunker import BookMeta, chunk_book
from vimath_rag.ingest.convert import convert_with_llm, split_page_markers
from vimath_rag.ingest.normalize import (
    apply_corrections,
    normalize_latex,
    normalize_unicode,
    strip_page_furniture,
)
from vimath_rag.ingest.toc import check_units, parse_toc
from vimath_rag.schemas import Chunk, read_jsonl, write_jsonl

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


def chunk(cfg: dict[str, Any], books: list[dict[str, Any]]) -> None:
    """Corrections -> normalization -> chunks; writes one file per book plus the full corpus."""
    out = resolve_path(cfg["paths"]["chunks_path"])
    out.parent.mkdir(parents=True, exist_ok=True)
    norm = cfg["normalize"]
    for spec in books:
        book_id = spec["book_id"]
        source = resolve_path(cfg["paths"]["markdown_dir"]) / f"{book_id}.md"
        if not source.exists():
            continue
        if spec["printed_page_offset"] is None or not spec.get("toc_pages"):
            raise SystemExit(f"{book_id}: set printed_page_offset and toc_pages in the config")
        pages = split_page_markers(normalize_unicode(source.read_text(encoding="utf-8")))
        corrections = resolve_path(cfg["paths"]["corrections_dir"]) / f"{book_id}.yaml"
        if corrections.exists():
            pages = apply_corrections(pages, yaml.safe_load(corrections.read_text("utf-8")) or [])
        pages = {
            page: strip_page_furniture(
                normalize_latex(
                    text,
                    unify_frac=norm["latex"]["unify_frac"],
                    strip_left_right=norm["latex"]["strip_left_right"],
                ),
                norm["strip_patterns"],
            )
            for page, text in pages.items()
        }
        units = parse_toc(
            "\n".join(pages[p] for p in spec["toc_pages"]),
            grade=spec["grade"],
            volume=spec["volume"],
            page_offset=spec["printed_page_offset"],
            n_pages=max(pages),
        )
        for page in spec.get("skip_pages", []):
            pages.pop(page, None)
        if problems := check_units(units):
            raise SystemExit(f"{book_id}: table of contents looks wrong: {problems}")
        book = BookMeta(book_id, spec["grade"], spec["volume"], spec["file"])
        chunks = chunk_book(
            pages, units, book=book, cfg=cfg["chunking"], corpus_version=cfg["corpus_version"]
        )
        write_jsonl(out.parent / f"{book_id}.jsonl", chunks)
        counts = dict(Counter(c.type.value for c in chunks).most_common())
        print(f"{book_id}: {len(units)} units, {len(chunks)} chunks {counts}")
        found = {c.unit_id for c in chunks}
        skipped = cfg["chunking"]["skip_units"]
        if absent := [u.unit_id for u in units if u.kind not in skipped and u.unit_id not in found]:
            print(f"  WARNING no text for {len(absent)} units (incomplete PDF?): {absent}")
    per_book = [out.parent / f"{b['book_id']}.jsonl" for b in cfg["books"]]
    corpus = [c for path in per_book if path.exists() for c in read_jsonl(path, Chunk)]
    if len({c.chunk_id for c in corpus}) != len(corpus):
        raise SystemExit("duplicate chunk ids across books")
    write_jsonl(out, corpus)
    print(f"wrote {out} ({len(corpus)} chunks)")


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
    if args.stage == "chunk":
        chunk(cfg, books)
        return
    # TODO(M1): probe   -> vimath_rag.ingest.probe.probe_pdf  -> data/processed/probe/{book_id}.json
    #           convert -> vimath_rag.ingest.convert.convert_pdf (+ manifest.json)
    #           chunk   -> vimath_rag.ingest.normalize + chunker.chunk_markdown -> chunks.jsonl
    raise SystemExit(
        f"[TODO] stage {args.stage!r} is not implemented yet (docs/ROADMAP.md, week 1)"
    )


if __name__ == "__main__":
    main()
