"""End-to-end pipeline on fixture rows, with a fake client (no network)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from conftest import FIXTURE_NOW, REPO_ROOT
from secop.client import SocrataError
from secop.export import OUTPUT_COLUMNS
from secop.matching import normalize_text
from secop.pipeline import run_build


class FakeClient:
    """Serves fixture rows as pages; can fail mid-download or report a wrong count."""

    def __init__(self, rows: list[dict[str, Any]], count: int | None = None, fail_on_page: int | None = None) -> None:
        self.rows = rows
        self.count = len(rows) if count is None else count
        self.fail_on_page = fail_on_page
        self.last_modified = "Mon, 21 Dec 2026 08:37:36 GMT"
        self.where: str | None = None

    def count_rows(self, where: str) -> int:
        self.where = where
        return self.count

    def iter_pages(self, where: str, page_size: int, cache_dir: Path | None = None):
        for number, start in enumerate(range(0, len(self.rows), page_size)):
            if number == self.fail_on_page:
                raise SocrataError("simulated download failure")
            yield self.rows[start : start + page_size]


def build(tmp_path: Path, config, rows, **client_kwargs) -> dict[str, Any]:
    client = FakeClient(rows, **client_kwargs)
    summary = run_build(config, tmp_path, client, FIXTURE_NOW, page_size=20)
    return summary.status


def read_processes(tmp_path: Path) -> list[dict[str, Any]]:
    return json.loads((tmp_path / "processes.json").read_text(encoding="utf-8"))["processes"]


def test_build_writes_json_with_spec_columns(tmp_path, config, fixture_rows) -> None:
    status = build(tmp_path, config, fixture_rows)
    payload = json.loads((tmp_path / "processes.json").read_text(encoding="utf-8"))
    assert payload["source"]["license"] == "CC BY-SA 4.0"
    assert "Colombia Compra Eficiente" in payload["source"]["name"]
    assert payload["columns"] == list(OUTPUT_COLUMNS)
    assert all(list(p) == list(OUTPUT_COLUMNS) for p in payload["processes"])
    saved_status = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert saved_status["rows_received"] == len(fixture_rows) == status["rows_expected"]
    assert saved_status["output_processes"] == len(payload["processes"])
    assert set(saved_status["searches"]) == {"hydrology", "flood_risk", "water_supply"}


def test_one_row_per_process_and_reference_cases(tmp_path, config, fixture_rows) -> None:
    build(tmp_path, config, fixture_rows)
    processes = read_processes(tmp_path)
    ids = [p["process_id"] for p in processes]
    assert len(ids) == len(set(ids))
    by_id = {p["process_id"]: p for p in processes}

    cma = by_id["CO1.BDOS.11279010"]
    assert (cma["reference"], cma["phase"], cma["deadline_status"]) == ("CMA-007-2026", "Presentación de oferta", "open")
    assert cma["published_at"] == "2026-12-16T17:46:03-05:00"
    assert cma["deadline_at"] == "2026-12-30T09:00:00-05:00"
    assert cma["matched_searches"] == ["hydrology"]

    car = by_id["CO1.BDOS.11231610"]
    assert (car["reference"], car["status"], car["deadline_status"]) == ("CAR-CM-012-2026", "Evaluación", "closed")
    assert car["matched_searches"] == ["flood_risk"]


def test_output_is_union_of_current_and_matched(tmp_path, config, fixture_rows) -> None:
    status = build(tmp_path, config, fixture_rows)
    processes = read_processes(tmp_path)
    for process in processes:
        matched_since = bool(process["matched_searches"]) and (process["published_at"] or "") >= "2025-01-01"
        assert process["deadline_status"] in {"open", "no_deadline"} or matched_since
    statuses = [p["deadline_status"] for p in processes]
    # Open first, then no_deadline, then closed.
    assert statuses == sorted(statuses, key=["open", "no_deadline", "closed"].index)
    open_deadlines = [p["deadline_at"] for p in processes if p["deadline_status"] == "open"]
    assert open_deadlines == sorted(open_deadlines)
    assert status["deadline_status_output"]["no_deadline"] >= 6


def test_no_open_process_is_cancelled_draft_or_past(tmp_path, config, fixture_rows) -> None:
    build(tmp_path, config, fixture_rows)
    for process in read_processes(tmp_path):
        if process["deadline_status"] == "open":
            assert process["status"] == "Publicado"
            assert process["deadline_at"] > "2026-12-22T06:00:00-05:00"


def test_failed_download_keeps_previous_output(tmp_path, config, fixture_rows) -> None:
    """SPEC §10: a failed download does not replace the published data."""
    build(tmp_path, config, fixture_rows)
    before = {name: (tmp_path / name).read_bytes() for name in ("processes.json", "status.json")}
    with pytest.raises(SocrataError):
        build(tmp_path, config, fixture_rows, fail_on_page=2)
    with pytest.raises(SocrataError, match="Expected"):
        build(tmp_path, config, fixture_rows, count=len(fixture_rows) * 2)
    after = {name: (tmp_path / name).read_bytes() for name in ("processes.json", "status.json")}
    assert before == after
    assert not list(tmp_path.glob("*.tmp"))


def test_report_lists_samples_with_matched_terms(tmp_path, config, fixture_rows) -> None:
    from secop.report import build_report

    build(tmp_path, config, fixture_rows)
    report = build_report(tmp_path, config, sample_size=3, seed=1)
    assert "Filas esperadas (count)" in report
    assert "#### `hydrology`" in report and "#### `flood_risk`" in report
    assert "| CMA-007-2026 |" in report or "hidraulic*" in report


def test_no_thematic_terms_in_source_code(config) -> None:
    """SPEC §10: no search terms in src/ (site/*.js is checked from task 4 on)."""
    stems = {
        normalize_text(term).rstrip("*")
        for search in config.searches
        for term in search.include + search.exclude
    }
    offenders = []
    for path in (REPO_ROOT / "src").rglob("*.py"):
        text = normalize_text(path.read_text(encoding="utf-8"))
        for stem in stems:
            if re.search(rf"(?<![0-9a-z]){re.escape(stem)}", text):
                offenders.append((path.name, stem))
    assert not offenders
