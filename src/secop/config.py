"""Load ``config/searches.yml`` (SPEC section 4).

``ignore_phrases``, ``synonyms``, ``use_synonyms`` and ``defaults.record_types``
are optional, so a version 0.2 file still loads. Synonyms are expanded here,
once, when the configuration is read.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from secop.matching import Search, SynonymError, make_search, validate_synonym_groups

# Record types configured by modality lists (SPEC section 5). "tender" is
# everything else and is not configured.
RECORD_TYPE_KEYS = ("information_request", "undetermined")


class ConfigError(ValueError):
    """The configuration file is missing fields or has invalid values."""


@dataclass(frozen=True)
class PipelineConfig:
    """Pipeline parameters and saved searches."""

    published_since: dt.date
    excluded_modalities: tuple[str, ...]
    searches: tuple[Search, ...]
    record_types: dict[str, tuple[str, ...]] = field(default_factory=dict)
    synonyms: tuple[tuple[str, ...], ...] = ()


def _as_tuple(value: Any, field_name: str, owner: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ConfigError(f"{owner}: '{field_name}' must be a list.")
    return tuple(str(item) for item in value)


def _parse_record_types(raw: Any) -> dict[str, tuple[str, ...]]:
    if raw is None:
        return {key: () for key in RECORD_TYPE_KEYS}
    if not isinstance(raw, dict):
        raise ConfigError("'defaults.record_types' must be a mapping.")
    unknown = sorted(set(raw) - set(RECORD_TYPE_KEYS))
    if unknown:
        raise ConfigError(
            f"'defaults.record_types' has unknown keys {unknown}; allowed: {list(RECORD_TYPE_KEYS)}"
        )
    record_types = {
        key: _as_tuple(raw.get(key), key, "'defaults.record_types'") for key in RECORD_TYPE_KEYS
    }
    seen: dict[str, str] = {}
    for key, modalities in record_types.items():
        for modality in modalities:
            if modality in seen and seen[modality] != key:
                raise ConfigError(
                    f"Modality {modality!r} is in record types {seen[modality]!r} and {key!r}."
                )
            seen[modality] = key
    return record_types


def _parse_synonyms(raw: Any) -> tuple[tuple[str, ...], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ConfigError("'synonyms' must be a list of groups.")
    groups = []
    for group in raw:
        if not isinstance(group, list) or len(group) < 2:
            raise ConfigError(f"Each synonym group must be a list of two or more terms: {group!r}")
        groups.append(tuple(str(term) for term in group))
    try:
        validate_synonym_groups(groups)
    except ValueError as error:
        raise ConfigError(str(error)) from error
    return tuple(groups)


def parse_config(data: dict[str, Any]) -> PipelineConfig:
    """Build a :class:`PipelineConfig` from the parsed YAML mapping."""
    if not isinstance(data, dict):
        raise ConfigError("The configuration must be a mapping.")
    defaults = data.get("defaults") or {}
    published_since = defaults.get("published_since")
    if isinstance(published_since, str):
        published_since = dt.date.fromisoformat(published_since)
    if not isinstance(published_since, dt.date):
        raise ConfigError("'defaults.published_since' must be a date (YYYY-MM-DD).")
    excluded = tuple(str(m) for m in defaults.get("excluded_modalities") or [])
    record_types = _parse_record_types(defaults.get("record_types"))
    synonyms = _parse_synonyms(data.get("synonyms"))

    raw_searches = data.get("searches") or []
    if not raw_searches:
        raise ConfigError("'searches' must contain at least one search.")
    searches: list[Search] = []
    for raw in raw_searches:
        search_id = str(raw.get("id", ""))
        owner = f"Search {search_id!r}"
        use_synonyms = raw.get("use_synonyms", True)
        if not isinstance(use_synonyms, bool):
            raise ConfigError(f"{owner}: 'use_synonyms' must be true or false.")
        try:
            searches.append(
                make_search(
                    id=search_id,
                    name=str(raw.get("name", search_id)),
                    include=_as_tuple(raw.get("include"), "include", owner),
                    exclude=_as_tuple(raw.get("exclude"), "exclude", owner),
                    unspsc_prefixes=_as_tuple(
                        raw.get("unspsc_prefixes"), "unspsc_prefixes", owner
                    ),
                    ignore_phrases=_as_tuple(raw.get("ignore_phrases"), "ignore_phrases", owner),
                    use_synonyms=use_synonyms,
                    synonyms=synonyms,
                )
            )
        except SynonymError as error:
            raise ConfigError(f"{owner}: {error}") from error
        except ValueError as error:
            raise ConfigError(str(error)) from error
    ids = [s.id for s in searches]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    if duplicated:
        raise ConfigError(f"Duplicated search ids: {duplicated}")
    return PipelineConfig(published_since, excluded, tuple(searches), record_types, synonyms)


def load_config(path: Path) -> PipelineConfig:
    """Read and validate a ``searches.yml`` file."""
    with Path(path).open(encoding="utf-8") as handle:
        return parse_config(yaml.safe_load(handle))
