"""End-to-end pipeline on fixture rows, with a fake client (no network)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from conftest import COLUMNS_PATH, FIXTURE_NOW, REAL_CONFIG_PATH, REPO_ROOT
from secop.client import SocrataError
from secop.config import load_config
from secop.export import OUTPUT_COLUMNS, load_columns
from secop.matching import normalize_text
from secop.pipeline import run_build

OUTPUT_FILES = ("processes.json", "processes.csv", "processes.xlsx", "config.json", "status.json")


class FakeClient:
    """Serves fixture rows as pages; can fail mid-download or report a wrong count.

    ``support`` maps a support dataset id (contracts, documents) to its saved
    rows; ``failing`` lists support datasets that raise like a failed API.
    """

    def __init__(
        self,
        rows: list[dict[str, Any]],
        count: int | None = None,
        fail_on_page: int | None = None,
        support: dict[str, list[dict[str, Any]]] | None = None,
        failing: tuple[str, ...] = (),
    ) -> None:
        self.rows = rows
        self.count = len(rows) if count is None else count
        self.fail_on_page = fail_on_page
        self.support = support or {}
        self.failing = set(failing)
        self.support_queries: list[tuple[str, list[str]]] = []
        self.last_modified = "Mon, 21 Dec 2026 08:37:36 GMT"
        self.where: str | None = None

    def count_rows(self, where: str) -> int:
        self.where = where
        return self.count

    def iter_pages(self, where: str, page_size: int, cache_dir: Path | None = None, columns=None):
        for number, start in enumerate(range(0, len(self.rows), page_size)):
            if number == self.fail_on_page:
                raise SocrataError("simulated download failure")
            yield self.rows[start : start + page_size]

    def for_dataset(self, dataset_id: str) -> FakeSupportClient:
        return FakeSupportClient(self, dataset_id)


class FakeSupportClient:
    """Answers ``<field> in ('id1', ...)`` queries from the saved support rows."""

    def __init__(self, parent: FakeClient, dataset_id: str) -> None:
        self.parent = parent
        self.dataset_id = dataset_id

    def iter_pages(self, where: str, columns, page_size: int, cache_dir: Path | None = None):
        if self.dataset_id in self.parent.failing:
            raise SocrataError(f"simulated failure of {self.dataset_id}")
        field, _, values = where.partition(" in ")
        ids = re.findall(r"'((?:[^']|'')*)'", values)
        self.parent.support_queries.append((self.dataset_id, ids))
        rows = [
            {k: v for k, v in row.items() if k in columns}
            for row in self.parent.support.get(self.dataset_id, [])
            if row.get(field.strip()) in ids
        ]
        if rows:
            yield rows


def build(tmp_path: Path, config, rows, **client_kwargs) -> dict[str, Any]:
    client = FakeClient(rows, **client_kwargs)
    summary = run_build(config, tmp_path, client, FIXTURE_NOW, load_columns(COLUMNS_PATH), page_size=20)
    return summary.status


def with_recent_jack_rows(rows: list[dict[str, Any]], fixture_groups) -> list[dict[str, Any]]:
    """Fixture rows plus the "gato hidráulico" rows re-dated to 2026, so they
    fall inside published_since (the originals are from 2017-2019)."""
    jack_ids = {r["id_del_proceso"] for r in fixture_groups["text_gato_hidraulico"]}
    result = []
    for row in rows:
        if row["id_del_proceso"] in jack_ids:
            row = {**row, "fecha_de_publicacion_del": "2026-06-01T10:00:00.000"}
        result.append(row)
    return result


def read_processes(tmp_path: Path) -> list[dict[str, Any]]:
    return json.loads((tmp_path / "processes.json").read_text(encoding="utf-8"))["processes"]


def test_build_writes_json_with_spec_columns(tmp_path, config, fixture_rows) -> None:
    status = build(tmp_path, config, fixture_rows)
    payload = json.loads((tmp_path / "processes.json").read_text(encoding="utf-8"))
    assert payload["source"]["license"] == "CC BY-SA 4.0"
    assert "Colombia Compra Eficiente" in payload["source"]["name"]
    config_json = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert config_json["source"] == payload["source"]
    assert config_json["source"]["source_last_modified"] == "Mon, 21 Dec 2026 08:37:36 GMT"
    assert payload["columns"] == list(OUTPUT_COLUMNS)
    assert all(list(p) == list(OUTPUT_COLUMNS) for p in payload["processes"])
    saved_status = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert saved_status["rows_received"] == len(fixture_rows) == status["rows_expected"]
    assert saved_status["output_processes"] == len(payload["processes"])
    assert set(saved_status["searches"]) == {"hydrology", "flood_risk", "water_supply"}
    for name in OUTPUT_FILES:
        assert (tmp_path / name).stat().st_size > 0
    assert saved_status["processes_csv_bytes"] == (tmp_path / "processes.csv").stat().st_size
    assert saved_status["processes_xlsx_bytes"] == (tmp_path / "processes.xlsx").stat().st_size


def test_status_counts_record_types_modality_and_links(tmp_path, config, fixture_rows) -> None:
    status = build(tmp_path, config, fixture_rows)
    processes = read_processes(tmp_path)
    types = status["record_type_output"]
    assert sum(types.values()) == len(processes)
    assert types["information_request"] > 0 and types["undetermined"] > 0 and types["tender"] > 0
    assert status["without_modality_output"] == sum(p["modality"] == "Sin modalidad informada" for p in processes)
    assert status["without_modality_output"] > 0
    assert status["without_url_output"] == sum(not p["url"] for p in processes)
    assert 0 < status["current_without_url"] <= status["set_a_current"]
    assert sum(status["record_type_current"].values()) == status["set_a_current"]
    for process in processes:
        if process["modality"] == "Sin modalidad informada":
            assert process["record_type"] == "undetermined"


def test_status_reports_term_and_phrase_effects(tmp_path, config, fixture_rows, fixture_groups) -> None:
    status = build(tmp_path, config, with_recent_jack_rows(fixture_rows, fixture_groups))
    terms = status["search_terms"]["hydrology"]
    assert [t["term"] for t in terms["terms"]][:2] == ["hidrolog*", "hidraulic*"]
    assert all(t["only_match"] <= t["processes"] for t in terms["terms"])
    assert sum(t["processes"] for t in terms["terms"]) >= status["searches"]["hydrology"]["total"]
    assert [p["phrase"] for p in terms["ignore_phrases"]] == ["gato hidraulic*"]
    # Fixture group text_gato_hidraulico: "gato hidráulico" as the only hit.
    assert terms["ignore_phrases"][0]["processes_removed"] == 3
    assert terms["ignore_phrases_combination_removed"] == 0
    water = status["search_terms"]["water_supply"]["terms"]
    assert {"term": "sistema de abastecimiento de agua", "source": "acueducto*"} in [
        {"term": t["term"], "source": t["source"]} for t in water
    ]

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
    before = {name: (tmp_path / name).read_bytes() for name in OUTPUT_FILES}
    with pytest.raises(SocrataError):
        build(tmp_path, config, fixture_rows, fail_on_page=2)
    with pytest.raises(SocrataError, match="Expected"):
        build(tmp_path, config, fixture_rows, count=len(fixture_rows) * 2)
    after = {name: (tmp_path / name).read_bytes() for name in OUTPUT_FILES}
    assert before == after
    assert not list(tmp_path.glob("*.tmp"))


def test_failure_while_building_files_keeps_previous_output(tmp_path, config, fixture_rows, monkeypatch) -> None:
    """The four files are written only if everything before them succeeded."""
    from secop import export

    build(tmp_path, config, fixture_rows)
    before = {name: (tmp_path / name).read_bytes() for name in OUTPUT_FILES}

    def broken_xlsx(*args, **kwargs):
        raise RuntimeError("simulated Excel failure")

    monkeypatch.setattr(export, "build_xlsx", broken_xlsx)
    with pytest.raises(RuntimeError):
        build(tmp_path, config, fixture_rows)
    assert before == {name: (tmp_path / name).read_bytes() for name in OUTPUT_FILES}
    assert not list(tmp_path.glob("*.tmp"))


def test_report_lists_samples_with_matched_terms(tmp_path, config, fixture_rows) -> None:
    from secop.report import build_report

    build(tmp_path, config, fixture_rows)
    report = build_report(tmp_path, config, sample_size=3, seed=1, columns=load_columns(COLUMNS_PATH))
    assert "Filas esperadas (count)" in report
    assert "#### `hydrology`" in report and "#### `flood_risk`" in report
    assert "| CMA-007-2026 |" in report or "hidraulic*" in report
    assert "| 1 | Marca | (usuario) |" in report
    assert "`gato hidraulic*`" in report and "processes.xlsx" in report


def test_report_compares_two_configurations_on_same_rows(tmp_path, config, fixture_rows, fixture_groups) -> None:
    """Task 3, section 3: same rows and same now, only the searches change."""
    from secop.config import parse_config
    from secop.report import build_report, compare_outputs

    old_config = parse_config(
        {
            "defaults": {"published_since": "2025-01-01", "excluded_modalities": list(config.excluded_modalities)},
            "searches": [
                {"id": "hydrology", "name": "Hidrología", "include": ["hidrolog*", "hidraulic*"], "exclude": ["hidrocarburo*"]},
                {"id": "flood_risk", "name": "Inundaciones", "include": ["inundacion*"]},
            ],
        }
    )
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    rows = with_recent_jack_rows(fixture_rows, fixture_groups)
    build(old_dir, old_config, rows)
    build(new_dir, config, rows)
    comparisons = {c.search_id: c for c in compare_outputs(new_dir, config, old_dir, old_config, sample_size=15, seed=1)}
    assert set(comparisons) == {"hydrology", "flood_risk", "water_supply"}
    hydrology = comparisons["hydrology"]
    # "gato hidráulico" processes leave because of the new ignore phrase.
    assert hydrology.left_count >= 1
    assert any("gato hidraulic*" in p["reason"] for p in hydrology.left)
    assert comparisons["water_supply"].left_count == 0
    assert comparisons["water_supply"].entered_count == comparisons["water_supply"].after["total"]
    for c in comparisons.values():
        assert len(c.entered) == min(15, c.entered_count)
        assert c.after["total"] - c.before["total"] == c.entered_count - c.left_count
    report = build_report(new_dir, config, compare_dir=old_dir, compare_config=old_config, seed=1)
    assert "## Comparación con" in report and "| Referencia | Entidad | Título | Término |" in report
    # Fixed seed: same report twice.
    assert report == build_report(new_dir, config, compare_dir=old_dir, compare_config=old_config, seed=1)


def _real_config_words() -> set[str]:
    """Terms, phrases, synonyms and modality names of the real searches.yml."""
    real = load_config(REAL_CONFIG_PATH)
    words = {
        term
        for search in real.searches
        for term in search.include + search.exclude + search.ignore_phrases
    }
    words.update(member for group in real.synonyms for member in group)
    words.update(real.excluded_modalities)
    words.update(m for modalities in real.record_types.values() for m in modalities)
    words.update(real.document_priority)
    return {normalize_text(w).rstrip("*").strip() for w in words}


def test_no_thematic_terms_or_modalities_in_source_code(config) -> None:
    """SPEC §10: no search terms, synonyms, modality names or document
    phrases in src/ nor in site/*.js (task 4, B1)."""
    stems = _real_config_words() | {
        normalize_text(t).rstrip("*") for s in config.searches for t in s.include + s.exclude
    }
    offenders = []
    paths = list((REPO_ROOT / "src").rglob("*.py")) + list((REPO_ROOT / "site").glob("*.js"))
    assert any(p.name == "app.js" for p in paths)
    for path in paths:
        text = normalize_text(path.read_text(encoding="utf-8"))
        for stem in stems:
            if re.search(rf"(?<![0-9a-z]){re.escape(stem)}", text):
                offenders.append((path.name, stem))
    assert not offenders
