"""Dense retrieval: bge-m3 embeddings (sentence-transformers) + FAISS exact search.

Requires the ``ml`` extra. torch, faiss and sentence-transformers are imported lazily so that the
core package stays importable without them; the project runs this module on Colab
(``notebooks/colab_dense.ipynb``).
"""

import hashlib
import json
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

import numpy as np

from vimath_rag.retrievers.base import GradeFilterMode, grade_allowed, search_text
from vimath_rag.schemas import Chunk, RetrievedChunk

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


class DenseRetriever:
    """Embeds chunks and searches a FAISS ``IndexFlatIP`` over L2-normalized vectors.

    bge-m3 needs no query instruction prefix, so queries and chunks are encoded the same way.
    ``device="auto"`` uses the GPU when there is one.
    """

    name = "dense"

    def __init__(
        self,
        model_name: str,
        *,
        revision: str | None = None,
        device: str = "auto",
        batch_size: int = 16,
        max_seq_length: int = 512,
        normalize: bool = True,
        context_fields: Sequence[str] = (),
        grade_filter: GradeFilterMode = "le",
    ) -> None:
        self.model_name = model_name
        self.revision = revision
        self.device = device
        self.batch_size = batch_size
        self.max_seq_length = max_seq_length
        self.normalize = normalize
        self.context_fields = tuple(context_fields)
        self.grade_filter: GradeFilterMode = grade_filter
        self.chunk_ids: list[str] = []
        self.grades = np.empty(0, dtype=np.int8)
        self.text_hashes: list[str] = []
        self.n_encoded = 0  # chunks encoded by the last build(); the others were reused
        self.n_truncated = 0  # chunks longer than max_seq_length
        self._index: Any = None

    @cached_property
    def model(self) -> "SentenceTransformer":
        """The embedding model, loaded on first use."""
        from sentence_transformers import SentenceTransformer

        device = None if self.device == "auto" else self.device
        model = SentenceTransformer(self.model_name, revision=self.revision, device=device)
        model.max_seq_length = self.max_seq_length
        return model

    def encode(self, texts: Sequence[str], *, progress: bool = False) -> np.ndarray:
        """Embed ``texts`` as a float32 matrix, one row per text."""
        vectors = self.model.encode(
            list(texts),
            batch_size=self.batch_size,
            normalize_embeddings=self.normalize,
            show_progress_bar=progress,
        )
        return np.asarray(vectors, dtype=np.float32)

    def count_truncated(self, texts: Sequence[str]) -> int:
        """Number of texts longer than ``max_seq_length`` tokens (their end is not embedded)."""
        token_ids = self.model.tokenizer(list(texts), truncation=False)["input_ids"]
        return sum(len(ids) > self.max_seq_length for ids in token_ids)

    def build(self, chunks: Sequence[Chunk], previous: Self | None = None) -> None:
        """Encode ``chunks`` and build the FAISS index.

        Vectors of ``previous`` are reused for chunks whose indexed text did not change, so that
        fixing a few OCR errors does not re-encode the whole corpus. They are ignored when the
        encoding settings differ.
        """
        import faiss

        if not chunks:
            raise ValueError("no chunks to index")
        texts = [search_text(c, self.context_fields) for c in chunks]
        hashes = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]
        known: dict[str, np.ndarray] = {}
        if previous is not None and previous._encoding() == self._encoding():
            stored = previous._index.reconstruct_n(0, previous._index.ntotal)
            known = dict(zip(previous.text_hashes, stored, strict=True))
        # Equal texts have equal vectors: encode each new text once.
        new = {h: t for h, t in zip(hashes, texts, strict=True) if h not in known}
        if new:
            known.update(zip(new, self.encode(list(new.values()), progress=True), strict=True))
        self.n_encoded = sum(h in new for h in hashes)
        self.n_truncated = self.count_truncated(texts)
        vectors = np.stack([known[h] for h in hashes])
        self._index = faiss.IndexFlatIP(vectors.shape[1])
        self._index.add(vectors)
        self.chunk_ids = [c.chunk_id for c in chunks]
        self.grades = np.array([c.grade for c in chunks], dtype=np.int8)
        self.text_hashes = hashes

    def _encoding(self) -> dict[str, Any]:
        """Settings that change the vector of a given text."""
        return {
            "model_name": self.model_name,
            "revision": self.revision,
            "max_seq_length": self.max_seq_length,
            "normalize": self.normalize,
        }

    def save(self, index_dir: Path) -> None:
        """Write the FAISS index, chunk-id order and settings (no readable chunk text)."""
        import faiss

        if self._index is None:
            raise RuntimeError("build() the index before saving it")
        index_dir.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(index_dir / "index.faiss"))
        meta = {
            **self._encoding(),
            "context_fields": self.context_fields,
            "n_truncated": self.n_truncated,
            "chunk_ids": self.chunk_ids,
            "grades": self.grades.tolist(),
            "text_hashes": self.text_hashes,
        }
        (index_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    @classmethod
    def load(
        cls,
        index_dir: Path,
        *,
        device: str = "auto",
        batch_size: int = 16,
        grade_filter: GradeFilterMode = "le",
    ) -> Self:
        """Load an index written by :meth:`save`; queries use the model it was built with."""
        import faiss

        meta = json.loads((index_dir / "meta.json").read_text(encoding="utf-8"))
        retriever = cls(
            meta["model_name"],
            revision=meta["revision"],
            device=device,
            batch_size=batch_size,
            max_seq_length=meta["max_seq_length"],
            normalize=meta["normalize"],
            context_fields=meta["context_fields"],
            grade_filter=grade_filter,
        )
        retriever.n_truncated = meta["n_truncated"]
        retriever.chunk_ids = meta["chunk_ids"]
        retriever.grades = np.array(meta["grades"], dtype=np.int8)
        retriever.text_hashes = meta["text_hashes"]
        retriever._index = faiss.read_index(str(index_dir / "index.faiss"))
        return retriever

    def retrieve(self, query: str, k: int = 10, grade: int | None = None) -> list[RetrievedChunk]:
        """Top-k chunks by cosine similarity among those that pass the grade filter."""
        import faiss

        if self._index is None:
            raise RuntimeError("the index is empty: call build() or load()")
        if not query.strip():
            return []
        allowed = [g for g in range(1, 13) if grade_allowed(g, grade, self.grade_filter)]
        rows = np.flatnonzero(np.isin(self.grades, allowed)).astype(np.int64)
        if not len(rows):
            return []
        params = faiss.SearchParameters(sel=faiss.IDSelectorBatch(rows))
        scores, found = self._index.search(self.encode([query]), min(k, len(rows)), params=params)
        return [
            RetrievedChunk(
                chunk_id=self.chunk_ids[i], score=float(score), rank=rank, retriever=self.name
            )
            for rank, (score, i) in enumerate(zip(scores[0], found[0], strict=True), start=1)
        ]
