"""Load ``config/searches.yml`` (SPEC section 4)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from secop.matching import Search


class ConfigError(ValueError):
    """The configuration file is missing fields or has invalid values."""


@dataclass(frozen=True)
class PipelineConfig:
    """Pipeline parameters and saved searches."""

    published_since: dt.date
    excluded_modalities: tuple[str, ...]
    searches: tuple[Search, ...]


def _as_tuple(value: Any, field_name: str, search_id: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ConfigError(f"Search {search_id!r}: '{field_name}' must be a list.")
    return tuple(str(item) for item in value)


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

    raw_searches = data.get("searches") or []
    if not raw_searches:
        raise ConfigError("'searches' must contain at least one search.")
    searches: list[Search] = []
    for raw in raw_searches:
        search_id = str(raw.get("id", ""))
        try:
            searches.append(
                Search(
                    id=search_id,
                    name=str(raw.get("name", search_id)),
                    include=_as_tuple(raw.get("include"), "include", search_id),
                    exclude=_as_tuple(raw.get("exclude"), "exclude", search_id),
                    unspsc_prefixes=_as_tuple(
                        raw.get("unspsc_prefixes"), "unspsc_prefixes", search_id
                    ),
                )
            )
        except ValueError as error:
            raise ConfigError(str(error)) from error
    ids = [s.id for s in searches]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    if duplicated:
        raise ConfigError(f"Duplicated search ids: {duplicated}")
    return PipelineConfig(published_since, excluded, tuple(searches))


def load_config(path: Path) -> PipelineConfig:
    """Read and validate a ``searches.yml`` file."""
    with Path(path).open(encoding="utf-8") as handle:
        return parse_config(yaml.safe_load(handle))
