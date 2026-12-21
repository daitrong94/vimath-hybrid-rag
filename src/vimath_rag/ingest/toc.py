"""Textbook units (lessons, practice sections, chapter reviews) from the table of contents.

The table of contents is the source of truth for chapter and lesson numbers: the vision LLM
sometimes invents or misreads them in page headings (docs/DATA.md, section 3.2).
"""

import re
from collections import Counter
from dataclasses import dataclass, replace

_ROMAN = {"I": 1, "V": 5, "X": 10}
_CHAPTER_RE = re.compile(r"^CHƯƠNG\s+([IVX]+)\W+(.+)$", re.IGNORECASE)
_EXPERIENTIAL_RE = re.compile(r"^HOẠT ĐỘNG THỰC HÀNH TRẢI NGHIỆM", re.IGNORECASE)
_ENTRY_RE = re.compile(r"^(.+?)[\s.…·—–\-|]+(\d{1,3})\s*\|?$")
_LESSON_RE = re.compile(r"^Bài\s+(\d+)\s*\.\s*(.+)$", re.IGNORECASE)
_PRACTICE_RE = re.compile(r"^Luyện tập chung", re.IGNORECASE)
_REVIEW_RE = re.compile(r"^Bài tập cuối chương", re.IGNORECASE)
_YEAR_REVIEW_RE = re.compile(r"^Bài tập ôn tập cuối năm", re.IGNORECASE)
_BACK_MATTER_RE = re.compile(r"^(Bảng|Mục lục|Lời|Hướng dẫn sử dụng)", re.IGNORECASE)


@dataclass(frozen=True)
class Unit:
    """One entry of the table of contents, with its PDF page range."""

    unit_id: str  # e.g. "g6-b10", "g6-c02-ltc1", "g6-c02-btcc", "g6-otcn", "g6-v1-tn1"
    kind: str  # lesson | practice | review | experiential | back_matter
    title: str
    chapter: int | None
    chapter_title: str | None
    lesson: int | None
    page_start: int  # 1-based PDF pages, inclusive
    page_end: int


def roman_to_int(roman: str) -> int:
    values = [_ROMAN[c] for c in roman.upper()]
    pairs = zip(values, [*values[1:], 0], strict=True)
    return sum(-v if v < following else v for v, following in pairs)


def parse_toc(
    markdown: str, *, grade: int, volume: int, page_offset: int, n_pages: int
) -> list[Unit]:
    """Parse the OCR text of the table of contents into units ordered by page.

    ``page_offset`` is ``pdf_page - printed_page``. A unit ends right before the next one starts
    (units start on a new page in this series).
    """
    chapter: int | None = None
    chapter_title: str | None = None
    experiential = False
    units: list[Unit] = []
    for raw in markdown.splitlines():
        line = raw.strip().lstrip("#>|-* ").replace("**", "").strip()
        if m := _CHAPTER_RE.match(line):
            chapter, chapter_title = roman_to_int(m[1]), m[2].strip(" .|")
            experiential = False
            continue
        if _EXPERIENTIAL_RE.match(line):
            chapter = chapter_title = None
            experiential = True
            continue
        m = _ENTRY_RE.match(line)
        if m is None:
            continue
        title, page = m[1].strip(" .|"), int(m[2]) + page_offset
        unit = Unit("", "", title, chapter, chapter_title, None, page, page)
        if _BACK_MATTER_RE.match(title):
            unit = replace(unit, kind="back_matter", chapter=None, chapter_title=None)
        elif lesson := _LESSON_RE.match(title):
            number = int(lesson[1])
            unit = replace(
                unit,
                kind="lesson",
                unit_id=f"g{grade}-b{number:02d}",
                title=lesson[2].strip(),
                lesson=number,
            )
        elif _PRACTICE_RE.match(title):
            unit = replace(unit, kind="practice")
        elif _REVIEW_RE.match(title):
            unit = replace(unit, kind="review", unit_id=f"g{grade}-c{chapter:02d}-btcc")
        elif _YEAR_REVIEW_RE.match(title):
            unit = replace(
                unit, kind="review", unit_id=f"g{grade}-otcn", chapter=None, chapter_title=None
            )
        elif experiential:
            unit = replace(unit, kind="experiential")
        else:
            continue
        units.append(unit)

    units.sort(key=lambda u: u.page_start)
    counts: Counter[str] = Counter()
    numbered: list[Unit] = []
    for i, unit in enumerate(units):
        if unit.kind in ("practice", "experiential", "back_matter"):
            prefix = {
                "practice": f"g{grade}-c{unit.chapter or 0:02d}-ltc",
                "experiential": f"g{grade}-v{volume}-tn",
                "back_matter": f"g{grade}-v{volume}-end",
            }[unit.kind]
            counts[prefix] += 1
            unit = replace(unit, unit_id=f"{prefix}{counts[prefix]}")
        end = units[i + 1].page_start - 1 if i + 1 < len(units) else n_pages
        numbered.append(replace(unit, page_end=max(end, unit.page_start)))
    return numbered


def check_units(units: list[Unit]) -> list[str]:
    """Problems that suggest a misread table of contents (empty list when it looks right)."""
    problems = []
    lessons = [u.lesson for u in units if u.lesson is not None]
    if not lessons:
        return ["no lessons found"]
    if lessons != list(range(lessons[0], lessons[0] + len(lessons))):
        problems.append(f"lesson numbers are not consecutive in page order: {lessons}")
    chapters = [u.chapter for u in units if u.chapter is not None]
    if chapters != sorted(chapters):
        problems.append(f"chapters are not in page order: {chapters}")
    if duplicated := [i for i, n in Counter(u.unit_id for u in units).items() if n > 1]:
        problems.append(f"duplicate units: {duplicated}")
    starts = [u.page_start for u in units]
    if len(set(starts)) != len(starts):
        problems.append("two units start on the same page")
    return problems
