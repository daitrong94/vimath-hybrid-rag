"""Find KG concepts mentioned in a text by name or alias.

Used to link chunks to concepts, to derive which lessons use a concept, and (in the graph
retriever) to link a question to concepts.
"""

from collections.abc import Iterable, Mapping, Sequence

import networkx as nx

from vimath_rag.retrievers.bm25 import TokenizerConfig, tokenize_vi
from vimath_rag.schemas import Chunk

_TOKENIZER = TokenizerConfig(fold_i_y=True)  # "tỷ số" = "tỉ số", "định lý" = "định lí"


def _key(text: str) -> tuple[str, ...]:
    return tuple(tokenize_vi(text, _TOKENIZER))


def contains_phrase(text: str, phrase: str) -> bool:
    """Whether ``phrase`` occurs in ``text`` on syllable boundaries, ignoring spelling variants."""
    return f" {' '.join(_key(phrase))} " in f" {' '.join(_key(text))} "


class ConceptMatcher:
    """Longest-match lookup of concept names and aliases on syllable boundaries.

    "ước chung lớn nhất" yields only the greatest common divisor, not also "ước chung" or "ước".
    """

    def __init__(self, names: Mapping[str, Iterable[str]]) -> None:
        """``names`` maps a concept id to its surface forms. Raises ``ValueError`` when two
        concepts share a form, because a match would be ambiguous."""
        self._concept: dict[tuple[str, ...], str] = {}
        clashes = []
        for concept_id, forms in names.items():
            for form in forms:
                key = _key(form)
                if not key:
                    raise ValueError(f"{concept_id}: empty name or alias {form!r}")
                owner = self._concept.setdefault(key, concept_id)
                if owner != concept_id:
                    clashes.append(f"{form!r} names both {owner} and {concept_id}")
        if clashes:
            raise ValueError("ambiguous concept names:\n- " + "\n- ".join(clashes))
        self._max_len = max(map(len, self._concept), default=0)

    @classmethod
    def from_graph(cls, graph: nx.MultiDiGraph) -> "ConceptMatcher":
        return cls(
            {
                node: [attrs["name"], *attrs.get("aliases", [])]
                for node, attrs in graph.nodes(data=True)
                if attrs["type"] == "concept"
            }
        )

    def find(self, text: str) -> list[str]:
        """Distinct concept ids mentioned in ``text``, in order of first mention."""
        tokens = _key(text)
        found: dict[str, None] = {}
        i = 0
        while i < len(tokens):
            for n in range(min(self._max_len, len(tokens) - i), 0, -1):
                if concept_id := self._concept.get(tokens[i : i + n]):
                    found.setdefault(concept_id)
                    i += n
                    break
            else:
                i += 1
        return list(found)


def lesson_order(graph: nx.MultiDiGraph, lesson_id: str) -> tuple[int, int]:
    """Position of a lesson in the curriculum: (grade, lesson number)."""
    node = graph.nodes[lesson_id]
    return node["grade"], node["number"]


def introduced_in(graph: nx.MultiDiGraph) -> dict[str, str]:
    """Concept id -> lesson that introduces it (primary-school concepts have none)."""
    return {
        u: v
        for u, v, attrs in graph.edges(data=True)
        if attrs["type"] == "appears_in_lesson" and attrs["role"] == "introduced"
    }


def link_chunks_to_concepts(
    graph: nx.MultiDiGraph, chunks: Sequence[Chunk]
) -> dict[str, list[str]]:
    """Map chunk ids to the concepts named in the chunk's section title or text.

    Concepts that a later lesson introduces are left out: there the words are used in passing.
    Units without a lesson number (practice, chapter review) count as following every lesson of
    their chapter. ``chunks`` must be in textbook order.
    """
    matcher = ConceptMatcher.from_graph(graph)
    lesson_of = introduced_in(graph)
    links: dict[str, list[str]] = {}
    position = (0, 0)
    for chunk in chunks:
        if chunk.lesson is not None:
            position = (chunk.grade, chunk.lesson)
        elif position[0] != chunk.grade:
            position = (chunk.grade, 0)
        links[chunk.chunk_id] = [
            c
            for c in matcher.find(f"{chunk.section or ''}\n{chunk.text}")
            if c not in lesson_of or lesson_order(graph, lesson_of[c]) <= position
        ]
    return links
