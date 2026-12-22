"""The real configuration files load and are valid. Nothing here depends on
which terms, phrases or synonyms they contain."""

from __future__ import annotations

from conftest import COLUMNS_PATH, REAL_CONFIG_PATH
from secop.config import load_config
from secop.export import OUTPUT_COLUMNS, load_columns


def test_real_searches_yml_loads_and_is_valid() -> None:
    config = load_config(REAL_CONFIG_PATH)
    assert config.searches
    assert len({s.id for s in config.searches}) == len(config.searches)
    assert all(s.name for s in config.searches)


def test_baseline_searches_v02_still_loads() -> None:
    """The v0.2 copy (task 3, section 3) has none of the new fields and must load."""
    config = load_config(REAL_CONFIG_PATH.parent / "baselines" / "searches-v0.2.yml")
    assert config.searches and config.synonyms == ()


def test_columns_json_is_valid() -> None:
    columns = load_columns(COLUMNS_PATH)
    fields = [c["field"] for c in columns.columns]
    assert "process_id" in fields and "url" in fields
    assert set(fields) <= set(OUTPUT_COLUMNS)
    assert [c["header"] for c in columns.user_columns] == ["Marca", "Prioridad", "Notas"]


def test_baseline_searches_v03_still_loads_without_document_fields() -> None:
    """Task 4: document_datasets and document_priority are optional."""
    config = load_config(REAL_CONFIG_PATH.parent / "baselines" / "searches-v0.3.yml")
    assert config.searches and config.synonyms
    assert config.document_datasets == () and config.document_priority == ()


def test_real_config_names_fit_the_columns() -> None:
    """Each search becomes an Excel column; its name cannot repeat a header."""
    config = load_config(REAL_CONFIG_PATH)
    bound = load_columns(COLUMNS_PATH).bind_searches([(s.id, s.name) for s in config.searches])
    headers = bound.excel_headers()
    assert len(headers) == len(set(headers))
    assert config.document_datasets and config.document_priority


def test_invalid_document_settings_are_config_errors() -> None:
    import pytest

    from secop.config import ConfigError, parse_config

    base = {"published_since": "2025-01-01"}
    searches = [{"id": "a", "name": "A", "include": ["abc"]}]
    with pytest.raises(ConfigError, match="dataset id"):
        parse_config({"defaults": {**base, "document_datasets": ["not a dataset"]}, "searches": searches})
    with pytest.raises(ConfigError, match="duplicated"):
        parse_config({"defaults": {**base, "document_datasets": ["dmgg-8hin", "dmgg-8hin"]}, "searches": searches})
    with pytest.raises(ConfigError, match="Empty phrase"):
        parse_config({"defaults": {**base, "document_priority": ["  "]}, "searches": searches})
    with pytest.raises(ConfigError, match="Duplicated search names"):
        parse_config({"defaults": base, "searches": searches + [{"id": "b", "name": "A", "include": ["x"]}]})
