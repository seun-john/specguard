"""Small text helpers shared by extractors and rules."""

from __future__ import annotations

import re

# A word is a run of letters/digits that may contain inner hyphens or apostrophes
# ("well-known", "don't"), or a number with separators ("1,500", "3.14").
# Markdown markers and stray punctuation such as "—" are not words.
# A URL or DOI counts as one word, as it does in Microsoft Word.
_URL = r"(?:https?://|www\.)\S+|\bdoi:\S+|\b10\.\d{4,9}/\S+"
# A statistic such as "p<0.05", "OR=2.3" or a range such as "1.2–4.1" is one word.
_STAT = r"[^\W_]*[\d.]*[<>=≤≥][-−]?[\d.]+|\d+(?:\.\d+)?[–—-]\d+(?:\.\d+)?(?![\w.])"
_WORD_RE = re.compile(rf"{_URL}|{_STAT}|\d+(?:[.,]\d+)+|[^\W_]+(?:['’\-][^\W_]+)*")

_CHAPTER_NUMBER = (
    r"\d+|[ivxlc]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty"
)
_NUMBERING_RE = re.compile(
    rf"^(?:(?:chapter|section|part)\s+(?:{_CHAPTER_NUMBER})\b\s*[:.\-–—]?\s*|\d+(?:\.\d+)*[.)]?\s+|[ivxlc]+[.)]\s+)",
    re.IGNORECASE,
)

# Typographic look-alikes folded to plain ASCII before literal matching, and characters
# that are invisible in Word but split a phrase (soft hyphen, zero-width spaces, BOM).
_FOLD_MAP = {
    "‘": "'",
    "’": "'",
    "‚": "'",
    "′": "'",
    "‛": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "″": '"',
    "\u00a0": " ",
    "\u2007": " ",
    "\u202f": " ",
}
_INVISIBLE = frozenset("\u00ad\u200b\u200c\u200d\u2060\ufeff")


def count_words(text: str, method: str = "words") -> int:
    """Count words.

    method="words" counts word tokens as described above.
    method="whitespace" counts whitespace-separated chunks, which is closer to what
    Microsoft Word reports (it counts a lone "—" as a word).
    """
    if method == "whitespace":
        return len(text.split())
    return len(_WORD_RE.findall(text))


def fold_typography(text: str) -> tuple[str, list[int]]:
    """Fold curly quotes to straight ones and drop invisible characters.

    Returns the folded text and an offset map: `offsets[i]` is the index in `text` of the
    folded character `i`, and `offsets[len(folded)]` is `len(text)`, so a match found in the
    folded text can be located in the original.
    """
    out: list[str] = []
    offsets: list[int] = []
    for i, ch in enumerate(text):
        if ch in _INVISIBLE:
            continue
        out.append(_FOLD_MAP.get(ch, ch))
        offsets.append(i)
    offsets.append(len(text))
    return "".join(out), offsets


def fold_text(text: str) -> str:
    """`fold_typography` without the offset map."""
    return fold_typography(text)[0]


def collapse_whitespace(text: str) -> str:
    """Replace every run of whitespace with a single space."""
    return re.sub(r"\s+", " ", text).strip()


def normalize_heading(text: str, *, casefold: bool = True) -> str:
    """Reduce a heading to a comparable form.

    Drops emphasis markers, leading numbering ("2.1", "Chapter 3:"), a trailing colon
    or full stop, extra whitespace, and (unless `casefold` is False) case.
    """
    cleaned = re.sub(r"^#+\s*|\s*#+$", "", text.strip())
    cleaned = re.sub(r"[*_`]", "", cleaned)
    cleaned = collapse_whitespace(cleaned)
    cleaned = _NUMBERING_RE.sub("", cleaned, count=1)
    cleaned = cleaned.rstrip(":.").strip()
    return cleaned.casefold() if casefold else cleaned


# Common names for the same academic section. Each group lists headings that mean the same
# thing, so a rule asking for "Methodology" accepts "Materials and Methods".
_HEADING_SYNONYMS: tuple[frozenset[str], ...] = (
    frozenset(
        {
            "methodology",
            "methods",
            "materials and methods",
            "methods and materials",
            "research methodology",
            "research methods",
            "research design and methodology",
        }
    ),
    frozenset(
        {
            "literature review",
            "review of literature",
            "review of the literature",
            "review of related literature",
            "review of related literatures",
        }
    ),
)
# Singular and plural forms ("Method" / "Methods", "Conclusion" / "Conclusions") are kept
# apart on purpose: list them as alternatives when either is acceptable.


def heading_synonyms(name: str) -> frozenset[str]:
    """Normalized heading names that mean the same as `name` (always includes `name`)."""
    norm = normalize_heading(name)
    for group in _HEADING_SYNONYMS:
        if norm in group:
            return group
    return frozenset({norm})


_NUMBER_WORDS = {
    w: i
    for i, w in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ],
        start=1,
    )
}
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
_CHAPTER_RE = re.compile(rf"^\W*chapter\s+({_CHAPTER_NUMBER})\b", re.IGNORECASE)


def _roman_to_int(token: str) -> int | None:
    total = 0
    values = [_ROMAN[c] for c in token]
    for i, v in enumerate(values):
        total += -v if i + 1 < len(values) and values[i + 1] > v else v
    return total or None


def chapter_number(text: str) -> int | None:
    """`CHAPTER THREE: METHODOLOGY` -> 3, `Chapter 4` -> 4, `Chapter IV` -> 4; else None."""
    m = _CHAPTER_RE.match(text.strip())
    if not m:
        return None
    token = m.group(1).lower()
    if token.isdigit():
        return int(token)
    if token in _NUMBER_WORDS:
        return _NUMBER_WORDS[token]
    return _roman_to_int(token)


def make_excerpt(text: str, start: int, end: int, width: int = 40) -> str:
    """A short single-line snippet around [start, end) with ellipses when trimmed."""
    lo = max(0, start - width)
    hi = min(len(text), end + width)
    snippet = collapse_whitespace(text[lo:hi])
    return f"{'…' if lo > 0 else ''}{snippet}{'…' if hi < len(text) else ''}"


def truncate(text: str, limit: int = 200) -> str:
    """Shorten text for display, keeping it on one line."""
    flat = collapse_whitespace(text)
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def plural(n: int, singular: str, plural_form: str | None = None) -> str:
    """`plural(1, "word")` -> "1 word"; `plural(2, "word")` -> "2 words"."""
    word = singular if n == 1 else (plural_form or singular + "s")
    return f"{n:,} {word}"
