"""Retrieval metrics (docs/EVALUATION.md, section 3). All functions score one question;
the evaluation script macro-averages them over questions.

``retrieved`` is a ranked list of chunk ids (best first); ``gold`` is the set of gold chunk ids.
"""

import math
from collections.abc import Collection, Mapping, Sequence

from vimath_rag.schemas import parse_chunk_id


def _check(k: int, gold: Collection[str] | None = None) -> None:
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    if gold is not None and not gold:
        raise ValueError("a question needs at least one gold item")


def hit_at_k(retrieved: Sequence[str], gold: Collection[str], k: int) -> float:
    """1.0 if any gold chunk is in the top-k, else 0.0."""
    _check(k, gold)
    return float(any(c in gold for c in retrieved[:k]))


def recall_at_k(retrieved: Sequence[str], gold: Collection[str], k: int) -> float:
    """Number of gold chunks in the top-k divided by the number of gold chunks."""
    _check(k, gold)
    return len(set(retrieved[:k]) & set(gold)) / len(set(gold))


def mrr_at_k(retrieved: Sequence[str], gold: Collection[str], k: int = 10) -> float:
    """1 / rank of the first gold chunk within the top-k (1-based), 0.0 if none."""
    _check(k, gold)
    return next((1.0 / rank for rank, c in enumerate(retrieved[:k], 1) if c in gold), 0.0)


def ndcg_at_k(retrieved: Sequence[str], relevance: Mapping[str, int], k: int = 10) -> float:
    """nDCG@k with graded relevance (gold = 2, supporting = 1, else 0):
    ``DCG = sum_i (2**rel_i - 1) / log2(i + 1)`` over ranks i = 1..k, normalized by the ideal DCG."""
    _check(k, [c for c, rel in relevance.items() if rel > 0])

    def dcg(gains: Sequence[int]) -> float:
        return sum((2**rel - 1) / math.log2(i + 1) for i, rel in enumerate(gains[:k], start=1))

    ideal = dcg(sorted(relevance.values(), reverse=True))
    return dcg([relevance.get(c, 0) for c in retrieved]) / ideal


def unit_hit_at_k(retrieved: Sequence[str], gold_units: Collection[str], k: int) -> float:
    """1.0 if a top-k chunk belongs to a gold unit (right lesson, i.e. citation level)."""
    _check(k, gold_units)
    return float(any(parse_chunk_id(c)[0] in gold_units for c in retrieved[:k]))


def out_of_grade_at_k(retrieved_grades: Sequence[int], student_grade: int, k: int) -> float:
    """Share of top-k chunks whose grade is above the student's grade (measured before the grade
    filter, RQ3). 0.0 when nothing was retrieved."""
    _check(k)
    top = retrieved_grades[:k]
    return sum(g > student_grade for g in top) / len(top) if top else 0.0
