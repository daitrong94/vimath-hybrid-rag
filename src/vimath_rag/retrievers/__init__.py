"""Retrieval methods compared in the benchmark (``configs/retrievers.yaml``).

- :mod:`.bm25`: sparse (bm25s) over Vietnamese syllables or word segments
- :mod:`.dense`: bge-m3 embeddings + FAISS
- :mod:`.graph`: curriculum knowledge graph (concept linking + PPR/BFS expansion)
- :mod:`.hybrid`: Reciprocal Rank Fusion + grade filter + optional :mod:`.reranker`
"""

from collections.abc import Mapping
from importlib.util import find_spec
from typing import Any

from vimath_rag.config import resolve_path
from vimath_rag.retrievers.base import Retriever, grade_allowed, search_text
from vimath_rag.schemas import Chunk, read_jsonl

__all__ = ["Retriever", "get_retriever", "grade_allowed", "search_text"]


def get_retriever(
    method: str,
    retrievers_cfg: Mapping[str, Any],
    models_cfg: Mapping[str, Any],
) -> Retriever:
    """Load the retriever for ``method`` (a key of ``retrievers_cfg["methods"]``) from its index.

    ``graph`` needs the ``ml`` extra for its embedding fallback; ``graph_names`` does not.
    TODO(M4): hybrid, hybrid_rerank.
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
    if kind == "graph":
        from vimath_rag.kg.build import load_graph
        from vimath_rag.retrievers.graph import GraphRetriever

        spec = retrievers_cfg["graph"]
        encoder = None
        if retrievers_cfg["methods"][method].get("embedding_fallback", True):
            if find_spec("sentence_transformers") is None:
                raise ModuleNotFoundError(
                    f"{method!r} needs the `ml` extra (Colab); without it use 'graph_names'"
                )
            from vimath_rag.retrievers.dense import DenseRetriever

            model = models_cfg[retrievers_cfg["dense"]["model"]]
            encoder = DenseRetriever(
                model["name"], revision=model["revision"], device=model["device"]
            ).encode
        return GraphRetriever(
            load_graph(resolve_path(spec["kg_path"])),
            read_jsonl(resolve_path(retrievers_cfg["chunks_path"]), Chunk),
            expansion=spec["expansion"],
            max_hops=spec["max_hops"],
            ppr_alpha=spec["ppr_alpha"],
            edge_weights=spec["edge_weights"],
            type_weights=spec["type_weights"],
            other_lesson_weight=spec["other_lesson_weight"],
            concept_count_penalty=spec["concept_count_penalty"],
            prerequisite_cues=spec["prerequisite_cues"],
            encoder=encoder,
            fallback_top_m=spec["embedding_fallback_top_m"],
            index_types=retrievers_cfg["index_types"],
            grade_filter=retrievers_cfg["grade_filter"]["mode"],
        )
    raise NotImplementedError(f"TODO: get_retriever({method!r})")
