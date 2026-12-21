"""convert_with_llm on a synthetic PDF with a fake vision client (needs the ``ingest`` extra)."""

import re
from pathlib import Path

import pytest

from vimath_rag.generation.llm import LLMResponse, LLMResponseError, LLMUnavailableError

pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from vimath_rag.ingest.convert import convert_with_llm  # noqa: E402


class FakeVision:
    backend = "fake"
    model = "vision"

    def __init__(self, errors: dict[int, Exception]) -> None:
        self.errors = errors
        self.seen: list[int] = []

    def generate(self, messages, *, temperature=0.0, max_tokens=1024) -> LLMResponse:
        page = int(messages[0].images[0].stem[1:])
        self.seen.append(page)
        if page in self.errors:
            raise self.errors[page]
        return LLMResponse(f"trang {page}", "vision", 10, 5, 1.0)


def _convert(tmp_path: Path, client: FakeVision, workers: int = 1) -> tuple[dict, str]:
    pdf = pdfium.PdfDocument.new()
    for _ in range(5):
        pdf.new_page(50, 50)
    pdf.save(tmp_path / "book.pdf")
    pdf.close()
    manifest = convert_with_llm(
        tmp_path / "book.pdf",
        "g6v1",
        tmp_path / "md",
        tmp_path / "pages",
        client,
        max_tokens=10,
        max_consecutive_failures=2,
        workers=workers,
    )
    return manifest, (tmp_path / "md" / "g6v1.md").read_text(encoding="utf-8")


def test_all_pages_have_markers(tmp_path: Path) -> None:
    manifest, markdown = _convert(tmp_path, FakeVision({}))
    assert manifest["complete"]
    assert "<!-- page: 5 -->\n\ntrang 5" in markdown


def test_blocked_page_is_reported_and_others_continue(tmp_path: Path) -> None:
    client = FakeVision({2: LLMResponseError("vision", "RECITATION")})
    manifest, markdown = _convert(tmp_path, client)
    assert manifest["failed_pages"] == {2: "RECITATION"}
    assert "page: 2" not in markdown
    assert "page: 5" in markdown


def test_stops_after_consecutive_api_failures(tmp_path: Path) -> None:
    quota = LLMUnavailableError("429")
    client = FakeVision({2: quota, 3: quota})
    manifest, _ = _convert(tmp_path, client)
    assert client.seen == [1, 2, 3]
    assert set(manifest["failed_pages"]) == {2, 3, 4, 5}


def test_concurrent_pages_are_written_in_order(tmp_path: Path) -> None:
    manifest, markdown = _convert(tmp_path, FakeVision({}), workers=4)
    assert manifest["complete"]
    assert [int(n) for n in re.findall(r"page: (\d+)", markdown)] == [1, 2, 3, 4, 5]
    assert [row["page"] for row in manifest["per_page"]] == [1, 2, 3, 4, 5]
