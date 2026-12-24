"""Tests for the table of contents, corrections, LaTeX normalization and the chunker.

All text is synthetic; it only mimics the layout of the textbooks.
"""

import pytest

from vimath_rag.config import load_config
from vimath_rag.ingest.chunker import BookMeta, chunk_book
from vimath_rag.ingest.convert import split_page_markers
from vimath_rag.ingest.normalize import apply_corrections, normalize_latex, normalize_unicode
from vimath_rag.ingest.toc import check_units, parse_toc, roman_to_int

TOC = """# MỤC LỤC
# CHƯƠNG I. SỐ VUI
Bài 1. Số tròn — 3
Bài 2. Số méo ..... 5
Luyện tập chung — 7
Bài tập cuối chương I — 8
# CHƯƠNG II. HÌNH VUI
| Bài 3. Hình tròn | 9 |
# HOẠT ĐỘNG THỰC HÀNH TRẢI NGHIỆM
Trò chơi — 11
Bảng tra cứu thuật ngữ — 12
"""
BOOK = BookMeta("g6v1", 6, 1, "toan6_tap1.pdf")
CFG = load_config("corpus")["chunking"]


def _units():
    return parse_toc(TOC, grade=6, volume=1, page_offset=1, n_pages=14)


def _chunks(page: str, extra: str = ""):
    return chunk_book({4: page, 5: extra}, _units()[:1], book=BOOK, cfg=CFG, corpus_version="t")


def test_toc_units_pages_and_chapters() -> None:
    units = _units()
    assert [u.unit_id for u in units] == [
        "g6-b01",
        "g6-b02",
        "g6-c01-ltc1",
        "g6-c01-btcc",
        "g6-b03",
        "g6-v1-tn1",
        "g6-v1-end1",
    ]
    assert (units[0].page_start, units[0].page_end) == (4, 5)
    assert (units[4].chapter, units[4].chapter_title) == (2, "HÌNH VUI")
    assert units[-1].page_end == 14
    assert check_units(units) == []


def test_toc_check_reports_misread_lesson_number() -> None:
    units = parse_toc(TOC.replace("Bài 2", "Bài 8"), grade=6, volume=1, page_offset=1, n_pages=14)
    assert any("consecutive" in p for p in check_units(units))


@pytest.mark.parametrize(("roman", "value"), [("I", 1), ("IV", 4), ("IX", 9), ("X", 10)])
def test_roman_to_int(roman: str, value: int) -> None:
    assert roman_to_int(roman) == value


def test_blocks_get_types_labels_and_sections() -> None:
    page = """# BÀI 9. SAI SỐ
## 1. SỐ TRÒN
**HĐ1** Quan sát.

**HĐ2** Trả lời.

> **Số tròn** là số có dạng tròn.

**Ví dụ 1.** Cho số $8$.

> **Ghi chú:** Nhìn kĩ.

**Giải**

Số $8$ tròn.

**Luyện tập 1**

Tìm số tròn.
"""
    chunks = _chunks(page, "# BÀI TẬP\n## 1.1.\n**1.1.** Tính.\n\na) $1$;\n\n**1.2.** Vẽ.")
    assert [(c.type.value, c.label) for c in chunks] == [
        ("explanation", None),
        ("definition", None),
        ("example", "Ví dụ 1"),
        ("exercise", "Luyện tập 1"),
        ("exercise", "1.1"),
        ("exercise", "1.2"),
    ]
    assert chunks[0].text == "HĐ1. Quan sát.\n\nHĐ2. Trả lời."
    assert chunks[0].section == "SỐ TRÒN"
    assert "Ghi chú: Nhìn kĩ." in chunks[2].text
    assert "Giải." in chunks[2].text
    assert chunks[4].section == "Bài tập"
    assert (chunks[4].page_start, chunks[0].page_start) == (5, 4)
    # The lesson comes from the table of contents, not from the (wrong) heading.
    assert (chunks[0].lesson, chunks[0].lesson_title) == (1, "Số tròn")


def test_box_title_that_starts_like_a_label_is_not_an_exercise() -> None:
    chunks = _chunks("> **Vận dụng số tròn để đếm**\n>\n> Ta đếm từng số.")
    assert [c.type.value for c in chunks] == ["explanation"]


@pytest.mark.parametrize(
    ("section", "box", "expected"),
    [
        ("Số tròn", "$(a \\circ b)^2 = a^2 \\circ b^2$.", "formula"),
        ("Công thức tính số tròn", "Mỗi vòng dài bằng ba lần số tròn.", "formula"),
        ("Dấu hiệu nhận biết số tròn", "a) Số không méo thì tròn.", "theorem"),
        ("Số tròn", "❶ Muốn làm tròn số méo, ta gọt số đó.", "theorem"),
        ("Số tròn", "Nếu một số không méo thì số đó tròn.", "theorem"),
        ("Tính chất của số tròn", "Số không méo được gọi là số tròn.", "definition"),
        ("Số tròn", "Hôm nay cả lớp cùng đếm số.", "explanation"),
    ],
)
def test_box_type_from_wording_then_section(section: str, box: str, expected: str) -> None:
    chunks = _chunks(f"## 1. {section}\n\n> {box}")
    assert [c.type.value for c in chunks] == [expected]


def test_title_above_a_box_joins_the_box() -> None:
    page = "**Định lí 1** (Tính chất số tròn)\n\n> Số tròn thì không méo.\n\n> Số méo là số không tròn."
    chunks = _chunks(page)
    assert [c.type.value for c in chunks] == ["theorem", "definition"]
    assert chunks[0].text == "Định lí 1. (Tính chất số tròn)\n\nSố tròn thì không méo."


def test_statement_above_a_box_stays_separate() -> None:
    chunks = _chunks("**Định lí 1.** Số tròn thì không méo.\n\n> Số méo là số không tròn.")
    assert [c.type.value for c in chunks] == ["theorem", "definition"]


def test_toc_end_of_year_review_is_not_experiential() -> None:
    toc = TOC.replace("Bảng tra cứu", "Bài tập ôn tập cuối năm — 12\nBảng tra cứu").replace(
        "ngữ — 12", "ngữ — 13"
    )
    unit = parse_toc(toc, grade=6, volume=1, page_offset=1, n_pages=14)[-2]
    assert (unit.unit_id, unit.kind, unit.chapter) == ("g6-otcn", "review", None)


def test_long_explanations_are_split_and_figures_attached() -> None:
    page = "\n\n".join(["Đoạn văn. " * 60] * 4) + "\n\n> Số méo là số không tròn.\n\n[Hình 1.1]"
    chunks = _chunks(page)
    explanations = [c for c in chunks if c.type == "explanation"]
    assert len(explanations) > 1
    assert all(len(c.text) <= CFG["max_chars"] for c in explanations)
    assert chunks[-1].text.endswith("[Hình 1.1]")
    assert chunks[-1].type == "definition"


def test_corrections_must_match_exactly() -> None:
    pages = {1: "a : b, a : b", 2: "x"}
    fix = {"page": 1, "find": "a : b", "replace": "a \\vdots b"}
    assert apply_corrections(pages, [{**fix, "count": 2}])[1] == "a \\vdots b, a \\vdots b"
    with pytest.raises(ValueError, match="occurs 2 times"):
        apply_corrections(pages, [fix])


def test_normalize_latex_only_touches_math() -> None:
    text = r"\dfrac ngoài, $\left(\dfrac{1}{2}\right) = 0{,}5$ và $1\ 000$"
    assert normalize_latex(text) == r"\dfrac ngoài, $(\frac{1}{2}) = 0,5$ và $1\,000$"


def test_normalize_latex_rewrites_bracket_delimiters() -> None:
    assert normalize_latex(r"Cho \(\dfrac{1}{2}\) và \[x^2\]") == r"Cho $\frac{1}{2}$ và $$x^2$$"
    assert normalize_latex(r"$\begin{cases}a\\[2pt]b\end{cases}$").count("$") == 2


def test_normalize_unicode_composes_and_drops_invisible() -> None:
    assert normalize_unicode("so\u0302\u0301\u200b\u00a01&nbsp;2") == "số 1 2"


def test_split_page_markers() -> None:
    md = "<!-- page: 3 -->\n\nba\n\n<!-- page: 4 -->\n\nbốn\n"
    assert split_page_markers(md) == {3: "ba\n", 4: "bốn\n"}
