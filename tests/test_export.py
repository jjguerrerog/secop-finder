"""CSV and Excel files (SPEC section 7), opened after a full build on fixture rows.

Excel is read back with openpyxl (test-only dependency); CSV with the standard
library. A few synthetic rows are added to fixture rows to cover formula-like
titles and identifiers with leading zeros.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from conftest import COLUMNS_PATH, FIXTURE_NOW
from secop.export import format_csv_number, guard_csv_text, load_columns
from secop.pipeline import run_build
from test_pipeline import FakeClient

FORMULA_TITLE = '=HYPERLINK("https://example.com","clic")'
LEADING_ZERO_REFERENCE = "007-2026"
LEADING_ZERO_TAX_ID = "0890123456"
SYNTHETIC_ID = "CO1.BDOS.99999901"


def _synthetic_rows(fixture_groups) -> list[dict[str, Any]]:
    base = fixture_groups["open_published"][0]
    formula = {
        **base,
        "id_del_portafolio": SYNTHETIC_ID,
        "id_del_proceso": "CO1.REQ.99999901",
        "nombre_del_procedimiento": FORMULA_TITLE,
        "descripci_n_del_procedimiento": "+57 300 000 0000 @usuario",
        "referencia_del_proceso": LEADING_ZERO_REFERENCE,
        "nit_entidad": LEADING_ZERO_TAX_ID,
        "entidad": "-Entidad con guion",
    }
    return [formula]


@pytest.fixture(scope="module")
def built(tmp_path_factory, fixture_rows, fixture_groups, config) -> dict[str, Any]:
    out = tmp_path_factory.mktemp("export")
    rows = fixture_rows + _synthetic_rows(fixture_groups)
    columns = load_columns(COLUMNS_PATH).bind_searches([(s.id, s.name) for s in config.searches])
    run_build(config, out, FakeClient(rows), FIXTURE_NOW, columns, page_size=25)
    processes = json.loads((out / "processes.json").read_text(encoding="utf-8"))["processes"]
    raw_csv = (out / "processes.csv").read_bytes()
    csv_rows = list(csv.reader(io.StringIO(raw_csv.decode("utf-8-sig"), newline="")))
    workbook = openpyxl.load_workbook(out / "processes.xlsx")
    return {
        "dir": out,
        "columns": columns,
        "processes": processes,
        "raw_csv": raw_csv,
        "csv_header": csv_rows[0],
        "csv_rows": csv_rows[1:],
        "workbook": workbook,
        "sheet": workbook["Procesos"],
    }


def _excel_rows(sheet) -> list[list[Any]]:
    return [[cell for cell in row] for row in sheet.iter_rows(min_row=2)]


def _col(headers: list[str], name: str) -> int:
    return headers.index(name)


def _excel_headers(sheet) -> list[str]:
    return [c.value for c in sheet[1]]


def _json_datetime(value: str | None) -> dt.datetime | None:
    if value is None:
        return None
    assert value.endswith("-05:00")
    return dt.datetime.fromisoformat(value[:-6])


def test_same_rows_and_ids_in_json_csv_and_excel(built) -> None:
    ids_json = [p["process_id"] for p in built["processes"]]
    header_csv = built["csv_header"]
    ids_csv = [r[_col(header_csv, "Identificador")] for r in built["csv_rows"]]
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    ids_xlsx = [r[_col(headers, "Identificador")].value for r in _excel_rows(sheet)]
    assert len(ids_json) > 30
    assert ids_json == ids_csv == ids_xlsx
    assert SYNTHETIC_ID in ids_json


def test_headers_follow_columns_json(built) -> None:
    columns = built["columns"]
    assert _excel_headers(built["sheet"]) == columns.excel_headers()
    assert built["csv_header"] == columns.csv_headers()
    assert built["csv_header"][: len(columns.columns) - 1][:2] == ["Vigencia", "Cierre"]
    assert "Marca" not in built["csv_header"]
    link_index = built["csv_header"].index("Enlace")
    assert built["csv_header"][link_index + 1] == "URL"


def test_csv_headers_are_excel_headers_without_user_columns_plus_url(built) -> None:
    excel = _excel_headers(built["sheet"])[len(built["columns"].user_columns) :]
    link = excel.index("Enlace")
    assert built["csv_header"] == excel[: link + 1] + ["URL"] + excel[link + 1 :]
    assert built["csv_header"] != excel


def test_csv_is_utf8_with_bom_and_commas(built) -> None:
    assert built["raw_csv"].startswith(b"\xef\xbb\xbf")
    assert built["raw_csv"].decode("utf-8-sig").splitlines()[0].startswith("Vigencia,Cierre,")


def test_dates_and_values_have_real_types_without_shift(built) -> None:
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    header_csv = built["csv_header"]
    checked_dates = checked_numbers = 0
    for process, xrow, crow in zip(built["processes"], _excel_rows(sheet), built["csv_rows"]):
        for field, header in (("published_at", "Publicación"), ("deadline_at", "Cierre"), ("last_published_at", "Última publicación")):
            expected = _json_datetime(process[field])
            cell = xrow[_col(headers, header)]
            csv_value = crow[_col(header_csv, header)]
            if expected is None:
                assert cell.value is None and csv_value == ""
                continue
            assert isinstance(cell.value, dt.datetime), (field, cell.value)
            assert abs(cell.value - expected) < dt.timedelta(seconds=1), (field, cell.value, expected)
            assert cell.is_date
            assert csv_value == expected.strftime("%Y-%m-%d %H:%M:%S")
            checked_dates += 1
        for field, header in (("base_price", "Cuantía (COP)"), ("awarded_value", "Valor adjudicado (COP)")):
            cell = xrow[_col(headers, header)]
            csv_value = crow[_col(header_csv, header)]
            if process[field] is None:
                assert cell.value is None and csv_value == ""
                continue
            assert isinstance(cell.value, (int, float)) and cell.value == process[field]
            assert cell.data_type == "n"
            assert csv_value == format_csv_number(process[field])
            assert "," not in csv_value
            checked_numbers += 1
    assert checked_dates > 50 and checked_numbers > 20


def test_cma_dates_match_portal(built) -> None:
    """SPEC §10: same clock time as the source and the portal, no 5-hour shift."""
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    row = next(r for r in _excel_rows(sheet) if r[_col(headers, "Identificador")].value == "CO1.BDOS.11279010")
    assert row[_col(headers, "Publicación")].value == dt.datetime(2026, 12, 16, 17, 46, 3)
    assert row[_col(headers, "Cierre")].value == dt.datetime(2026, 12, 30, 9, 0, 0)
    assert row[_col(headers, "Vigencia")].value == "Vigente"


def test_identifiers_stay_text_with_leading_zeros(built) -> None:
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    header_csv = built["csv_header"]
    xrows = _excel_rows(sheet)
    for row in xrows:
        for header in ("NIT entidad", "Referencia", "Identificador"):
            cell = row[_col(headers, header)]
            if cell.value is not None:
                assert cell.data_type == "s", (header, cell.value)
    position = [p["process_id"] for p in built["processes"]].index(SYNTHETIC_ID)
    assert xrows[position][_col(headers, "Referencia")].value == LEADING_ZERO_REFERENCE
    assert xrows[position][_col(headers, "NIT entidad")].value == LEADING_ZERO_TAX_ID
    crow = built["csv_rows"][position]
    assert crow[_col(header_csv, "Referencia")] == LEADING_ZERO_REFERENCE
    assert crow[_col(header_csv, "NIT entidad")] == LEADING_ZERO_TAX_ID


def test_formula_like_texts_are_text(built) -> None:
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    header_csv = built["csv_header"]
    position = [p["process_id"] for p in built["processes"]].index(SYNTHETIC_ID)
    cell = _excel_rows(sheet)[position][_col(headers, "Título")]
    assert cell.value == FORMULA_TITLE and cell.data_type == "s"
    crow = built["csv_rows"][position]
    assert crow[_col(header_csv, "Título")] == "'" + FORMULA_TITLE
    assert crow[_col(header_csv, "Descripción")].startswith("'+57")
    assert crow[_col(header_csv, "Entidad")] == "'-Entidad con guion"
    # No formula anywhere in the data sheet.
    assert not any(c.data_type == "f" for row in sheet.iter_rows() for c in row)


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
def test_csv_guard_for_each_prefix(prefix: str) -> None:
    assert guard_csv_text(prefix + "x") == "'" + prefix + "x"
    assert guard_csv_text("x" + prefix) == "x" + prefix


def test_csv_numbers_without_exponent_or_separator() -> None:
    assert format_csv_number(150000000) == "150000000"
    assert format_csv_number(1.5e16) == "15000000000000000"
    assert format_csv_number(1234.5) == "1234.5"
    assert format_csv_number(-20.0) == "-20"


def test_dropdowns_in_mark_and_priority_on_every_data_row(built) -> None:
    sheet = built["sheet"]
    last_row = len(built["processes"]) + 1
    validations = {str(v.sqref): v for v in sheet.data_validations.dataValidation}
    mark = validations[f"A2:A{last_row}"]
    priority = validations[f"B2:B{last_row}"]
    assert mark.type == priority.type == "list"
    assert mark.formula1 == '"Me interesa,En revisión,Descartado,Presentado"'
    assert priority.formula1 == '"Alta,Media,Baja"'
    assert len(validations) == 2


def test_frozen_header_autofilter_and_info_sheet(built) -> None:
    workbook = built["workbook"]
    sheet = built["sheet"]
    assert workbook.sheetnames == ["Procesos", "Información"]
    assert sheet.freeze_panes == "A2"
    last_col = openpyxl.utils.get_column_letter(len(_excel_headers(sheet)))
    assert sheet.auto_filter.ref == f"A1:{last_col}{len(built['processes']) + 1}"
    info = {row[0].value: row[1] for row in workbook["Información"].iter_rows(min_row=3) if row[0].value}
    assert "Colombia Compra Eficiente" in info["Fuente"].value
    assert info["Licencia"].value == "CC BY-SA 4.0"
    assert info["Licencia"].hyperlink.target.startswith("https://creativecommons.org/")
    assert info["Fecha de actualización"].value == FIXTURE_NOW
    assert "base completa" in info["Filtros aplicados"].value
    assert "fecha de actualización" in info["Aclaración"].value
    assert info["Procesos"].value == len(built["processes"])


def test_link_column_has_hyperlink_or_no_public_link(built) -> None:
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    header_csv = built["csv_header"]
    with_url = without_url = 0
    for process, xrow, crow in zip(built["processes"], _excel_rows(sheet), built["csv_rows"]):
        cell = xrow[_col(headers, "Enlace")]
        if process["url"]:
            assert cell.value == "Disponible"
            assert cell.hyperlink is not None and cell.hyperlink.target == process["url"]
            assert crow[_col(header_csv, "URL")] == process["url"]
            with_url += 1
        else:
            assert cell.value == "Sin enlace público"
            assert cell.hyperlink is None
            assert crow[_col(header_csv, "URL")] == ""
            without_url += 1
        assert crow[_col(header_csv, "Enlace")] == cell.value
    assert with_url > 10 and without_url > 0


def test_internal_values_shown_in_spanish(built) -> None:
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    rows = _excel_rows(sheet)
    assert {r[_col(headers, "Vigencia")].value for r in rows} <= {"Vigente", "Sin fecha de cierre", "Cerrado"}
    assert {r[_col(headers, "Tipo de registro")].value for r in rows} == {
        "Convocatoria",
        "Solicitud de información",
        "Sin determinar",
    }
    assert "Búsquedas guardadas" not in headers
    modalities = {r[_col(headers, "Modalidad")].value for r in rows}
    assert "Sin modalidad informada" in modalities and None not in modalities


def test_titles_without_phase_suffix(built, fixture_rows) -> None:
    suffix = "(Presentación de oferta)"
    assert sum((r.get("nombre_del_procedimiento") or "").endswith(suffix) for r in fixture_rows) >= 3
    titles = [p["title"] or "" for p in built["processes"]]
    assert not any(t.endswith(suffix) for t in titles)


def test_one_column_per_search_after_record_type(built, config) -> None:
    """SPEC §7: one "Sí"/empty column per saved search, in searches.yml order,
    right after "Tipo de registro"."""
    sheet = built["sheet"]
    headers = _excel_headers(sheet)
    names = [s.name for s in config.searches]
    start = headers.index("Tipo de registro") + 1
    assert headers[start : start + len(names)] == names
    csv_start = built["csv_header"].index("Tipo de registro") + 1
    assert built["csv_header"][csv_start : csv_start + len(names)] == names
    rows = _excel_rows(sheet)
    for process, xrow, crow in zip(built["processes"], rows, built["csv_rows"]):
        for search in config.searches:
            expected = "Sí" if search.id in process["matched_searches"] else None
            assert xrow[headers.index(search.name)].value == expected
            assert crow[built["csv_header"].index(search.name)] == (expected or "")
    assert any(r[headers.index(names[0])].value == "Sí" for r in rows)


def test_process_in_two_searches_has_yes_in_both(tmp_path, fixture_groups, config) -> None:
    base = fixture_groups["open_published"][0]
    row = {
        **base,
        "id_del_portafolio": "CO1.BDOS.99999902",
        "id_del_proceso": "CO1.REQ.99999902",
        "nombre_del_procedimiento": "Estudio hidrológico de la cuenca y diseño del acueducto",
    }
    columns = load_columns(COLUMNS_PATH)
    run_build(config, tmp_path, FakeClient([row]), FIXTURE_NOW, columns, page_size=25)
    process = json.loads((tmp_path / "processes.json").read_text(encoding="utf-8"))["processes"][0]
    assert process["matched_searches"] == ["hydrology", "water_supply"]
    sheet = openpyxl.load_workbook(tmp_path / "processes.xlsx")["Procesos"]
    headers = _excel_headers(sheet)
    values = {s.name: sheet.cell(2, headers.index(s.name) + 1).value for s in config.searches}
    assert values == {
        "Hidrología e hidráulica": "Sí",
        "Inundaciones y gestión del riesgo": None,
        "Acueducto y saneamiento": "Sí",
    }
    csv_rows = list(csv.reader(io.StringIO((tmp_path / "processes.csv").read_text(encoding="utf-8-sig"))))
    assert [csv_rows[1][csv_rows[0].index(s.name)] for s in config.searches] == ["Sí", "", "Sí"]


@pytest.mark.parametrize("name", ["Entidad", "entidad ", "URL", "Marca", "Acueducto y saneamiento"])
def test_search_name_repeating_a_header_is_a_config_error(config, name) -> None:
    from secop.config import ConfigError

    columns = load_columns(COLUMNS_PATH)
    searches = [(s.id, s.name) for s in config.searches] + [("other", name)]
    with pytest.raises(ConfigError, match="repeats"):
        columns.bind_searches(searches)


def test_cli_rejects_search_name_equal_to_a_header(tmp_path) -> None:
    from secop.cli import main

    bad = tmp_path / "searches.yml"
    bad.write_text(
        "defaults:\n  published_since: 2025-01-01\n"
        "searches:\n  - id: x\n    name: Título\n    include: [abc]\n",
        encoding="utf-8",
    )
    assert main(["--config", str(bad), "build", "--output", str(tmp_path / "out"), "--dry-run"]) == 2
