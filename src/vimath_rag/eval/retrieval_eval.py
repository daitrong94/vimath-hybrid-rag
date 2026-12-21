"""Run a retriever over golden-set questions and aggregate the retrieval metrics."""

import time
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from statistics import fmean, median
from typing import Any

from vimath_rag.eval import retrieval_metrics as rm
from vimath_rag.retrievers.base import Retriever
from vimath_rag.schemas import GoldItem, grade_of


def missing_gold_ids(items: Sequence[GoldItem], chunk_ids: Collection[str]) -> dict[str, list[str]]:
    """Gold/supporting ids that do not exist in the corpus, by question id."""
    missing = {
        item.qid: [
            c for c in [*item.gold_chunk_ids, *item.supporting_chunk_ids] if c not in chunk_ids
        ]
        for item in items
    }
    return {qid: ids for qid, ids in missing.items() if ids}


def evaluate_retriever(
    retriever: Retriever, items: Sequence[GoldItem], cfg: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Score every question; ``cfg`` is ``configs/eval.yaml: retrieval``. One row per question."""
    depth = max([*cfg["k_values"], cfg["mrr_k"], cfg["ndcg_k"]])
    levels = {2: cfg["relevance"]["gold"], 1: cfg["relevance"]["supporting"]}
    rows = []
    for item in items:
        start = time.perf_counter()
        ids = [r.chunk_id for r in retriever.retrieve(item.question, k=depth, grade=item.grade)]
        latency_ms = (time.perf_counter() - start) * 1000
        gold = item.gold_chunk_ids
        relevance = {c: levels[level] for c, level in item.relevance().items()}
        row: dict[str, Any] = {
            "qid": item.qid,
            "qtype": item.qtype.value,
            "grade": item.grade,
            "retrieved": ids,
            "latency_ms": latency_ms,
            f"mrr@{cfg['mrr_k']}": rm.mrr_at_k(ids, gold, cfg["mrr_k"]),
            f"ndcg@{cfg['ndcg_k']}": rm.ndcg_at_k(ids, relevance, cfg["ndcg_k"]),
        }
        for k in cfg["k_values"]:
            row[f"hit@{k}"] = rm.hit_at_k(ids, gold, k)
            row[f"recall@{k}"] = rm.recall_at_k(ids, gold, k)
            row[f"unit_hit@{k}"] = rm.unit_hit_at_k(ids, item.gold_unit_ids, k)
        if cfg["out_of_grade_before_filter"]:
            unfiltered = [r.chunk_id for r in retriever.retrieve(item.question, k=depth)]
            for k in cfg["k_values"]:
                grades = [grade_of(c) for c in unfiltered]
                row[f"out_of_grade@{k}"] = rm.out_of_grade_at_k(grades, item.grade, k)
                row[f"recall_unfiltered@{k}"] = rm.recall_at_k(unfiltered, gold, k)
        rows.append(row)
    return rows


def summarize(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, float]]:
    """Macro averages over all questions (``"all"``) and per question type."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        groups["all"].append(row)
        groups[row["qtype"]].append(row)
    metrics = [key for key in rows[0] if "@" in key] if rows else []
    return {
        name: {
            "n": len(group),
            **{metric: fmean(r[metric] for r in group) for metric in metrics},
            "latency_p50_ms": median(r["latency_ms"] for r in group),
        }
        for name, group in groups.items()
    }
