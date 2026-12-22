"""Shared fixtures. Tests never touch the network: rows come from tests/fixtures."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest

from secop.config import PipelineConfig, load_config
from secop.export import ColumnsSpec, load_columns

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
# The real configuration is only checked for validity (test_config.py).
REAL_CONFIG_PATH = REPO_ROOT / "config" / "searches.yml"
# Tests use their own searches, so changing real terms never breaks them.
TEST_CONFIG_PATH = FIXTURES_DIR / "searches_test.yml"
COLUMNS_PATH = REPO_ROOT / "config" / "columns.json"

# The fixture rows were downloaded with this "now" (Colombia time).
FIXTURE_NOW = dt.datetime(2026, 12, 22, 6, 0, 0)


def load_fixture_groups() -> dict[str, list[dict[str, Any]]]:
    payload = json.loads((FIXTURES_DIR / "secop_rows.json").read_text(encoding="utf-8"))
    return payload["groups"]


def all_fixture_rows() -> list[dict[str, Any]]:
    """Every fixture row once (some rows appear in more than one group)."""
    seen: set[str] = set()
    rows = []
    for group in load_fixture_groups().values():
        for row in group:
            if row["id_del_proceso"] not in seen:
                seen.add(row["id_del_proceso"])
                rows.append(row)
    return rows


@pytest.fixture(scope="session")
def fixture_groups() -> dict[str, list[dict[str, Any]]]:
    return load_fixture_groups()


@pytest.fixture(scope="session")
def fixture_rows() -> list[dict[str, Any]]:
    return all_fixture_rows()


@pytest.fixture(scope="session")
def config() -> PipelineConfig:
    return load_config(TEST_CONFIG_PATH)


@pytest.fixture(scope="session")
def columns() -> ColumnsSpec:
    return load_columns(COLUMNS_PATH)


@pytest.fixture(scope="session")
def matching_cases() -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / "matching_cases.json").read_text(encoding="utf-8"))
