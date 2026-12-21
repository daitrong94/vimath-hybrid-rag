"""Page-level PDF utilities: page subsets, upscaling and preview images.

Requires the ``ingest`` extra (pypdfium2, Pillow); both are imported lazily.
Page numbers are 1-based PDF page indices throughout.
"""

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def _check_pages(pages: Sequence[int], n_pages: int) -> None:
    if not pages:
        raise ValueError("no pages given")
    bad = [p for p in pages if not 1 <= p <= n_pages]
    if bad:
        raise ValueError(f"pages out of range 1..{n_pages}: {bad}")


def page_count(path: Path) -> int:
    """Number of pages of a PDF."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(path)
    try:
        return len(pdf)
    finally:
        pdf.close()


def extract_pages(src: Path, pages: Sequence[int], dst: Path, *, scale: float = 1.0) -> Path:
    """Write ``pages`` of ``src`` to a new PDF ``dst`` and return ``dst``.

    ``scale == 1`` copies the pages losslessly. ``scale > 1`` renders each page at ``scale`` and
    re-embeds it as a lossless image page: glyphs get larger for OCR, but no detail is added.
    """
    import pypdfium2 as pdfium

    if scale <= 0:
        raise ValueError(f"scale must be > 0, got {scale}")
    src_pdf = pdfium.PdfDocument(src)
    out = pdfium.PdfDocument.new()
    try:
        _check_pages(pages, len(src_pdf))
        if scale == 1:
            out.import_pages(src_pdf, [p - 1 for p in pages])
        else:
            for p in pages:
                page = src_pdf[p - 1]
                width, height = page.get_size()
                image = pdfium.PdfImage.new(out)
                image.set_bitmap(page.render(scale=scale))
                image.set_matrix(pdfium.PdfMatrix().scale(width * scale, height * scale))
                new_page = out.new_page(width * scale, height * scale)
                new_page.insert_obj(image)
                new_page.gen_content()
        dst.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst)
    finally:
        out.close()
        src_pdf.close()
    return dst


def _native_scale(page: Any) -> float:
    """Scale that renders a scanned page at the resolution of its image (1.0 when they agree)."""
    widths = [obj.get_px_size()[0] for obj in page.get_objects() if hasattr(obj, "get_px_size")]
    scale = max(widths, default=0) / page.get_width()
    return scale if scale > 1.05 else 1.0


def render_page_png(src: Path, page: int, dst: Path, *, scale: float | None = 1.0) -> Path:
    """Render one page of ``src`` to a PNG file ``dst``; ``scale=None`` keeps the scan resolution."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(src)
    try:
        _check_pages([page], len(pdf))
        dst.parent.mkdir(parents=True, exist_ok=True)
        pdf_page = pdf[page - 1]
        factor = _native_scale(pdf_page) if scale is None else scale
        pdf_page.render(scale=factor).to_pil().save(dst)
    finally:
        pdf.close()
    return dst


def render_book_pages(src: Path, out_dir: Path) -> dict[int, Path]:
    """Render every page of ``src`` to ``out_dir/p001.png``...; return ``{page: image}``.

    Existing images are reused only while the PDF is the same file: ``source.sha256`` records it, so
    replacing a PDF by a better copy never leaves images of the old one behind.
    """
    images = {p: out_dir / f"p{p:03d}.png" for p in range(1, page_count(src) + 1)}
    stamp = out_dir / "source.sha256"
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    if not stamp.exists() or stamp.read_text(encoding="utf-8").strip() != digest:
        for old in out_dir.glob("p[0-9]*.png"):
            old.unlink()
    for page, image in images.items():
        if not image.exists():
            render_page_png(src, page, image, scale=None)
    stamp.write_text(digest + "\n", encoding="utf-8")
    return images
