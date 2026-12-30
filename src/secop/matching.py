"""Matching rules for saved searches (SPEC section 4).

The same rules must exist in JavaScript (``site/matching.js``); both
implementations are checked against ``tests/fixtures/matching_cases.json``.
To keep them identical, a "word character" is defined explicitly as
``[0-9a-z]`` after normalization instead of relying on each language's ``\\w``.

Order inside one search, for one field (title or description):

1. ``exclude`` is checked on the normalized text; any hit in either field
   removes the process from the search.
2. Every ``ignore_phrases`` occurrence is located on that same text, the spans
   are merged and each merged span is replaced by :data:`MASK_SEPARATOR`.
3. ``include`` terms, plus the synonyms they brought, are searched in the
   masked text.

UNSPSC prefixes do not look at the text, so masking never affects them.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

WORD_CHARACTERS = "0-9a-z"
PREFIX_WILDCARD = "*"
UNSPSC_VERSION_PREFIX = "V1."
# Replaces each masked span. It is not a word character and not a space, so
# the text on both sides can never join into a new word or phrase.
MASK_SEPARATOR = "\u0000"
SYNONYM_LABEL = "{term} (sinónimo de {source})"


class SynonymError(ValueError):
    """A term belongs to more than one synonym group."""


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


def split_term(term: str) -> tuple[str, bool]:
    """Normalized body of a term and whether it ends with ``*``.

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
    return body, is_prefix


def compile_term(term: str, consume_word: bool = False) -> re.Pattern[str]:
    """Compile a search term into a regular expression over normalized text.

    A trailing ``*`` means "word prefix". Without it, the whole word or phrase
    must match. Word boundaries use ``[0-9a-z]`` (see module docstring).

    Parameters
    ----------
    consume_word : bool
        For prefix terms, make the match run to the end of the word. Used for
        ``ignore_phrases``: masking ``"ab cd*"`` in ``"ab cdef gh"`` must cover
        "cdef" entirely, leaving no "ef" behind.

    Raises
    ------
    ValueError
        If the term is empty after normalization.
    """
    body, is_prefix = split_term(term)
    pattern = f"(?<![{WORD_CHARACTERS}]){re.escape(body)}"
    if not is_prefix:
        pattern += f"(?![{WORD_CHARACTERS}])"
    elif consume_word:
        pattern += f"[{WORD_CHARACTERS}]*"
    return re.compile(pattern)


def compile_any(terms: Sequence[str]) -> re.Pattern[str] | None:
    """One pattern that finds whether any of ``terms`` occurs (quick filter)."""
    if not terms:
        return None
    alternatives = []
    for term in terms:
        body, is_prefix = split_term(term)
        alternatives.append(re.escape(body) + ("" if is_prefix else f"(?![{WORD_CHARACTERS}])"))
    return re.compile(f"(?<![{WORD_CHARACTERS}])(?:{'|'.join(alternatives)})")


def term_in_group(term: str, group: Sequence[str]) -> bool:
    """SPEC section 4: a term belongs to a group if it equals a member (ignoring
    the trailing ``*``) or a prefix member covers it ("abcs" belongs through
    ``abc*``)."""
    body, _ = split_term(term)
    for member in group:
        member_body, member_is_prefix = split_term(member)
        if body == member_body or (member_is_prefix and body.startswith(member_body)):
            return True
    return False


def validate_synonym_groups(groups: Sequence[Sequence[str]], terms: Iterable[str] = ()) -> None:
    """Raise :class:`SynonymError` if a member of a group, or one of ``terms``,
    belongs to more than one group. Expansion happens only once, so an
    ambiguous term would give a result that depends on the group order."""
    candidates = [member for group in groups for member in group] + list(terms)
    for term in dict.fromkeys(candidates):
        owners = [index for index, group in enumerate(groups) if term_in_group(term, group)]
        if len(owners) > 1:
            listed = "; ".join(str(list(groups[i])) for i in owners)
            raise SynonymError(f"Term {term!r} belongs to more than one synonym group: {listed}")


def expand_synonyms(
    include: Sequence[str], groups: Sequence[Sequence[str]]
) -> tuple[tuple[str, str], ...]:
    """Members added to ``include`` by the synonym groups, once, without chaining.

    Returns
    -------
    tuple of (member, source)
        ``source`` is the ``include`` term that brought ``member``. Members that
        are already an ``include`` term (same body and wildcard) or that an
        earlier term already brought are skipped.
    """
    seen = {split_term(term) for term in include}
    added: list[tuple[str, str]] = []
    for term in include:
        for group in groups:
            if not term_in_group(term, group):
                continue
            for member in group:
                key = split_term(member)
                if key not in seen:
                    seen.add(key)
                    added.append((member, term))
    return tuple(added)


def overlapping(pattern: re.Pattern[str]) -> re.Pattern[str]:
    """Wrap ``pattern`` in a lookahead so :func:`find_spans` sees overlapping matches."""
    return re.compile(f"(?=({pattern.pattern}))")


def find_spans(pattern: re.Pattern[str], text: str) -> list[tuple[int, int]]:
    """Every match in ``text`` of a pattern built by :func:`overlapping`."""
    return [(m.start(1), m.end(1)) for m in pattern.finditer(text) if m.end(1) > m.start(1)]


def merge_spans(spans: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """Join overlapping or touching spans; the result is sorted."""
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def mask_text(text: str, patterns: Sequence[re.Pattern[str]]) -> str:
    """Locate every pattern on the original ``text``, merge the spans and
    replace each merged span by :data:`MASK_SEPARATOR`. The order of
    ``patterns`` does not change the result. Patterns come from
    :func:`overlapping`."""
    return _mask_spans(text, [span for pattern in patterns for span in find_spans(pattern, text)])


def _mask_spans(text: str, spans: Iterable[tuple[int, int]]) -> str:
    spans = merge_spans(spans)
    if not spans:
        return text
    pieces = []
    position = 0
    for start, end in spans:
        pieces.append(text[position:start])
        pieces.append(MASK_SEPARATOR)
        position = end
    pieces.append(text[position:])
    return "".join(pieces)


@dataclass(frozen=True)
class TermMatch:
    """A term that matched: an ``include`` term, or a synonym and its source."""

    term: str
    source: str | None = None

    @property
    def label(self) -> str:
        if self.source is None:
            return self.term
        return SYNONYM_LABEL.format(term=self.term, source=self.source)


@dataclass(frozen=True)
class Search:
    """A saved search from ``config/searches.yml``.

    ``synonym_terms`` holds the members added by the synonym groups, already
    expanded once (see :func:`expand_synonyms` and :func:`make_search`).
    """

    id: str
    name: str
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    unspsc_prefixes: tuple[str, ...] = ()
    ignore_phrases: tuple[str, ...] = ()
    use_synonyms: bool = True
    synonym_terms: tuple[tuple[str, str], ...] = ()
    _term_patterns: tuple[tuple[TermMatch, re.Pattern[str]], ...] = field(
        init=False, repr=False, compare=False
    )
    _exclude_patterns: tuple[tuple[str, re.Pattern[str]], ...] = field(
        init=False, repr=False, compare=False
    )
    # (phrase, plain pattern used as a quick filter, overlapping pattern for spans)
    _ignore_patterns: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = field(
        init=False, repr=False, compare=False
    )
    # True if masking could create a hit (a term starting or ending with a
    # non-word character, where the mask itself becomes the word boundary);
    # otherwise a text without hits needs no masking.
    _mask_can_add: bool = field(init=False, repr=False, compare=False)
    # Quick filters: one scan tells whether any term / exclude can match.
    _any_term: re.Pattern[str] | None = field(init=False, repr=False, compare=False)
    _any_exclude: re.Pattern[str] | None = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Every search needs an 'id'.")
        if not self.include and not self.unspsc_prefixes:
            raise ValueError(f"Search {self.id!r} needs 'include' or 'unspsc_prefixes'.")
        if self.synonym_terms and not self.use_synonyms:
            raise ValueError(f"Search {self.id!r} has synonyms but 'use_synonyms' is false.")
        by_source: dict[str, list[tuple[str, str]]] = {}
        for member, source in self.synonym_terms:
            by_source.setdefault(source, []).append((member, source))
        ordered: list[TermMatch] = []
        for term in self.include:
            ordered.append(TermMatch(term))
            ordered.extend(TermMatch(m, s) for m, s in by_source.pop(term, []))
        ordered.extend(TermMatch(m, s) for pairs in by_source.values() for m, s in pairs)
        object.__setattr__(
            self, "_term_patterns", tuple((t, compile_term(t.term)) for t in ordered)
        )
        object.__setattr__(
            self, "_exclude_patterns", tuple((t, compile_term(t)) for t in self.exclude)
        )
        object.__setattr__(self, "_any_term", compile_any([t.term for t in ordered]))
        object.__setattr__(self, "_any_exclude", compile_any(self.exclude))
        ignore_patterns = []
        for phrase in self.ignore_phrases:
            plain = compile_term(phrase, consume_word=True)
            ignore_patterns.append((phrase, plain, overlapping(plain)))
        object.__setattr__(self, "_ignore_patterns", tuple(ignore_patterns))
        object.__setattr__(
            self,
            "_mask_can_add",
            any(
                not re.match(f"[{WORD_CHARACTERS}]", body[0]) or not re.match(f"[{WORD_CHARACTERS}]", body[-1])
                for body in (split_term(t.term)[0] for t in ordered)
            ),
        )
        object.__setattr__(
            self,
            "unspsc_prefixes",
            tuple(strip_unspsc_prefix(str(p)) for p in self.unspsc_prefixes),
        )

    @property
    def terms(self) -> tuple[TermMatch, ...]:
        """``include`` terms, each followed by the synonyms it brought."""
        return tuple(term for term, _ in self._term_patterns)


def make_search(
    id: str,
    name: str,
    include: Sequence[str] = (),
    exclude: Sequence[str] = (),
    unspsc_prefixes: Sequence[str] = (),
    ignore_phrases: Sequence[str] = (),
    use_synonyms: bool = True,
    synonyms: Sequence[Sequence[str]] = (),
) -> Search:
    """Build a :class:`Search` and expand its ``include`` terms once.

    Raises
    ------
    SynonymError
        If an ``include`` term belongs to two synonym groups.
    ValueError
        If the search is otherwise invalid.
    """
    include = tuple(include)
    synonym_terms: tuple[tuple[str, str], ...] = ()
    if use_synonyms and synonyms:
        validate_synonym_groups(synonyms, include)
        synonym_terms = expand_synonyms(include, synonyms)
    return Search(
        id=id,
        name=name,
        include=include,
        exclude=tuple(exclude),
        unspsc_prefixes=tuple(unspsc_prefixes),
        ignore_phrases=tuple(ignore_phrases),
        use_synonyms=use_synonyms,
        synonym_terms=synonym_terms,
    )


@dataclass(frozen=True)
class SearchMatch:
    """Why a process matched a search."""

    search_id: str
    matched_terms: tuple[TermMatch, ...]
    matched_unspsc_prefixes: tuple[str, ...]

    @property
    def labels(self) -> list[str]:
        """Matched terms (synonyms with their source) and UNSPSC prefixes."""
        return [t.label for t in self.matched_terms] + list(self.matched_unspsc_prefixes)


def is_excluded(search: Search, normalized_texts: Sequence[str]) -> bool:
    """True if any ``exclude`` term appears in any field (original text)."""
    if search._any_exclude is None or not any(search._any_exclude.search(t) for t in normalized_texts):
        return False
    return any(
        pattern.search(text) for _, pattern in search._exclude_patterns for text in normalized_texts
    )


def mask_ignored(
    search: Search, normalized_texts: Sequence[str], phrases: Sequence[str] | None = None
) -> tuple[str, ...]:
    """Mask the search's ``ignore_phrases`` (or only ``phrases``) in each field."""
    patterns = [
        (plain, spans)
        for phrase, plain, spans in search._ignore_patterns
        if phrases is None or phrase in phrases
    ]
    if not patterns:
        return tuple(normalized_texts)
    masked = []
    for text in normalized_texts:
        present = [spans for plain, spans in patterns if plain.search(text)]
        masked.append(mask_text(text, present) if present else text)
    return tuple(masked)


def matched_terms(search: Search, texts: Sequence[str]) -> tuple[TermMatch, ...]:
    """Terms (include and synonyms) found in any of ``texts``, in search order."""
    if search._any_term is None or not any(search._any_term.search(t) for t in texts):
        return ()
    return tuple(
        term for term, pattern in search._term_patterns if any(pattern.search(t) for t in texts)
    )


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
        ``None`` when any exclude term matches, or when, after masking the
        ignore phrases, no include term, synonym or UNSPSC prefix matches.
    """
    if is_excluded(search, normalized_texts):
        return None
    found = matched_terms(search, normalized_texts)
    if search._ignore_patterns and (found or search._mask_can_add):
        found = matched_terms(search, mask_ignored(search, normalized_texts))
    matched_prefixes = tuple(
        prefix
        for prefix in search.unspsc_prefixes
        if any(code.startswith(prefix) for code in unspsc_codes)
    )
    if not found and not matched_prefixes:
        return None
    return SearchMatch(search.id, found, matched_prefixes)


IGNORED_BY_COMBINATION = "__combination__"


def ignored_by(
    search: Search, normalized_texts: Sequence[str], unspsc_codes: Sequence[str]
) -> str | None:
    """Which ignore phrase kept a process out of a search, for the report.

    Returns
    -------
    str or None
        ``None`` if the process matches the search, is excluded, or would not
        match even without masking. Otherwise the phrase whose masking alone
        removes every include hit, or :data:`IGNORED_BY_COMBINATION` when no
        single phrase does it but several together do.
    """
    if not search._ignore_patterns or is_excluded(search, normalized_texts):
        return None
    if any(code.startswith(p) for p in search.unspsc_prefixes for code in unspsc_codes):
        return None
    if not matched_terms(search, normalized_texts):
        return None
    if matched_terms(search, mask_ignored(search, normalized_texts)):
        return None
    for phrase, _, _ in search._ignore_patterns:
        if not matched_terms(search, mask_ignored(search, normalized_texts, [phrase])):
            return phrase
    return IGNORED_BY_COMBINATION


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


# --- Free text (SPEC section 6) ---------------------------------------------
# Mirror of splitFreeText / parseFreeText / matchFreeText in site/matching.js.
# Both are checked against tests/fixtures/free_text_cases.json.

FREE_TEXT_QUOTES = re.compile("[\"“”«»]")


@dataclass(frozen=True)
class FreeTextToken:
    """One word (word prefix) or phrase (whole words) of a free-text query."""

    text: str
    is_phrase: bool
    alternatives: tuple[tuple[str, re.Pattern[str]], ...]
    added: tuple[str, ...]


def _has_word_character(text: str) -> bool:
    return re.search(f"[{WORD_CHARACTERS}]", text) is not None


def split_free_text(text: str | None, groups: Sequence[Sequence[str]] = ()) -> list[tuple[str, str, bool]]:
    """Words and phrases of a free-text query as ``(text, term, is_phrase)``.

    Quoted text is an exact phrase; each loose word is a word prefix. If the
    whole text, without quotes, belongs to a synonym group, it is one phrase.
    """
    raw = text or ""
    tokens: list[tuple[str, str, bool]] = []

    def add(piece: str, is_phrase: bool) -> None:
        normalized = normalize_text(piece).rstrip(PREFIX_WILDCARD).strip()
        if not normalized or not _has_word_character(normalized):
            return
        explicit_prefix = re.search(r"\*\s*$", piece) is not None
        term = normalized if is_phrase and not explicit_prefix else normalized + PREFIX_WILDCARD
        if all(t[1] != term for t in tokens):
            tokens.append((normalized, term, is_phrase))

    if not FREE_TEXT_QUOTES.search(raw):
        whole = normalize_text(raw).rstrip(PREFIX_WILDCARD).strip()
        if " " in whole and _has_word_character(whole) and any(term_in_group(whole, g) for g in groups):
            add(whole, True)
            return tokens
    for index, part in enumerate(FREE_TEXT_QUOTES.split(raw)):
        if index % 2 == 1:
            add(part, True)
        else:
            for word in part.split():
                add(word, False)
    return tokens


def parse_free_text(
    text: str | None, groups: Sequence[Sequence[str]] = (), use_synonyms: bool = True
) -> list[FreeTextToken]:
    """Free-text query with the synonyms of each word or phrase."""
    groups = groups if use_synonyms else ()
    result = []
    for token_text, term, is_phrase in split_free_text(text, groups):
        own_body = split_term(term)[0]
        alternatives = [(term, compile_term(term))]
        added: list[str] = []
        seen = {split_term(term)}
        for group in groups:
            if not term_in_group(term, group):
                continue
            for member in group:
                key = split_term(member)
                if key in seen:
                    continue
                seen.add(key)
                alternatives.append((member, compile_term(member)))
                if key[0] != own_body:
                    added.append(member)
        result.append(FreeTextToken(token_text, is_phrase, tuple(alternatives), tuple(added)))
    return result


def match_free_text(tokens: Sequence[FreeTextToken], normalized_fields: Sequence[str]) -> bool:
    """Every word or phrase appears in some field (fields already normalized)."""
    return all(
        any(pattern.search(field) for _, pattern in token.alternatives for field in normalized_fields)
        for token in tokens
    )


# --- Excluded words (SPEC section 6) ----------------------------------------
# Mirror of parseExcludeText / matchExclude in site/matching.js.


@dataclass(frozen=True)
class ExcludeToken:
    """One excluded word or phrase; its last word is a prefix unless it was quoted."""

    text: str
    is_phrase: bool
    pattern: re.Pattern[str]


def parse_exclude_text(text: str | None) -> list[ExcludeToken]:
    """Comma-separated parts to exclude, each one a word or a whole phrase.

    The last word of a part is a prefix. Quoted text is an exact phrase, and
    commas inside quotes do not split. No synonyms: only what the user wrote
    is excluded.
    """
    tokens: list[ExcludeToken] = []
    terms: set[str] = set()

    def add(piece: str, is_phrase: bool) -> None:
        body = normalize_text(piece).rstrip(PREFIX_WILDCARD).strip()
        if not _has_word_character(body):
            return
        explicit_prefix = re.search(r"\*\s*$", piece) is not None
        term = body if is_phrase and not explicit_prefix else body + PREFIX_WILDCARD
        if term not in terms:
            terms.add(term)
            tokens.append(ExcludeToken(body, is_phrase, compile_term(term)))

    for index, part in enumerate(FREE_TEXT_QUOTES.split(text or "")):
        if index % 2 == 1:
            add(part, True)
        else:
            for piece in part.split(","):
                add(piece, False)
    return tokens


def match_exclude(tokens: Sequence[ExcludeToken], normalized_texts: Sequence[str]) -> bool:
    """True if any word or phrase appears in ``normalized_texts`` (title and
    description only, already normalized): the process is hidden."""
    return any(token.pattern.search(text) for token in tokens for text in normalized_texts)
