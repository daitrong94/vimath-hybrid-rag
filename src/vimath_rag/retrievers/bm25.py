"""Sparse retrieval: BM25 (``bm25s``) over Vietnamese syllables or word segments."""

import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, Self

import bm25s
import numpy as np

from vimath_rag.ingest.normalize import fold_i_y, normalize_tone_marks
from vimath_rag.retrievers.base import GradeFilterMode, grade_allowed, search_text
from vimath_rag.schemas import Chunk, RetrievedChunk

TokenizerMode = Literal["syllable", "word"]

# Commands that only format math; the others (\frac, \sqrt, \vdots, ...) carry meaning.
_LAYOUT_COMMANDS = frozenset(
    [
        "text",
        "mathrm",
        "mathbf",
        "mathbb",
        "mathit",
        "operatorname",
        "left",
        "right",
        "begin",
        "end",
        "aligned",
        "array",
        "quad",
        "qquad",
        "displaystyle",
        "cdot",
        "times",
        "ldots",
        "dots",
        "cdots",
        "hline",
        "underbrace",
    ]
)
_COMMAND_RE = re.compile(r"\\([a-zA-Z]+)")
_THOUSANDS_RE = re.compile(r"(?<=\d)(?:\\,|\\ |\s)(?=\d{3}(?!\d))")
_FIGURE_RE = re.compile(r"\[Hình[^\]]*\]")
_TOKEN_RE = re.compile(r"\d+(?:,\d+)+|\w+")


@dataclass(frozen=True)
class TokenizerConfig:
    """Search-key normalization; must be identical for the index and the queries."""

    mode: TokenizerMode = "syllable"
    keep_latex_commands: bool = True
    fold_i_y: bool = False


def tokenize_vi(text: str, cfg: TokenizerConfig | None = None) -> list[str]:
    """Tokenize Vietnamese math text for BM25.

    Lowercases, keeps diacritics (with one tone-mark placement), joins thousands groups
    (``1\\,985`` -> ``1985``), keeps decimals such as ``3,5`` whole, and turns meaningful LaTeX
    commands into tokens (``\\frac`` -> ``frac``). ``mode="word"`` needs the ``viseg`` extra and
    yields compounds such as ``số_nguyên_tố``.
    """
    cfg = cfg or TokenizerConfig()
    text = _FIGURE_RE.sub(" ", text)
    text = _THOUSANDS_RE.sub("", unicodedata.normalize("NFKC", text))
    keep = cfg.keep_latex_commands
    text = _COMMAND_RE.sub(
        lambda m: f" {m[1]} " if keep and m[1] not in _LAYOUT_COMMANDS else " ", text
    )
    text = normalize_tone_marks(text.lower())
    if cfg.fold_i_y:
        text = fold_i_y(text)
    if cfg.mode == "word":
        from underthesea import word_tokenize

        text = word_tokenize(text, format="text")
    return [t for token in _TOKEN_RE.findall(text) if (t := token.strip("_"))]


class BM25Retriever:
    """BM25 over the indexed chunks (``configs/retrievers.yaml: bm25``)."""

    name = "bm25"

    def __init__(
        self,
        *,
        method: str = "lucene",
        k1: float = 1.5,
        b: float = 0.75,
        tokenizer: TokenizerConfig | None = None,
        context_fields: Sequence[str] = (),
        grade_filter: GradeFilterMode = "le",
    ) -> None:
        self.method = method
        self.k1 = k1
        self.b = b
        self.tokenizer = tokenizer or TokenizerConfig()
        self.context_fields = tuple(context_fields)
        self.grade_filter: GradeFilterMode = grade_filter
        self.chunk_ids: list[str] = []
        self.grades = np.empty(0, dtype=np.int8)
        self._index: bm25s.BM25 | None = None

    def build(self, chunks: Sequence[Chunk]) -> None:
        """Index ``chunks`` (text preceded by ``context_fields``, e.g. the lesson title)."""
        if not chunks:
            raise ValueError("no chunks to index")
        corpus = [tokenize_vi(search_text(c, self.context_fields), self.tokenizer) for c in chunks]
        self._index = bm25s.BM25(method=self.method, k1=self.k1, b=self.b)
        self._index.index(corpus, show_progress=False)
        self.chunk_ids = [c.chunk_id for c in chunks]
        self.grades = np.array([c.grade for c in chunks], dtype=np.int8)

    def save(self, index_dir: Path) -> None:
        """Persist the index, chunk-id order and settings (no readable chunk text)."""
        if self._index is None:
            raise RuntimeError("build() the index before saving it")
        index_dir.mkdir(parents=True, exist_ok=True)
        self._index.save(str(index_dir), show_progress=False)
        meta = {
            "method": self.method,
            "k1": self.k1,
            "b": self.b,
            "tokenizer": asdict(self.tokenizer),
            "context_fields": self.context_fields,
            "chunk_ids": self.chunk_ids,
            "grades": self.grades.tolist(),
        }
        (index_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    @classmethod
    def load(cls, index_dir: Path, *, grade_filter: GradeFilterMode = "le") -> Self:
        """Load an index written by :meth:`save`, with the settings it was built with."""
        meta = json.loads((index_dir / "meta.json").read_text(encoding="utf-8"))
        retriever = cls(
            method=meta["method"],
            k1=meta["k1"],
            b=meta["b"],
            tokenizer=TokenizerConfig(**meta["tokenizer"]),
            context_fields=meta["context_fields"],
            grade_filter=grade_filter,
        )
        retriever.chunk_ids = meta["chunk_ids"]
        retriever.grades = np.array(meta["grades"], dtype=np.int8)
        retriever._index = bm25s.BM25.load(str(index_dir), show_progress=False)
        return retriever

    def retrieve(self, query: str, k: int = 10, grade: int | None = None) -> list[RetrievedChunk]:
        """Top-k chunks that share a term with ``query`` and pass the grade filter. Ties keep
        corpus (textbook) order."""
        if self._index is None:
            raise RuntimeError("the index is empty: call build() or load()")
        tokens = tokenize_vi(query, self.tokenizer)
        if not tokens:
            return []
        scores = np.array(self._index.get_scores(tokens), dtype=np.float64)
        allowed = [g for g in range(1, 13) if grade_allowed(g, grade, self.grade_filter)]
        scores[~np.isin(self.grades, allowed)] = 0.0
        order = np.argsort(-scores, kind="stable")[:k]
        return [
            RetrievedChunk(
                chunk_id=self.chunk_ids[i], score=float(scores[i]), rank=rank, retriever=self.name
            )
            for rank, i in enumerate(order, start=1)
            if scores[i] > 0
        ]
