"""SPEC section 4 and section 10 criteria on matching.

Searches and synonyms come from ``tests/fixtures/matching_cases.json`` or are
written inline; nothing here reads ``config/searches.yml``.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from secop.config import ConfigError, parse_config
from secop.matching import (
    MASK_SEPARATOR,
    Search,
    compile_term,
    expand_synonyms,
    mask_text,
    match_process,
    normalize_text,
    overlapping,
    term_in_group,
)

DEFAULTS = {"published_since": "2025-01-01", "excluded_modalities": []}


def _searches_from_cases(cases: dict[str, Any]) -> dict[str, Search]:
    config = parse_config(
        {"defaults": DEFAULTS, "synonyms": cases["synonyms"], "searches": cases["searches"]}
    )
    return {s.id: s for s in config.searches}


def _run_case(searches: dict[str, Search], case: dict[str, Any], default_ids: list[str]) -> dict[str, list[str]]:
    selected = [searches[i] for i in case.get("searches", default_ids)]
    matches = match_process(selected, case["title"], case["description"], case["unspsc_codes"])
    return {m.search_id: m.labels for m in matches}


def test_normalization_cases(matching_cases: dict[str, Any]) -> None:
    for case in matching_cases["normalization"]:
        assert normalize_text(case["input"]) == case["expected"], case


def test_masking_cases(matching_cases: dict[str, Any]) -> None:
    failures = []
    for case in matching_cases["masking"]:
        patterns = [overlapping(compile_term(p, consume_word=True)) for p in case["phrases"]]
        got = mask_text(normalize_text(case["text"]), patterns)
        if got != case["expected"]:
            failures.append((case["name"], got, case["expected"]))
    assert not failures


def test_shared_matching_cases(matching_cases: dict[str, Any]) -> None:
    searches = _searches_from_cases(matching_cases)
    failures = []
    for case in matching_cases["cases"]:
        got = _run_case(searches, case, matching_cases["default_searches"])
        if got != case["expected"]:
            failures.append((case["name"], got, case["expected"]))
    assert not failures


def test_case_file_covers_every_search(matching_cases: dict[str, Any]) -> None:
    """Every example search is used by at least one case."""
    used = set(matching_cases["default_searches"])
    for case in matching_cases["cases"]:
        used.update(case.get("searches", []))
    assert used == {s["id"] for s in matching_cases["searches"]}


def test_reordered_phrases_give_same_result_on_every_case(matching_cases: dict[str, Any]) -> None:
    """The order of ignore_phrases never changes a result, on any case text."""
    searches = _searches_from_cases(matching_cases)
    for case in matching_cases["cases"]:
        a = match_process([searches["masked"]], case["title"], case["description"], case["unspsc_codes"])
        b = match_process([searches["masked_reordered"]], case["title"], case["description"], case["unspsc_codes"])
        assert [m.labels for m in a] == [m.labels for m in b], case["name"]


@pytest.mark.parametrize("variant", ["hidrologia", "HIDROLOGÍA", "Hidrología"])
def test_accent_and_case_variants_give_same_result(variant: str) -> None:
    """SPEC §10: "hidrologia", "HIDROLOGÍA" and "Hidrología" give the same result."""
    search = Search(id="h", name="H", include=("hidrolog*",))
    matches = match_process([search], f"Estudio de {variant}", None)
    assert [m.search_id for m in matches] == ["h"]


@pytest.mark.parametrize("variant", ["hidrologia", "HIDROLOGÍA", "Hidrología"])
def test_term_written_with_any_variant_matches(variant: str) -> None:
    pattern = compile_term(variant + "*")
    for text in ("hidrologia", "HIDROLOGÍA", "Hidrología"):
        assert pattern.search(normalize_text(text))


def test_empty_term_is_rejected() -> None:
    with pytest.raises(ValueError):
        compile_term(" * ")


def test_mask_separator_is_not_a_word_character_nor_space() -> None:
    assert not re.match(r"[0-9a-z\s]", MASK_SEPARATOR)
    assert normalize_text(MASK_SEPARATOR) == MASK_SEPARATOR


def test_masked_span_is_one_separator_and_prefix_consumes_word() -> None:
    patterns = [overlapping(compile_term("red hidraulic*", consume_word=True))]
    assert mask_text("red hidraulicas rurales", patterns) == f"{MASK_SEPARATOR} rurales"
    # Without consume_word the include patterns keep prefix semantics.
    assert compile_term("hidraulic*").search("hidraulicas").group() == "hidraulic"


def test_term_in_group_rules() -> None:
    group = ["movimiento en masa", "deslizamiento*"]
    assert term_in_group("Movimiento en MASA", group)
    assert term_in_group("deslizamientos", group)
    assert term_in_group("deslizamiento*", group)
    assert term_in_group("deslizamientos*", group)
    assert not term_in_group("desliz*", group)
    assert not term_in_group("movimientos en masa", group)


def test_synonyms_expand_once_without_chaining() -> None:
    groups = [["a1", "a2"], ["b1", "b2"]]
    # "a2" brings nothing from group b, even if b were reachable through it.
    assert expand_synonyms(["a2"], groups) == (("a1", "a2"),)
    assert expand_synonyms(["a1", "a2"], groups) == ()
    assert expand_synonyms(["c"], groups) == ()


def test_term_in_two_synonym_groups_is_a_config_error() -> None:
    base = {"defaults": DEFAULTS, "searches": [{"id": "s", "name": "S", "include": ["deslizamientos"]}]}
    with pytest.raises(ConfigError, match="more than one synonym group"):
        parse_config({**base, "synonyms": [["deslizamiento*", "talud*"], ["deslizamientos", "derrumbe*"]]})
    with pytest.raises(ConfigError, match="more than one synonym group"):
        parse_config({**base, "synonyms": [["ptap", "x"], ["PTAP", "y"]]})


def test_synonym_group_needs_two_terms() -> None:
    base = {"defaults": DEFAULTS, "searches": [{"id": "s", "name": "S", "include": ["a"]}]}
    with pytest.raises(ConfigError):
        parse_config({**base, "synonyms": [["solo"]]})


def test_config_without_new_fields_still_loads() -> None:
    """A version 0.2 file, without ignore_phrases, synonyms or record_types, loads."""
    config = parse_config(
        {"defaults": DEFAULTS, "searches": [{"id": "s", "name": "S", "include": ["acueducto*"], "exclude": []}]}
    )
    search = config.searches[0]
    assert search.ignore_phrases == () and search.synonym_terms == () and search.use_synonyms
    assert config.synonyms == ()
    assert config.record_types == {"information_request": (), "undetermined": ()}


def test_use_synonyms_must_be_boolean() -> None:
    with pytest.raises(ConfigError):
        parse_config(
            {"defaults": DEFAULTS, "searches": [{"id": "s", "name": "S", "include": ["a"], "use_synonyms": "no"}]}
        )


def test_adding_a_search_in_config_changes_results_without_code() -> None:
    """SPEC §10: a new block in searches.yml changes the results."""
    base = {
        "defaults": DEFAULTS,
        "searches": [{"id": "water_supply", "name": "Agua", "include": ["acueducto*"]}],
    }
    title = "Monitoreo de calidad del aire"
    assert match_process(parse_config(base).searches, title, None) == []
    extended = {
        **base,
        "searches": base["searches"] + [{"id": "air", "name": "Aire", "include": ["calidad del aire"]}],
    }
    assert [m.search_id for m in match_process(parse_config(extended).searches, title, None)] == ["air"]


def test_adding_a_synonym_widens_results_without_code() -> None:
    """SPEC §10: a new synonym group in searches.yml widens the results."""
    base = {"defaults": DEFAULTS, "searches": [{"id": "s", "name": "S", "include": ["deslizamientos"]}]}
    title = "Obras por remoción en masa"
    assert match_process(parse_config(base).searches, title, None) == []
    with_synonyms = {**base, "synonyms": [["remocion en masa", "deslizamiento*"]]}
    matches = match_process(parse_config(with_synonyms).searches, title, None)
    assert [m.labels for m in matches] == [["remocion en masa (sinónimo de deslizamientos)"]]


def test_ignore_phrase_neither_adds_nor_removes() -> None:
    """SPEC §10: an ignore phrase does not make a process enter, nor leave if
    there is another match."""
    raw = {"id": "s", "name": "S", "include": ["hidraulic*"], "ignore_phrases": ["bomba hidraulic*"]}
    searches = parse_config({"defaults": DEFAULTS, "searches": [raw]}).searches
    assert match_process(searches, "Compra de bomba hidráulica", None) == []
    assert [m.search_id for m in match_process(searches, "Compra de bomba hidráulica", "Estudio hidráulico")] == ["s"]


def test_quick_filters_keep_exact_semantics() -> None:
    """Masking first and searching after, also for a term that ends in a
    non-word character, where the mask itself creates the word boundary."""
    raw = {"id": "s", "name": "S", "include": ["ab-"], "ignore_phrases": ["cd ef"]}
    searches = parse_config({"defaults": DEFAULTS, "searches": [raw]}).searches
    assert match_process(searches, "ab-cd", None) == []
    assert [m.labels for m in match_process(searches, "ab-cd ef", None)] == [["ab-"]]


def _free_text_cases() -> dict[str, Any]:
    import json

    from conftest import FIXTURES_DIR

    return json.loads((FIXTURES_DIR / "free_text_cases.json").read_text(encoding="utf-8"))


def test_shared_free_text_cases() -> None:
    """SPEC §6 free text; the same file runs in Node against site/matching.js."""
    from secop.matching import match_free_text, parse_free_text

    cases = _free_text_cases()
    fields = {
        p["id"]: [normalize_text(p[k]) for k in ("title", "description", "entity", "reference")]
        for p in cases["processes"]
    }
    failures = []
    for case in cases["cases"]:
        tokens = parse_free_text(case["query"], cases["synonyms"], case.get("use_synonyms", True))
        got = [pid for pid, f in fields.items() if match_free_text(tokens, f)]
        added = {t.text: list(t.added) for t in tokens}
        if got != case["expected"] or added != case["added"]:
            failures.append((case["name"], got, added))
    assert not failures


def test_shared_exclude_cases() -> None:
    """SPEC §6 "Excluir palabras": title and description only, no synonyms.
    The same file runs in Node against site/matching.js."""
    from secop.matching import match_exclude, match_free_text, parse_exclude_text, parse_free_text

    cases = _free_text_cases()
    assert len(cases["exclude_cases"]) >= 10
    failures = []
    for case in cases["exclude_cases"]:
        tokens = parse_free_text(case.get("query", ""), cases["synonyms"], case.get("use_synonyms", True))
        excluded = parse_exclude_text(case["exclude"])
        got = []
        for process in cases["processes"]:
            fields = [normalize_text(process[k]) for k in ("title", "description", "entity", "reference")]
            if match_free_text(tokens, fields) and not match_exclude(excluded, fields[:2]):
                got.append(process["id"])
        if got != case["expected"]:
            failures.append((case["name"], got))
    assert not failures


def test_exclude_variants_give_the_same_tokens() -> None:
    from secop.matching import parse_exclude_text

    variants = ["construccion", "construcción", "CONSTRUCCIÓN", "construcción"]
    assert {tuple((t.text, t.pattern.pattern) for t in parse_exclude_text(v)) for v in variants} == {
        (("construccion", parse_exclude_text("construccion")[0].pattern.pattern),)
    }
