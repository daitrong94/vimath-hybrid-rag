"""Text normalization for Vietnamese math Markdown (docs/DATA.md, section 3.3).

Display text keeps the textbook's spelling. Search keys (BM25 tokens, concept aliases) may be
normalized more aggressively: tone-mark placement, i/y variants, LaTeX rewriting.
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any, Literal

ToneStyle = Literal["old", "new"]

_INVISIBLE_RE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_MATH_RE = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$", re.DOTALL)


def normalize_unicode(text: str) -> str:
    """NFC-normalize, drop invisible characters, turn non-breaking spaces into spaces."""
    text = _INVISIBLE_RE.sub("", unicodedata.normalize("NFC", text))
    return re.sub("[\u00a0\u202f\u3000]", " ", text)


def normalize_latex(text: str, *, unify_frac: bool = True, strip_left_right: bool = True) -> str:
    """Canonicalize LaTeX inside ``$...$`` / ``$$...$$``: ``\\dfrac``/``\\tfrac`` -> ``\\frac``, drop
    ``\\left``/``\\right``, ``{,}`` -> ``,``, one style of thousands space, collapsed blanks."""

    def fix(m: re.Match[str]) -> str:
        s = m[0]
        if unify_frac:
            s = re.sub(r"\\[dt]frac(?![a-zA-Z])", r"\\frac", s)
        if strip_left_right:
            s = re.sub(r"\\(?:left|right)(?![a-zA-Z])\s*\.?", "", s)
        s = s.replace("{,}", ",")
        s = re.sub(r"(?<=\d)(?:\\ |\\,|~)(?=\d{3}(?!\d))", r"\\,", s)
        return re.sub(r"[ \t]+", " ", s)

    return _MATH_RE.sub(fix, text)


def strip_page_furniture(text: str, patterns: Sequence[str]) -> str:
    """Remove lines matching ``patterns`` (watermarks, running headers, page numbers)."""
    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.MULTILINE)
    return text


def apply_corrections(
    pages: Mapping[int, str], corrections: Sequence[Mapping[str, Any]]
) -> dict[int, str]:
    """Apply manual OCR fixes (``configs/ocr_corrections/{book_id}.yaml``) to per-page text.

    Raises ``ValueError`` when a pattern does not occur exactly ``count`` times, so that stale
    corrections are noticed after a new OCR run.
    """
    fixed = dict(pages)
    for c in corrections:
        found = fixed[c["page"]].count(c["find"])
        if found != c.get("count", 1):
            raise ValueError(f"page {c['page']}: {c['find']!r} occurs {found} times")
        fixed[c["page"]] = fixed[c["page"]].replace(c["find"], c["replace"])
    return fixed


def normalize_tone_marks(text: str, style: ToneStyle = "old") -> str:
    """Place tone marks consistently (``hòa`` vs ``hoà``) for search keys. TODO(M2)."""
    raise NotImplementedError("TODO(M2): normalize_tone_marks")


def fold_i_y(text: str) -> str:
    """Fold i/y spelling variants (``lí``/``lý``) for search keys (ablation A2). TODO(M2)."""
    raise NotImplementedError("TODO(M2): fold_i_y")


def latex_to_words(text: str) -> str:
    """Rewrite math for lexical search, e.g. ``\\sqrt{x}`` -> "căn bậc hai của x",
    ``x^2`` -> "x bình phương" (ablation A2). TODO(M4)."""
    raise NotImplementedError("TODO(M4): latex_to_words")
