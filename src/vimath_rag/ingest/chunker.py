"""Split OCR Markdown into typed chunks with curriculum metadata.

Chapters and lessons come from the table of contents (:mod:`vimath_rag.ingest.toc`), not from page
headings. Inside a unit, printed labels ("Ví dụ 1", "HĐ2", "3.14") and coloured knowledge boxes
(blockquotes) delimit blocks; each becomes one chunk, and neighbouring explanations are merged.
Chunk ids follow ``g{grade}-{unit}-{type}-{nn}`` (docs/DATA.md, section 4.1).
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from vimath_rag.ingest.toc import Unit
from vimath_rag.schemas import Chunk, ChunkType, make_chunk_id

_UNIT_HEADING_RE = re.compile(
    r"^#+\s*(CHƯƠNG\s+[IVX]+\b|BÀI\s+\d+\b|LUYỆN TẬP CHUNG|BÀI TẬP CUỐI CHƯƠNG)", re.IGNORECASE
)
_EXERCISES_RE = re.compile(r"^(?:#+\s*|\*\*)BÀI TẬP\s*(?:\*\*)?\s*$", re.IGNORECASE)
_SECTION_RE = re.compile(r"^#+\s*\d+\s*\.\s*(\D.*)$")
_HEADING_RE = re.compile(r"^#+\s*(.+)$")
_BOLD_TITLE_RE = re.compile(r"^\*\*([^*]+)\*\*$")
# "6.8. Tìm ..." without bold: decimals use a comma in these books, so this is an exercise number.
_PLAIN_NUMBER_RE = re.compile(r"^(\d{1,2}\.\d{1,2})\.\s+(?=\S)")
# A printed title that stands alone above its box: "Định lí (Tính chất ...)".
_TITLE_ONLY_RE = re.compile(r"^\([^()]*\)\.?$")
_NOTE_RE = re.compile(r"^\*\*Ghi chú\s*:?\s*\*\*\s*:?\s*", re.IGNORECASE)


@dataclass(frozen=True)
class BookMeta:
    """One textbook volume (an entry of ``configs/corpus.yaml: books``)."""

    book_id: str  # e.g. "g8v1"
    grade: int
    volume: int
    file: str  # e.g. "toan8_tap1.pdf"


@dataclass
class Block:
    type: ChunkType
    label: str | None = None
    section: str | None = None
    lines: list[tuple[int, str]] = field(default_factory=list)  # (page, text)
    is_box: bool = False

    @property
    def text(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "\n".join(line for _, line in self.lines)).strip()

    @property
    def pages(self) -> list[int]:
        return [page for page, line in self.lines if line.strip()]


class LabelMatcher:
    """Recognizes printed block labels, configured in ``configs/corpus.yaml: chunking``."""

    def __init__(self, cfg: Mapping[str, Any]) -> None:
        self.blocks = [
            (ChunkType(kind), self._compile(patterns))
            for kind, patterns in cfg["block_markers"].items()
        ]
        self.continuations = self._compile(cfg["continuation_markers"])
        self.boxes = [
            (ChunkType(rule["type"]), field, re.compile("|".join(rule[field]), re.IGNORECASE))
            for rule in cfg["box_rules"]
            for field in ("text", "section")
            if field in rule
        ]

    @staticmethod
    def _compile(patterns: Sequence[str]) -> re.Pattern[str]:
        # A label must be the whole bold text ("**Ví dụ 1.** ...") or a heading that ends or has
        # punctuation right after it ("## 3.19. ..."), so that titles such as "Vận dụng ƯCLN để
        # rút gọn" are not mistaken for labels.
        body = "|".join(f"(?:{p})" for p in patterns)
        return re.compile(
            rf"^(?:\*\*(?P<bold>{body})\s*[.:]?\s*\*\*\s*[.:]?"
            rf"|#+\s*(?:\*\*)?(?P<head>{body})(?:\*\*)?\s*(?:[.:]|$)(?:\*\*)?)\s*(?P<rest>.*)$",
            re.IGNORECASE,
        )

    def block(self, line: str) -> tuple[ChunkType, str, str] | None:
        """``(type, label, rest of the line)`` when ``line`` starts a labelled block."""
        for kind, pattern in self.blocks:
            if m := pattern.match(line):
                return kind, (m["bold"] or m["head"]).strip(), m["rest"].strip()
        return None

    def box_type(self, text: str, section: str | None = None) -> ChunkType:
        """Type of a knowledge box from its wording, then from the title of its section."""
        fields = {
            "text": " ".join(re.sub(r"[*#$_•❶-❿①-⑳]", "", text).split()),
            "section": (section or "").split(" > ")[-1],
        }
        for kind, field_name, pattern in self.boxes:
            if pattern.search(fields[field_name]):
                return kind
        return ChunkType.EXPLANATION


def _segments(lines: Sequence[tuple[int, str]]) -> list[tuple[bool, list[tuple[int, str]]]]:
    """Group lines into ``(is_blockquote, lines)`` runs, with the ``>`` marks removed."""
    runs: list[tuple[bool, list[tuple[int, str]]]] = []
    for page, line in lines:
        quoted = line.lstrip().startswith(">")
        text = re.sub(r"^\s*>\s?", "", line) if quoted else line
        if not runs or runs[-1][0] != quoted:
            runs.append((quoted, []))
        runs[-1][1].append((page, text.rstrip()))
    return runs


def split_blocks(lines: Sequence[tuple[int, str]], labels: LabelMatcher) -> list[Block]:
    """Split the lines of one unit into labelled blocks, knowledge boxes and explanations."""
    blocks: list[Block] = []
    current: Block | None = None
    section: str | None = None
    subsection: str | None = None
    after_unit_heading = False

    def where() -> str | None:
        return " > ".join(s for s in (section, subsection) if s) or None

    def start(kind: ChunkType, label: str | None = None, *, is_box: bool = False) -> Block:
        blocks.append(Block(kind, label, where(), is_box=is_box))
        return blocks[-1]

    for quoted, run in _segments(lines):
        text = "\n".join(line for _, line in run).strip()
        if quoted and text:
            first = next(i for i, (_, line) in enumerate(run) if line.strip())
            page, first_line = run[first]
            if _NOTE_RE.match(first_line):
                current = current or start(ChunkType.EXPLANATION)
                note = "Ghi chú: " + _NOTE_RE.sub("", first_line)
                current.lines += [(page, ""), (page, note), *run[first + 1 :], (page, "")]
                continue
            if labels.block(first_line) is None:
                if current is not None and current.label and _TITLE_ONLY_RE.match(current.text):
                    current.is_box = True  # the box is the body of the title above it
                    current.lines.append((page, ""))
                    current.lines += [(p, _HEADING_RE.sub(r"**\1**", line)) for p, line in run]
                    current.lines.append((run[-1][0], ""))
                    continue
                continues = current is not None and current.is_box
                if not (continues and re.match(r"[•\-–]", first_line)):
                    current = start(labels.box_type(text, where()), is_box=True)
                assert current is not None
                current.lines += [(p, _HEADING_RE.sub(r"**\1**", line)) for p, line in run]
                current.lines.append((run[-1][0], ""))
                continue
            # A labelled note printed in a box ("Chú ý", "EM CÓ BIẾT?") is handled like plain text.
        for page, line in run:
            stripped = _PLAIN_NUMBER_RE.sub(r"**\1.** ", line.strip())
            if not stripped:
                if current is not None:
                    current.lines.append((page, ""))
                continue
            if _UNIT_HEADING_RE.match(stripped):
                current, after_unit_heading = None, True
                continue
            if after_unit_heading and stripped.isupper() and not stripped.startswith(("#", "*")):
                continue  # second line of a long title
            after_unit_heading = False
            if _EXERCISES_RE.match(stripped):
                current, section, subsection = None, "Bài tập", None
                continue
            if m := labels.block(stripped):
                kind, label, rest = m
                if current is None or current.label != label:  # a label may be transcribed twice
                    current = start(kind, label)
                if rest:
                    current.lines.append((page, rest))
                continue
            if m2 := labels.continuations.match(stripped):
                current = next(
                    (b for b in reversed(blocks) if b.type == ChunkType.EXAMPLE), current
                ) or start(ChunkType.EXPLANATION)
                current.lines += [
                    (page, ""),
                    (page, f"{m2['bold'] or m2['head']}. {m2['rest']}".strip()),
                ]
                continue
            if m3 := _SECTION_RE.match(stripped):
                current, section, subsection = None, m3[1].strip(" *"), None
                continue
            title = _HEADING_RE.match(stripped)
            in_task = current is not None and current.type in (
                ChunkType.EXAMPLE,
                ChunkType.EXERCISE,
            )
            if title is None and not in_task and len(stripped.split()) >= 3:
                title = _BOLD_TITLE_RE.match(stripped)
            if title is not None:
                current, subsection = None, title[1].strip(" *")
                continue
            is_table = stripped.startswith("|")
            if current is None or (current.is_box and not is_table):
                current = start(ChunkType.EXPLANATION)
            current.lines.append((page, line))
    kept: list[Block] = []
    for block in blocks:
        if kept and not re.sub(r"\[Hình[^\]]*\]|\W", "", block.text):  # figures only
            kept[-1].lines += [(kept[-1].lines[-1][0], ""), *block.lines]
        elif block.text:
            kept.append(block)
    return kept


def merge_blocks(blocks: Sequence[Block], *, max_chars: int) -> list[Block]:
    """Merge neighbouring explanations of one section, and the two lists that open a lesson.
    Knowledge boxes always stay on their own."""
    merged: list[Block] = []
    for block in blocks:
        text = f"{block.label}. " if block.label else ""
        lines = list(block.lines)
        first = next(i for i, (_, line) in enumerate(lines) if line.strip())
        lines[first] = (lines[first][0], text + lines[first][1])
        block = Block(block.type, block.label, block.section, lines, block.is_box)
        last = merged[-1] if merged else None
        mergeable = (
            last is not None
            and block.type == last.type
            and block.type in (ChunkType.EXPLANATION, ChunkType.OTHER)
            and not (block.is_box or last.is_box)
            and block.section == last.section
            and len(last.text) + len(block.text) <= max_chars
        )
        if last is not None and mergeable:
            last.lines += [(last.lines[-1][0], ""), *block.lines]
            last.label = None
        else:
            merged.append(block)
    return merged


def split_long(block: Block, max_chars: int) -> list[Block]:
    """Split an explanation longer than ``max_chars`` at blank lines (never inside ``$$``)."""
    if block.type != ChunkType.EXPLANATION or len(block.text) <= max_chars:
        return [block]
    paragraphs: list[list[tuple[int, str]]] = [[]]
    in_math = False
    for page, line in block.lines:
        if not line.strip() and not in_math:
            paragraphs.append([])
        else:
            paragraphs[-1].append((page, line))
        if line.count("$$") % 2:
            in_math = not in_math
    parts = [Block(block.type, block.label, block.section)]
    for paragraph in filter(None, paragraphs):
        size = sum(len(line) for _, line in paragraph)
        if parts[-1].lines and len(parts[-1].text) + size > max_chars:
            parts.append(Block(block.type, block.label, block.section))
        parts[-1].lines += [*paragraph, (paragraph[-1][0], "")]
    return parts


def chunk_book(
    pages: Mapping[int, str],
    units: Sequence[Unit],
    *,
    book: BookMeta,
    cfg: Mapping[str, Any],
    corpus_version: str,
    extraction: Literal["text_layer", "ocr"] = "ocr",
) -> list[Chunk]:
    """Chunk one volume. ``pages`` maps PDF pages to normalized Markdown; ``cfg`` is
    ``configs/corpus.yaml: chunking``. Back matter (indexes, glossary) is skipped."""
    labels = LabelMatcher(cfg)
    chunks: list[Chunk] = []
    for unit in units:
        if unit.kind in cfg["skip_units"]:
            continue
        lines = [
            (page, line)
            for page in range(unit.page_start, unit.page_end + 1)
            for line in [*pages.get(page, "").splitlines(), ""]
        ]
        blocks = merge_blocks(split_blocks(lines, labels), max_chars=cfg["max_chars"])
        ordinals: Counter[ChunkType] = Counter()
        for block in (part for b in blocks for part in split_long(b, cfg["max_chars"])):
            ordinals[block.type] += 1
            chunks.append(
                Chunk(
                    chunk_id=make_chunk_id(unit.unit_id, block.type, ordinals[block.type]),
                    grade=book.grade,
                    volume=book.volume,
                    unit_id=unit.unit_id,
                    chapter=unit.chapter,
                    chapter_title=unit.chapter_title,
                    lesson=unit.lesson,
                    lesson_title=unit.title,
                    section=block.section,
                    type=block.type,
                    label=block.label,
                    text=block.text,
                    page_start=min(block.pages),
                    page_end=max(block.pages),
                    extraction=extraction,
                    source_file=book.file,
                    corpus_version=corpus_version,
                )
            )
    return chunks
