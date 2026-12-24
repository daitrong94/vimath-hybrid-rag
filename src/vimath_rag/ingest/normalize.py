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

_NEW_TO_OLD = {
    first + new: old + second
    for first, second, olds, news in (
        ("o", "a", "òóỏõọ", "àáảãạ"),
        ("o", "e", "òóỏõọ", "èéẻẽẹ"),
        ("u", "y", "ùúủũụ", "ỳýỷỹỵ"),
    )
    for old, new in zip(olds, news, strict=True)
}
_OLD_TO_NEW = {old: new for new, old in _NEW_TO_OLD.items()}
# Only at the end of a syllable, and not after q ("quý" is q-u + ý).
_TONE_RE = {
    "old": re.compile(rf"(?<!q)(?:{'|'.join(_NEW_TO_OLD)})(?!\w)", re.IGNORECASE),
    "new": re.compile(rf"(?<!q)(?:{'|'.join(_OLD_TO_NEW)})(?!\w)", re.IGNORECASE),
}


def normalize_unicode(text: str) -> str:
    """NFC-normalize, drop invisible characters, turn non-breaking spaces (also written
    ``&nbsp;``) into spaces."""
    text = _INVISIBLE_RE.sub("", unicodedata.normalize("NFC", text)).replace("&nbsp;", " ")
    return re.sub("[\u00a0\u202f\u3000]", " ", text)


def normalize_latex(text: str, *, unify_frac: bool = True, strip_left_right: bool = True) -> str:
    """Rewrite ``\\(...\\)`` / ``\\[...\\]`` as ``$...$`` / ``$$...$$`` and canonicalize the LaTeX
    inside them: ``\\dfrac``/``\\tfrac`` -> ``\\frac``, drop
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

    text = re.sub(r"(?<!\\)\\[()]", "$", text)
    text = re.sub(r"(?<!\\)\\[\[\]]", "$$", text)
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
    """Place the tone mark of final ``oa``/``oe``/``uy`` consistently, for search keys:
    ``hoà``/``luỹ`` (new) <-> ``hòa``/``lũy`` (old). ``quý`` and ``loại`` are left alone."""
    table = _NEW_TO_OLD if style == "old" else _OLD_TO_NEW
    return _TONE_RE[style].sub(lambda m: table[m[0].lower()], text)


def fold_i_y(text: str) -> str:
    """Fold the i/y spelling variants of open syllables (``lý`` -> ``lí``, ``kỹ`` -> ``kĩ``), for
    search keys (ablation A2). Expects lowercase text."""
    return re.sub(
        r"\b([hklmstv])([yỳýỷỹỵ])\b", lambda m: m[1] + "iìíỉĩị"["yỳýỷỹỵ".index(m[2])], text
    )


def latex_to_words(text: str) -> str:
    """Rewrite math for lexical search, e.g. ``\\sqrt{x}`` -> "căn bậc hai của x",
    ``x^2`` -> "x bình phương" (ablation A2). TODO(M4)."""
    raise NotImplementedError("TODO(M4): latex_to_words")
