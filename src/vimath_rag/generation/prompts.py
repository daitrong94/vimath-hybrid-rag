"""Vietnamese prompt templates for grounded answers, hints and the closed-book baseline.

Draft v0: iterate on the dev split only and bump ``PROMPT_VERSION`` on every change (it is
recorded with each evaluation run).
"""

from collections.abc import Sequence
from typing import Literal

from vimath_rag.generation.llm import Message
from vimath_rag.schemas import Chunk

PROMPT_VERSION = "v0"

PromptMode = Literal["answer", "hint", "closed_book"]

SYSTEM_ANSWER = """\
Bạn là gia sư Toán THCS ở Việt Nam, đang giúp một học sinh {grade_label}.
Hãy trả lời câu hỏi CHỈ dựa trên các trích đoạn sách giáo khoa (SGK) được cung cấp.

Quy tắc:
1. Chỉ dùng kiến thức có trong các trích đoạn; không dùng kiến thức ngoài chương trình {grade_label}.
2. Giữ thuật ngữ và ký hiệu như trong SGK (ví dụ dấu phẩy thập phân: 3,5).
3. Viết công thức bằng LaTeX trong cặp dấu $...$.
4. Sau mỗi ý lấy từ một trích đoạn, ghi số thứ tự trích đoạn trong ngoặc vuông, ví dụ [1].
5. Nếu các trích đoạn không đủ để trả lời, hãy nói rõ "Các trích đoạn SGK được cung cấp chưa đủ để trả lời câu hỏi này." và không tự suy diễn thêm.
6. Trả lời ngắn gọn, rõ ràng, phù hợp với học sinh.
"""

SYSTEM_HINT = """\
Bạn là gia sư Toán THCS ở Việt Nam, đang giúp một học sinh {grade_label} tự giải bài.
Hãy đưa ra GỢI Ý, KHÔNG đưa ra đáp số hay lời giải hoàn chỉnh. Chỉ dựa trên các trích đoạn SGK được cung cấp.

Quy tắc:
1. Đưa tối đa 3 gợi ý, đi từ khái quát đến cụ thể.
2. Mỗi gợi ý nêu kiến thức cần dùng (định nghĩa, định lí, công thức) và ghi nguồn [n].
3. Không dùng kiến thức ngoài chương trình {grade_label}.
4. Nếu các trích đoạn không đủ để gợi ý, hãy nói rõ điều đó.
"""

SYSTEM_CLOSED_BOOK = """\
Bạn là gia sư Toán THCS ở Việt Nam, đang giúp một học sinh {grade_label}.
Hãy trả lời câu hỏi ngắn gọn, đúng chương trình {grade_label}. Viết công thức bằng LaTeX trong cặp dấu $...$.
"""

USER_WITH_CONTEXT = """\
Các trích đoạn SGK:
{context}

Câu hỏi: {question}
"""

USER_CLOSED_BOOK = "Câu hỏi: {question}\n"

OCR_PROMPT_VERSION = "ocr-v2"

# v2: no concrete chapter/lesson numbers in the rules (v1's examples leaked into the output),
# explicit divisibility sign, speech bubbles kept, figures no longer described.
OCR_PAGE = """\
Transcribe this page of a Vietnamese grade 6-9 math textbook into Markdown.

Rules:
1. Copy the Vietnamese text exactly, with every diacritic. Do not translate, summarize, correct, solve or complete anything. Never replace a word with a synonym.
2. Write all math as LaTeX: $...$ inline, $$...$$ for displayed formulas. Keep exponents, fractions, bars over numbers (\\overline) and decimal commas. Close every $.
3. The divisibility sign is three vertical dots: write $a \\vdots b$, and $a \\not\\vdots b$ when it is struck through. The division sign is two dots: write $a : b$. Look closely, they are easy to confuse.
4. Headings: write "# CHƯƠNG <numeral>. <title>" only when a chapter banner is printed on this page, and "# BÀI <number>. <title>" only when a lesson badge is printed on this page. Copy the printed number. If there is no banner or badge, write no such heading and never guess one. "LUYỆN TẬP CHUNG", "BÀI TẬP CUỐI CHƯƠNG ..." and "BÀI TẬP" are "#" headings too. Numbered blue section titles are "## <number>. <title>". Bold titles without a number are "### <title>".
5. Start each labelled block on its own line with its printed label in bold: **Ví dụ 1**, **Giải**, **Luyện tập 2**, **Vận dụng**, **HĐ1**, **Thực hành 1**, **Chú ý**, **Nhận xét**, **Tranh luận**, **Thử thách nhỏ**, **EM CÓ BIẾT?**. Exercise numbers are bold, not headings: **1.23.** For a question marked only by a "?" icon write **Câu hỏi**.
6. Put the content of a coloured knowledge box in a blockquote (">").
7. Transcribe every speech bubble and side note completely, as a separate blockquote starting with "**Ghi chú:**", right after the paragraph it belongs to.
8. Tables become Markdown tables. The "KHÁI NIỆM, THUẬT NGỮ" and "KIẾN THỨC, KĨ NĂNG" boxes become "**KHÁI NIỆM, THUẬT NGỮ**" and "**KIẾN THỨC, KĨ NĂNG**", each followed by a bullet list.
9. Replace each figure with "[Hình]", or "[Hình <number>]" when a figure number is printed. Do not describe figures, but copy lengths and labels printed in them as "[Hình 4.1: AB = 5 cm; ...]".
10. Read two-column pages column by column. Skip the page number and the faint watermark "KẾT NỐI TRI THỨC VỚI CUỘC SỐNG".
11. An empty box printed with a question mark is "(?)". Write [?] only for text you cannot read.

Output only the Markdown, without a code fence.
"""

CONTEXT_ITEM = "[{n}] ({citation})\n{text}"


def grade_label(grade: int | None) -> str:
    """``8`` -> "lớp 8"; ``None`` -> "THCS (lớp 6–9)"."""
    return f"lớp {grade}" if grade is not None else "THCS (lớp 6–9)"


def format_citation(chunk: Chunk, printed_page_offset: int | None = None) -> str:
    """Citation such as "SGK Toán 8, Tập 1, Bài 12: <lesson title>, tr. 45".

    The printed page is ``page_start - printed_page_offset``; omit the page when the offset is
    unknown. Non-lesson units use their label (e.g. "Luyện tập chung"). TODO(M4).
    """
    raise NotImplementedError("TODO(M4): format_citation")


def build_messages(
    question: str,
    chunks: Sequence[Chunk],
    *,
    grade: int | None,
    mode: PromptMode,
) -> list[Message]:
    """Fill the templates: numbered context items ``[1]..[k]`` + the question. TODO(M4)."""
    raise NotImplementedError("TODO(M4): build_messages")
