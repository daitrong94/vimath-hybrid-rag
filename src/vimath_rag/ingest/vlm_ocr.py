"""OCR a textbook page with a vision LLM (page image -> Markdown + LaTeX)."""

import re
from dataclasses import replace
from pathlib import Path

from vimath_rag.generation.llm import LLMClient, LLMResponse, Message
from vimath_rag.generation.prompts import OCR_PAGE

_FENCE_RE = re.compile(r"\A\s*```(?:markdown|md)?[ \t]*\n(.*?)\n?```\s*\Z", re.DOTALL)


def strip_code_fence(text: str) -> str:
    """Remove a code fence that wraps the whole answer, if any."""
    m = _FENCE_RE.match(text)
    return (m[1] if m else text).strip()


def ocr_page(image: Path, client: LLMClient, *, max_tokens: int) -> LLMResponse:
    """Transcribe one page image; raises ``LLMResponseError`` when the model returns no text."""
    message = Message("user", OCR_PAGE, images=(image,))
    response = client.generate([message], temperature=0.0, max_tokens=max_tokens)
    return replace(response, text=strip_code_fence(response.text))
