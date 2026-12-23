"""The Excel built in the browser (site/excel.js) equals the nightly one (SPEC §7).

Builds the nightly files from fixture rows, then runs ``tests/js/build_xlsx.mjs``
with Node on the same ``config.json`` and ``processes.json`` and compares both
workbooks with openpyxl: headers, every cell value and type, hyperlinks,
dropdowns, frozen row, autofilter and the ``Información`` sheet. Skipped if
Node is not installed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import openpyxl
import pytest

from conftest import COLUMNS_PATH, FIXTURE_NOW, REPO_ROOT
from secop.export import load_columns
from secop.pipeline import run_build
from test_pipeline import FakeClient

NODE = shutil.which("node")
BUILD_SCRIPT = REPO_ROOT / "tests" / "js" / "build_xlsx.mjs"
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")


@pytest.fixture(scope="module")
def workbooks(tmp_path_factory, config, fixture_rows):
    from test_links import _support, link_rows  # noqa: F401  (fixture data)

    data = tmp_path_factory.mktemp("browser-excel")
    rows_file = Path(__file__).parent / "fixtures" / "link_rows.json"
    links = json.loads(rows_file.read_text(encoding="utf-8"))
    client = FakeClient(fixture_rows + links["processes"], support=links["datasets"])
    run_build(config, data, client, FIXTURE_NOW, load_columns(COLUMNS_PATH), page_size=25)
    browser = data / "browser.xlsx"
    subprocess.run([NODE, str(BUILD_SCRIPT), str(data), str(browser)], check=True, capture_output=True)
    return openpyxl.load_workbook(data / "processes.xlsx"), openpyxl.load_workbook(browser)


def _cells(sheet):
    return [[(c.value, c.data_type, c.hyperlink.target if c.hyperlink else None) for c in row] for row in sheet.iter_rows()]


def test_same_sheets_headers_and_cells(workbooks) -> None:
    nightly, browser = workbooks
    assert browser.sheetnames == nightly.sheetnames == ["Procesos", "Información"]
    a, b = nightly["Procesos"], browser["Procesos"]
    assert (a.max_row, a.max_column) == (b.max_row, b.max_column)
    assert a.max_row > 30
    assert _cells(a) == _cells(b)


def test_same_formats_dropdowns_frozen_row_and_filter(workbooks) -> None:
    nightly, browser = workbooks
    a, b = nightly["Procesos"], browser["Procesos"]
    assert b.freeze_panes == a.freeze_panes == "A2"
    assert b.auto_filter.ref == a.auto_filter.ref
    validations = lambda s: sorted((str(v.sqref), v.type, v.formula1) for v in s.data_validations.dataValidation)
    assert validations(b) == validations(a)
    for row_a, row_b in zip(a.iter_rows(min_row=2, max_row=40), b.iter_rows(min_row=2, max_row=40)):
        for cell_a, cell_b in zip(row_a, row_b):
            if cell_a.value is not None and cell_a.data_type in ("n", "d"):
                assert cell_b.number_format == cell_a.number_format, cell_a.coordinate
    for letter in ("A", "D", "H"):
        assert b.column_dimensions[letter].width == pytest.approx(a.column_dimensions[letter].width, abs=1)
    assert b["A1"].font.bold and b["A1"].fill.fgColor.rgb == a["A1"].fill.fgColor.rgb


def test_same_information_sheet(workbooks) -> None:
    nightly, browser = workbooks
    a, b = nightly["Información"], browser["Información"]
    assert _cells(a) == _cells(b)
