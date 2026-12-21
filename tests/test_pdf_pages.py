"""Tests for PDF page utilities on a synthetic PDF (needs the ``ingest`` extra)."""

from pathlib import Path

import pytest

pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from vimath_rag.ingest.pdf_pages import extract_pages, render_book_pages, render_page_png  # noqa: E402


@pytest.fixture
def blank_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "blank.pdf"
    pdf = pdfium.PdfDocument.new()
    for _ in range(3):
        pdf.new_page(200, 300)
    pdf.save(path)
    pdf.close()
    return path


def _page_sizes(path: Path) -> list[tuple[float, float]]:
    pdf = pdfium.PdfDocument(path)
    try:
        return [tuple(pdf[i].get_size()) for i in range(len(pdf))]
    finally:
        pdf.close()


def test_extract_pages_keeps_selected_pages(blank_pdf: Path, tmp_path: Path) -> None:
    out = extract_pages(blank_pdf, [1, 3], tmp_path / "sub.pdf")
    assert _page_sizes(out) == [(200, 300), (200, 300)]


def test_extract_pages_upscales(blank_pdf: Path, tmp_path: Path) -> None:
    out = extract_pages(blank_pdf, [2], tmp_path / "sub_s2.pdf", scale=2)
    assert _page_sizes(out) == [(400, 600)]


def test_extract_pages_rejects_bad_pages(blank_pdf: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="out of range"):
        extract_pages(blank_pdf, [0, 4], tmp_path / "bad.pdf")


def test_render_page_png(blank_pdf: Path, tmp_path: Path) -> None:
    out = render_page_png(blank_pdf, 1, tmp_path / "p1.png")
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def _scan_pdf(path: Path, colors: list[int], *, page_size: float, px: int) -> Path:
    """One full-page image per color, like a scanned book."""
    pdf = pdfium.PdfDocument.new()
    for color in colors:
        bitmap = pdfium.PdfBitmap.new_native(px, px, pdfium.raw.FPDFBitmap_BGR)
        bitmap.fill_rect((color, color, color, 255), 0, 0, px, px)
        image = pdfium.PdfImage.new(pdf)
        image.set_bitmap(bitmap)
        image.set_matrix(pdfium.PdfMatrix().scale(page_size, page_size))
        page = pdf.new_page(page_size, page_size)
        page.insert_obj(image)
        page.gen_content()
    pdf.save(path)
    pdf.close()
    return path


def test_book_pages_keep_scan_resolution_and_follow_the_pdf(tmp_path: Path) -> None:
    from PIL import Image

    pdf = _scan_pdf(tmp_path / "book.pdf", [0, 0], page_size=50, px=100)
    images = render_book_pages(pdf, tmp_path / "pages")
    assert list(images) == [1, 2]
    with Image.open(images[2]) as image:
        assert image.size == (100, 100)
        assert image.convert("L").getpixel((50, 50)) == 0
    # A new copy of the PDF replaces every image, including those of pages that existed before.
    _scan_pdf(pdf, [255, 255, 255], page_size=50, px=100)
    images = render_book_pages(pdf, tmp_path / "pages")
    assert len(images) == 3
    with Image.open(images[2]) as image:
        assert image.convert("L").getpixel((50, 50)) == 255
