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
