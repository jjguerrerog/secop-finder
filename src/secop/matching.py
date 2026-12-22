"""Matching rules for saved searches (SPEC section 4).

The same rules must exist in JavaScript (``site/matching.js``); both
implementations are checked against ``tests/fixtures/matching_cases.json``.
To keep them identical, a "word character" is defined explicitly as
``[0-9a-z]`` after normalization instead of relying on each language's ``\\w``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

WORD_CHARACTERS = "0-9a-z"
PREFIX_WILDCARD = "*"
UNSPSC_VERSION_PREFIX = "V1."


def normalize_text(text: str | None) -> str:
    """Lowercase, remove accents and collapse whitespace.

    Parameters
    ----------
    text : str or None
        Free text from the source or a search term. ``None`` gives ``""``.

    Returns
    -------
    str
        Normalized text. Combining marks (Unicode category ``M*``) are removed
        after NFKD decomposition, so "Ó" becomes "o" and "ñ" becomes "n".
    """
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(
        char for char in decomposed if not unicodedata.category(char).startswith("M")
    )
    return " ".join(without_marks.lower().split())


def strip_unspsc_prefix(code: str) -> str:
    """Remove the ``V1.`` version prefix from a UNSPSC code, if present."""
    code = code.strip()
    if code.upper().startswith(UNSPSC_VERSION_PREFIX):
        return code[len(UNSPSC_VERSION_PREFIX) :]
    return code


def compile_term(term: str) -> re.Pattern[str]:
    """Compile a search term into a regular expression over normalized text.

    A trailing ``*`` means "word prefix". Without it, the whole word or phrase
    must match. Word boundaries use ``[0-9a-z]`` (see module docstring).

    Raises
    ------
    ValueError
        If the term is empty after normalization.
    """
    normalized = normalize_text(term)
    is_prefix = normalized.endswith(PREFIX_WILDCARD)
    body = normalized.rstrip(PREFIX_WILDCARD).strip()
    if not body:
        raise ValueError(f"Search term is empty after normalization: {term!r}")
    pattern = f"(?<![{WORD_CHARACTERS}]){re.escape(body)}"
    if not is_prefix:
        pattern += f"(?![{WORD_CHARACTERS}])"
    return re.compile(pattern)


@dataclass(frozen=True)
class Search:
    """A saved search from ``config/searches.yml``."""

    id: str
    name: str
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    unspsc_prefixes: tuple[str, ...] = ()
    _include_patterns: tuple[tuple[str, re.Pattern[str]], ...] = field(
        init=False, repr=False, compare=False
    )
    _exclude_patterns: tuple[tuple[str, re.Pattern[str]], ...] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Every search needs an 'id'.")
        if not self.include and not self.unspsc_prefixes:
            raise ValueError(f"Search {self.id!r} needs 'include' or 'unspsc_prefixes'.")
        object.__setattr__(
            self, "_include_patterns", tuple((t, compile_term(t)) for t in self.include)
        )
        object.__setattr__(
            self, "_exclude_patterns", tuple((t, compile_term(t)) for t in self.exclude)
        )
        object.__setattr__(
            self,
            "unspsc_prefixes",
            tuple(strip_unspsc_prefix(str(p)) for p in self.unspsc_prefixes),
        )


@dataclass(frozen=True)
class SearchMatch:
    """Why a process matched a search."""

    search_id: str
    matched_terms: tuple[str, ...]
    matched_unspsc_prefixes: tuple[str, ...]


def match_search(
    search: Search,
    normalized_texts: Sequence[str],
    unspsc_codes: Sequence[str],
) -> SearchMatch | None:
    """Apply one search to one process.

    Parameters
    ----------
    search : Search
        The saved search.
    normalized_texts : sequence of str
        Title and description, already passed through :func:`normalize_text`.
        Each text is checked separately, so a phrase cannot span two fields.
    unspsc_codes : sequence of str
        UNSPSC codes without the ``V1.`` prefix.

    Returns
    -------
    SearchMatch or None
        ``None`` when no include term or UNSPSC prefix matches, or when any
        exclude term matches.
    """
    for _, pattern in search._exclude_patterns:
        if any(pattern.search(text) for text in normalized_texts):
            return None
    matched_terms = tuple(
        term
        for term, pattern in search._include_patterns
        if any(pattern.search(text) for text in normalized_texts)
    )
    matched_prefixes = tuple(
        prefix
        for prefix in search.unspsc_prefixes
        if any(code.startswith(prefix) for code in unspsc_codes)
    )
    if not matched_terms and not matched_prefixes:
        return None
    return SearchMatch(search.id, matched_terms, matched_prefixes)


def match_process(
    searches: Iterable[Search],
    title: str | None,
    description: str | None,
    unspsc_codes: Sequence[str] = (),
) -> list[SearchMatch]:
    """Apply every search to one process; a process may match several."""
    normalized_texts = (normalize_text(title), normalize_text(description))
    codes = [strip_unspsc_prefix(code) for code in unspsc_codes]
    matches = []
    for search in searches:
        result = match_search(search, normalized_texts, codes)
        if result is not None:
            matches.append(result)
    return matches
