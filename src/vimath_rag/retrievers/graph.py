"""Graph retrieval over the curriculum knowledge graph (NetworkX).

Pipeline (``configs/retrievers.yaml: graph``):
1. Concept linking: longest match of concept names/aliases in the question; if nothing matches and
   an encoder is given, the top-m concepts by embedding similarity of their names.
2. Intent: prerequisite cues ("trước khi", "cần biết", ...) mean walking ``prerequisite_of``
   edges backwards from the linked concepts, which are then left out of the result.
3. Expansion: personalized PageRank from the linked concepts (edge-type weights), or BFS up to
   ``max_hops``. The PPR idea follows HippoRAG (Gutiérrez et al., 2024).
4. Concept -> chunks: a chunk collects the scores of the concepts it names, weighted by chunk type
   (definition/theorem/formula > example > explanation > exercise) and by whether its lesson is the
   one that introduces the concept.
5. Grade filter, top-k.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Literal

import networkx as nx
import numpy as np

from vimath_rag.kg.linking import (
    ConceptMatcher,
    contains_phrase,
    introduced_in,
    link_chunks_to_concepts,
)
from vimath_rag.retrievers.base import GradeFilterMode, grade_allowed
from vimath_rag.schemas import Chunk, RetrievedChunk

Expansion = Literal["ppr", "bfs"]
Encoder = Callable[[Sequence[str]], np.ndarray]  # texts -> one L2-normalized row per text

_PPR_TOLERANCE = 1e-10


class GraphRetriever:
    """Retrieve chunks through concepts of the curriculum KG."""

    name = "graph"

    def __init__(
        self,
        graph: nx.MultiDiGraph,
        chunks: Sequence[Chunk],
        *,
        expansion: Expansion = "ppr",
        max_hops: int = 2,
        ppr_alpha: float = 0.5,
        edge_weights: Mapping[str, float] | None = None,
        type_weights: Mapping[str, float] | None = None,
        other_lesson_weight: float = 0.5,
        concept_count_penalty: float = 0.5,
        prerequisite_cues: Sequence[str] = (),
        encoder: Encoder | None = None,
        fallback_top_m: int = 3,
        index_types: Sequence[str] | None = None,
        grade_filter: GradeFilterMode = "le",
    ) -> None:
        """``chunks`` is the whole corpus in textbook order; only ``index_types`` are returned."""
        if expansion not in ("ppr", "bfs"):
            raise ValueError(f"unknown expansion {expansion!r}")
        self.expansion = expansion
        self.max_hops = max_hops
        self.ppr_alpha = ppr_alpha
        self.prerequisite_cues = tuple(prerequisite_cues)
        self.encoder = encoder
        self.fallback_top_m = fallback_top_m
        self.grade_filter: GradeFilterMode = grade_filter

        self._matcher = ConceptMatcher.from_graph(graph)
        self._nodes = list(graph)
        self._row = {node: i for i, node in enumerate(self._nodes)}
        self._concepts = [n for n, t in graph.nodes(data="type") if t == "concept"]
        weights = dict(edge_weights or {})
        n = len(self._nodes)
        related, needs = np.zeros((n, n)), np.zeros((n, n))
        for u, v, etype in graph.edges(data="type"):
            i, j = self._row[u], self._row[v]
            related[i, j] = related[j, i] = max(related[i, j], weights.get(etype, 1.0))
            if etype == "prerequisite_of":
                needs[j, i] = 1.0
        self._related, self._needs = related, needs

        kinds = dict(type_weights or {})
        home = introduced_in(graph)
        links = link_chunks_to_concepts(graph, chunks)
        kept = [c for c in chunks if index_types is None or c.type.value in index_types]
        self._chunk_ids = [c.chunk_id for c in kept]
        self._grades = np.array([c.grade for c in kept], dtype=np.int8)
        self._chunk_concept = np.zeros((len(kept), n))
        for row, chunk in enumerate(kept):
            concepts = links[chunk.chunk_id]
            for concept in concepts:
                place = 1.0 if home.get(concept) == chunk.unit_id else other_lesson_weight
                self._chunk_concept[row, self._row[concept]] = (
                    kinds.get(chunk.type.value, 1.0)
                    * place
                    / len(concepts) ** concept_count_penalty
                )

        self._concept_vectors: np.ndarray | None = None
        if encoder is not None:
            names = [
                "; ".join([graph.nodes[c]["name"], *graph.nodes[c].get("aliases", [])])
                for c in self._concepts
            ]
            self._concept_vectors = encoder(names)

    def link_concepts(self, question: str) -> list[tuple[str, float]]:
        """Concept ids for ``question`` with a weight: 1.0 for a name match, else the similarity
        of the closest concept names (only with an encoder)."""
        if found := self._matcher.find(question):
            return [(concept, 1.0) for concept in found]
        if self.encoder is None or self._concept_vectors is None or not question.strip():
            return []
        similarity = self._concept_vectors @ self.encoder([question])[0]
        best = np.argsort(-similarity, kind="stable")[: self.fallback_top_m]
        return [(self._concepts[i], float(similarity[i])) for i in best if similarity[i] > 0]

    def asks_for_prerequisites(self, question: str) -> bool:
        return any(contains_phrase(question, cue) for cue in self.prerequisite_cues)

    def score_concepts(self, question: str) -> dict[str, float]:
        """Relevance of each reached concept (step 1-3), highest first."""
        seeds = self.link_concepts(question)
        if not seeds:
            return {}
        start = np.zeros(len(self._nodes))
        for concept, weight in seeds:
            start[self._row[concept]] = weight
        start /= start.sum()
        scores = np.empty(0)
        if self.asks_for_prerequisites(question):
            scores = self._expand(start, self._needs)
            scores[start > 0] = 0.0  # the student asks what comes before these concepts
        if not scores.any():  # no cue, or nothing is known to come before
            scores = self._expand(start, self._related)
        ranked = sorted(self._concepts, key=lambda c: -scores[self._row[c]])
        return {c: float(s) for c in ranked if (s := scores[self._row[c]]) > 0}

    def _expand(self, start: np.ndarray, adjacency: np.ndarray) -> np.ndarray:
        """Spread ``start`` over the weighted ``adjacency`` (row = from, column = to)."""
        if self.expansion == "bfs":
            scores, frontier = start.copy(), start
            for _ in range(self.max_hops):
                frontier = self.ppr_alpha * (frontier[:, None] * adjacency).max(axis=0)
                scores = np.maximum(scores, frontier)
            return scores
        out = adjacency.sum(axis=1, keepdims=True)
        step = np.divide(adjacency, out, out=np.zeros_like(adjacency), where=out > 0)
        dangling = out[:, 0] == 0  # their mass returns to the start, as in PageRank
        scores = start
        while True:
            moved = scores @ step + scores[dangling].sum() * start
            following = (1 - self.ppr_alpha) * start + self.ppr_alpha * moved
            if np.abs(following - scores).sum() < _PPR_TOLERANCE:
                return following
            scores = following

    def retrieve(self, query: str, k: int = 10, grade: int | None = None) -> list[RetrievedChunk]:
        """Top-k chunks naming the concepts related to ``query``; empty when no concept is linked.
        Ties keep corpus (textbook) order."""
        concepts = self.score_concepts(query)
        weights = np.zeros(len(self._nodes))
        for concept, score in concepts.items():
            weights[self._row[concept]] = score
        scores = self._chunk_concept @ weights
        allowed = [g for g in range(1, 13) if grade_allowed(g, grade, self.grade_filter)]
        scores[~np.isin(self._grades, allowed)] = 0.0
        order = np.argsort(-scores, kind="stable")[:k]
        return [
            RetrievedChunk(
                chunk_id=self._chunk_ids[i], score=float(scores[i]), rank=rank, retriever=self.name
            )
            for rank, i in enumerate(order, start=1)
            if scores[i] > 0
        ]
