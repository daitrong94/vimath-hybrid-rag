"""Retrieval methods compared in the benchmark (``configs/retrievers.yaml``).

- :mod:`.bm25`: sparse (bm25s) over Vietnamese syllables or word segments
- :mod:`.dense`: bge-m3 embeddings + FAISS
- :mod:`.graph`: curriculum knowledge graph (concept linking + PPR/BFS expansion)
- :mod:`.hybrid`: Reciprocal Rank Fusion + grade filter + optional :mod:`.reranker`
"""

from collections.abc import Mapping
from typing import Any

from vimath_rag.config import resolve_path
from vimath_rag.retrievers.base import Retriever, grade_allowed, search_text

__all__ = ["Retriever", "get_retriever", "grade_allowed", "search_text"]


def get_retriever(
    method: str,
    retrievers_cfg: Mapping[str, Any],
    models_cfg: Mapping[str, Any],
) -> Retriever:
    """Load the retriever for ``method`` (a key of ``retrievers_cfg["methods"]``) from its index.

    TODO(M3): graph. TODO(M4): hybrid, hybrid_rerank.
    Heavy dependencies (torch, faiss) must be imported lazily inside the concrete retrievers.
    """
    if method not in retrievers_cfg["methods"]:
        raise ValueError(f"unknown method {method!r}; known: {list(retrievers_cfg['methods'])}")
    kind = retrievers_cfg["methods"][method]["retriever"]
    index_dir = resolve_path(retrievers_cfg["index_dir"])
    if kind == "bm25":
        from vimath_rag.retrievers.bm25 import BM25Retriever

        if not (index_dir / "bm25" / "meta.json").exists():
            raise FileNotFoundError("no BM25 index: run scripts/build_index.py --retriever bm25")
        mode = retrievers_cfg["grade_filter"]["mode"]
        return BM25Retriever.load(index_dir / "bm25", grade_filter=mode)
    if kind == "dense":
        from vimath_rag.retrievers.dense import DenseRetriever

        if not (index_dir / "dense" / "meta.json").exists():
            raise FileNotFoundError("no dense index: run notebooks/colab_dense.ipynb on Colab")
        dense = DenseRetriever.load(
            index_dir / "dense",
            device=models_cfg[retrievers_cfg["dense"]["model"]]["device"],
            batch_size=retrievers_cfg["dense"]["batch_size"],
            grade_filter=retrievers_cfg["grade_filter"]["mode"],
        )
        dense.encode(["khởi động"])  # load the model now, not inside the first timed query
        return dense
    raise NotImplementedError(f"TODO: get_retriever({method!r})")
