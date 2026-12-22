"""SPEC section 4 and section 10 criteria on matching."""

from __future__ import annotations

from typing import Any

import pytest

from secop.config import parse_config
from secop.matching import Search, compile_term, match_process, normalize_text


def _searches_from_cases(cases: dict[str, Any]) -> list[Search]:
    return [
        Search(
            id=s["id"],
            name=s["name"],
            include=tuple(s["include"]),
            exclude=tuple(s["exclude"]),
            unspsc_prefixes=tuple(s["unspsc_prefixes"]),
        )
        for s in cases["searches"]
    ]


def test_normalization_cases(matching_cases: dict[str, Any]) -> None:
    for case in matching_cases["normalization"]:
        assert normalize_text(case["input"]) == case["expected"], case


def test_shared_matching_cases(matching_cases: dict[str, Any]) -> None:
    searches = _searches_from_cases(matching_cases)
    failures = []
    for case in matching_cases["cases"]:
        matches = match_process(
            searches, case["title"], case["description"], case["unspsc_codes"]
        )
        got = {
            m.search_id: list(m.matched_terms) + list(m.matched_unspsc_prefixes) for m in matches
        }
        if got != case["expected"]:
            failures.append((case["name"], got, case["expected"]))
    assert not failures


def test_case_file_searches_equal_config(matching_cases: dict[str, Any], config) -> None:
    """The three example searches in the case file are the ones in searches.yml."""
    from_cases = {s.id: s for s in _searches_from_cases(matching_cases)}
    for search in config.searches:
        assert from_cases[search.id] == search


@pytest.mark.parametrize("variant", ["hidrologia", "HIDROLOGÍA", "Hidrología"])
def test_accent_and_case_variants_give_same_result(config, variant: str) -> None:
    """SPEC §10: "hidrologia", "HIDROLOGÍA" and "Hidrología" give the same result."""
    matches = match_process(config.searches, f"Estudio de {variant}", None)
    assert [m.search_id for m in matches] == ["hydrology"]


@pytest.mark.parametrize("variant", ["hidrologia", "HIDROLOGÍA", "Hidrología"])
def test_term_written_with_any_variant_matches(variant: str) -> None:
    pattern = compile_term(variant + "*")
    for text in ("hidrologia", "HIDROLOGÍA", "Hidrología"):
        assert pattern.search(normalize_text(text))


def test_empty_term_is_rejected() -> None:
    with pytest.raises(ValueError):
        compile_term(" * ")


def test_adding_a_search_in_config_changes_results_without_code() -> None:
    """SPEC §10: a new block in searches.yml changes the results."""
    base = {
        "defaults": {"published_since": "2025-01-01", "excluded_modalities": []},
        "searches": [{"id": "water_supply", "name": "Agua", "include": ["acueducto*"]}],
    }
    title = "Monitoreo de calidad del aire"
    assert match_process(parse_config(base).searches, title, None) == []
    extended = {
        **base,
        "searches": base["searches"] + [{"id": "air", "name": "Aire", "include": ["calidad del aire"]}],
    }
    assert [m.search_id for m in match_process(parse_config(extended).searches, title, None)] == ["air"]
