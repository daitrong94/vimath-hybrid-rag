"""Build retrieval indexes (BM25, dense) from ``data/processed/chunks/chunks.jsonl``.

Examples:
    uv run python scripts/build_index.py --retriever bm25
    python scripts/build_index.py --retriever all      # on Colab: dense needs the `ml` extra

The dense index reuses the vectors of unchanged chunks from the existing index (--fresh: encode
everything again).
"""

import argparse
import time

from vimath_rag.config import load_config, resolve_path
from vimath_rag.retrievers.bm25 import BM25Retriever, TokenizerConfig
from vimath_rag.schemas import Chunk, read_jsonl


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build BM25 / dense indexes.")
    parser.add_argument("--config", default="configs/retrievers.yaml", help="retrievers config")
    parser.add_argument("--models", default="configs/models.yaml", help="models config")
    parser.add_argument("--retriever", choices=["bm25", "dense", "all"], default="all")
    parser.add_argument("--fresh", action="store_true", help="dense: re-encode every chunk")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    cfg = load_config(args.config)
    models = load_config(args.models)
    chunks_path = resolve_path(cfg["chunks_path"])
    print(f"retriever={args.retriever} chunks={chunks_path} (exists={chunks_path.exists()})")
    print(f"index_dir={resolve_path(cfg['index_dir'])}")
    if not chunks_path.exists():
        raise SystemExit("no chunks yet: run scripts/build_corpus.py --stage chunk")
    chunks = [c for c in read_jsonl(chunks_path, Chunk) if c.type in cfg["index_types"]]
    if args.retriever in ("bm25", "all"):
        spec = cfg["bm25"]
        start = time.perf_counter()
        bm25 = BM25Retriever(
            method=spec["method"],
            k1=spec["k1"],
            b=spec["b"],
            tokenizer=TokenizerConfig(
                mode=spec["tokenizer"],
                keep_latex_commands=spec["keep_latex_commands"],
                fold_i_y=spec["fold_i_y"],
            ),
            context_fields=cfg["context_fields"],
        )
        bm25.build(chunks)
        bm25.save(resolve_path(cfg["index_dir"]) / "bm25")
        print(f"bm25: {len(chunks)} chunks indexed in {time.perf_counter() - start:.2f} s")
    if args.retriever in ("dense", "all"):
        from vimath_rag.retrievers.dense import DenseRetriever

        spec, model = cfg["dense"], models[cfg["dense"]["model"]]
        index_dir = resolve_path(cfg["index_dir"]) / "dense"
        dense = DenseRetriever(
            model["name"],
            revision=model["revision"],
            device=model["device"],
            batch_size=spec["batch_size"],
            max_seq_length=spec["max_seq_length"],
            normalize=spec["normalize"],
            context_fields=cfg["context_fields"],
        )
        reuse = not args.fresh and (index_dir / "meta.json").exists()
        start = time.perf_counter()
        dense.build(chunks, previous=DenseRetriever.load(index_dir) if reuse else None)
        dense.save(index_dir)
        print(
            f"dense: {len(chunks)} chunks indexed in {time.perf_counter() - start:.1f} s on "
            f"{dense.model.device} ({dense.n_encoded} encoded, "
            f"{len(chunks) - dense.n_encoded} reused, "
            f"{dense.n_truncated} longer than {dense.max_seq_length} tokens)"
        )


if __name__ == "__main__":
    main()
