"""Quality checks and a review sheet for the golden set (docs/DATA.md, section 5.4)."""

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping, Sequence

from vimath_rag.eval.retrieval_eval import missing_gold_ids
from vimath_rag.schemas import Chunk, GoldItem


def _normalized(question: str) -> str:
    text = unicodedata.normalize("NFC", question).casefold()
    return " ".join(re.findall(r"\w+", text))


def golden_problems(
    items: Sequence[GoldItem], chunk_ids: Collection[str], per_cell: Mapping[str, int]
) -> list[str]:
    """Problems that block a benchmark run: unknown chunk ids, repeated questions, and
    (grade, qtype) cells whose split sizes differ from ``per_cell`` (e.g. ``{"dev": 2,
    "test": 4}``). An empty list means the file is ready."""
    problems = [
        f"{qid}: chunk ids not in the corpus: {ids}"
        for qid, ids in missing_gold_ids(items, chunk_ids).items()
    ]
    first: dict[str, str] = {}
    for item in items:
        key = _normalized(item.question)
        if key in first:
            problems.append(f"{item.qid}: same question as {first[key]}")
        first.setdefault(key, item.qid)
    counts = Counter((item.grade, item.qtype.value, item.split) for item in items)
    for grade in sorted({item.grade for item in items}):
        for qtype in sorted({item.qtype.value for item in items}):
            for split, expected in per_cell.items():
                if (found := counts[(grade, qtype, split)]) != expected:
                    problems.append(
                        f"grade {grade} {qtype} {split}: {found} questions, expected {expected}"
                    )
    return problems


def review_sheet(items: Sequence[GoldItem], chunks: Mapping[str, Chunk]) -> str:
    """Markdown with each question followed by the text of its gold and supporting chunks.

    It contains textbook text: write it under ``data/processed/`` (git-ignored) only.
    """
    lines = ["# Golden set review", ""]
    for item in items:
        lines += [
            f"## {item.qid} · lớp {item.grade} · {item.qtype.value} · {item.split}",
            "",
            f"**{item.question}**",
            "",
        ]
        if item.reference_answer:
            lines += [f"Đáp án: {item.reference_answer}", ""]
        if item.gold_concept_ids:
            lines += [f"Khái niệm: {', '.join(item.gold_concept_ids)}", ""]
        if item.notes:
            lines += [f"Ghi chú: {item.notes}", ""]
        for role, ids in (("gold", item.gold_chunk_ids), ("hỗ trợ", item.supporting_chunk_ids)):
            for chunk_id in ids:
                chunk = chunks.get(chunk_id)
                if chunk is None:
                    lines += [f"- [{role}] `{chunk_id}`: KHÔNG CÓ TRONG CORPUS", ""]
                    continue
                where = f"{chunk.lesson_title}, tr. PDF {chunk.page_start}"
                text = "\n  ".join(chunk.text.splitlines())
                lines += [f"- [{role}] `{chunk_id}` ({where})", "", f"  {text}", ""]
    return "\n".join(lines)
