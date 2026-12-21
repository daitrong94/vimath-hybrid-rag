"""Convert a PDF to Markdown with LaTeX formulas and ``<!-- page: N -->`` markers.

Backends (``configs/corpus.yaml: ocr.backend``):
- ``vlm``: vision LLM on rendered page images (:func:`convert_with_llm`), the chosen backend.
- ``text_layer``: extract the PDF text layer with pypdfium2 (fast, CPU; formulas are usually lost).
- ``marker`` / ``mineru``: run the OCR tool's command-line interface in a subprocess on Colab T4
  (extras ``ocr-marker`` / ``ocr-mineru``). Calling the CLI instead of importing the tool keeps
  its heavy, separately licensed stack and its pinned LLM SDK versions out of this package.

Each conversion writes ``{book_id}.md`` and ``{book_id}.manifest.json`` (tool, version, command,
time) under ``data/processed/md/`` so the corpus can be traced and rebuilt.
"""

import json
import re
import threading
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

from vimath_rag.eval.tracking import BudgetExceededError
from vimath_rag.generation.llm import (
    LLMClient,
    LLMResponse,
    LLMResponseError,
    LLMUnavailableError,
)
from vimath_rag.generation.prompts import OCR_PROMPT_VERSION
from vimath_rag.ingest.pdf_pages import page_count, render_page_png
from vimath_rag.ingest.vlm_ocr import ocr_page

Backend = Literal["vlm", "text_layer", "marker", "mineru"]

# Marker --paginate_output puts a line "{N}" + 48 dashes before each page (N = 0-based page id).
# Braces are optional here so that both renderings of the README format are accepted.
_MARKER_PAGE_SEP_RE = re.compile(r"^\{?(\d+)\}?-{48}[ \t]*$", re.MULTILINE)


_PAGE_MARKER_RE = re.compile(r"^<!-- page: (\d+) -->[ \t]*$", re.MULTILINE)


def split_page_markers(markdown: str) -> dict[int, str]:
    """Split converted Markdown on ``<!-- page: N -->`` markers into ``{page: text}``."""
    parts = _PAGE_MARKER_RE.split(markdown)
    return {int(parts[i]): parts[i + 1].strip("\n") + "\n" for i in range(1, len(parts), 2)}


def split_paginated_markdown(markdown: str) -> list[tuple[int, str]]:
    """Split Marker ``--paginate_output`` Markdown into ``(page_id, text)`` pairs.

    ``page_id`` is the number in the separator (0-based in Marker). Text before the first
    separator, if any, is returned with ``page_id = -1``. Returns ``[]`` when there is no separator.
    """
    matches = list(_MARKER_PAGE_SEP_RE.finditer(markdown))
    if not matches:
        return []
    pages: list[tuple[int, str]] = []
    head = markdown[: matches[0].start()].strip()
    if head:
        pages.append((-1, head))
    for m, nxt in zip(matches, [*matches[1:], None], strict=True):
        end = nxt.start() if nxt is not None else len(markdown)
        pages.append((int(m[1]), markdown[m.end() : end].strip()))
    return pages


def convert_pdf(
    pdf_path: Path,
    out_dir: Path,
    *,
    backend: Backend,
    command: str | None = None,
    pages: Sequence[int] | None = None,
) -> Path:
    """Convert ``pdf_path`` (optionally only ``pages``, 1-based) and return the Markdown path.

    Args:
        command: CLI template for the OCR backends with ``{pdf}`` and ``{out}`` placeholders
            (``configs/corpus.yaml: ocr.<backend>.command``, TBD after the OCR spike).

    TODO(M1): implement the three backends; turn each backend's page separators into
    ``<!-- page: N -->`` markers; record tool name and version (``importlib.metadata``)
    in the manifest.
    """
    raise NotImplementedError("TODO(M1): convert_pdf")


def convert_with_llm(
    pdf_path: Path,
    book_id: str,
    out_dir: Path,
    pages_dir: Path,
    client: LLMClient,
    *,
    max_tokens: int,
    max_consecutive_failures: int = 3,
    workers: int = 1,
) -> dict[str, Any]:
    """OCR every page with a vision LLM (``workers`` pages at a time); write ``{book_id}.md`` + manifest and return the manifest.

    Finished pages come from the client's cache, so a rerun only sends the missing ones. Failed
    pages are listed in the manifest and left out of the Markdown; after
    ``max_consecutive_failures`` API failures (e.g. daily quota used up) the rest is skipped.
    """
    n_pages = page_count(pdf_path)
    images = {p: pages_dir / book_id / f"p{p:03d}.png" for p in range(1, n_pages + 1)}
    for page, image in images.items():  # before the threads start: pdfium is not thread-safe
        if not image.exists():
            render_page_png(pdf_path, page, image)

    results: dict[int, LLMResponse] = {}
    failed: dict[int, str] = {}
    lock = threading.Lock()
    consecutive = 0

    def convert_page(page: int) -> None:
        nonlocal consecutive
        with lock:
            if consecutive >= max_consecutive_failures:
                failed[page] = "skipped"
                return
        try:
            response = ocr_page(images[page], client, max_tokens=max_tokens)
        except LLMResponseError as exc:
            message, error = f"no text ({exc.reason})", exc.reason
        except (LLMUnavailableError, BudgetExceededError) as exc:
            message, error = f"API error {str(exc)[:200]}", str(exc)[:300]
            with lock:
                consecutive += 1
        else:
            with lock:
                consecutive = 0
                results[page] = response
            source = "cache" if response.cached else f"{response.latency_ms / 1000:.0f} s"
            print(f"  page {page}/{n_pages}: {len(response.text)} chars ({source})", flush=True)
            return
        with lock:
            failed[page] = error
        print(f"  page {page}/{n_pages}: {message}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(convert_page, images))

    parts = [f"<!-- page: {p} -->\n\n{results[p].text}" for p in sorted(results)]
    usage = [
        {
            "page": p,
            "input_tokens": results[p].input_tokens,
            "output_tokens": results[p].output_tokens,
            "seconds": round(results[p].latency_ms / 1000, 1),
        }
        for p in sorted(results)
    ]
    manifest = {
        "book_id": book_id,
        "source_file": pdf_path.name,
        "backend": client.backend,
        "model": client.model,
        "prompt_version": OCR_PROMPT_VERSION,
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "n_pages": n_pages,
        "complete": not failed,
        "failed_pages": dict(sorted(failed.items())),
        "input_tokens": sum(u["input_tokens"] for u in usage),
        "output_tokens": sum(u["output_tokens"] for u in usage),
        "seconds": round(sum(u["seconds"] for u in usage), 1),
        "per_page": usage,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{book_id}.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    (out_dir / f"{book_id}.manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
