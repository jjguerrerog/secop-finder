"""Write ``processes.json``, ``.csv``, ``.xlsx``, ``config.json`` and ``status.json``.

SPEC sections 2, 5 and 7. Column order, headers, types, widths and Spanish
labels come from ``config/columns.json``, shared with the page's JavaScript.
The ``searches`` column of ``columns.json`` is a placeholder: it becomes one
column per saved search, in the order of ``searches.yml``, headed by its name.

All five files are built in memory first. Then each is written to a temporary
name and, only when every temporary file exists, moved into place, with
``status.json`` last. A failed run never leaves half-written files.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import logging
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import xlsxwriter

from secop.config import ConfigError, PipelineConfig

logger = logging.getLogger(__name__)

PROCESSES_FILE = "processes.json"
CSV_FILE = "processes.csv"
XLSX_FILE = "processes.xlsx"
STATUS_FILE = "status.json"
CONFIG_FILE = "config.json"
SOURCE_NAME = "Agencia Nacional de Contratación Pública - Colombia Compra Eficiente"
SOURCE_DATASET_URL = "https://www.datos.gov.co/d/p6dx-8zbt"
LICENSE_NAME = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
COLOMBIA_UTC_OFFSET = "-05:00"

# Column order of SPEC section 5.
OUTPUT_COLUMNS: tuple[str, ...] = (
    "process_id",
    "reference",
    "record_type",
    "entity",
    "entity_tax_id",
    "department",
    "city",
    "title",
    "description",
    "modality",
    "contract_type",
    "phase",
    "status",
    "base_price",
    "published_at",
    "last_published_at",
    "deadline_at",
    "deadline_status",
    "unspsc_codes",
    "awarded_supplier",
    "awarded_value",
    "matched_searches",
    "url",
    "url_type",
    "document_name",
)

# "searches" is the placeholder expanded into one "search" column per saved search.
COLUMN_TYPES = frozenset({"text", "number", "datetime", "list", "label", "searches", "link"})
SEARCH_COLUMN_TYPE = "search"
# SPEC section 7: CSV texts starting with these get a leading apostrophe.
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
CSV_TEXT_GUARD = "'"
# XlsxWriter limits (Excel's own).
EXCEL_MAX_URL_LENGTH = 2079
EXCEL_MAX_HYPERLINKS = 65_530  # per worksheet


class ColumnsError(ValueError):
    """``config/columns.json`` is inconsistent with the output columns."""


@dataclass(frozen=True)
class ColumnsSpec:
    """Parsed ``config/columns.json``, optionally bound to the saved searches.

    ``columns`` is the list of data columns with the ``searches`` placeholder
    replaced by one column per search (see :meth:`bind_searches`). Unbound,
    the placeholder simply disappears.
    """

    raw: dict[str, Any]
    searches: tuple[tuple[str, str], ...] = ()  # (id, name)

    def __post_init__(self) -> None:
        expanded: list[dict[str, Any]] = []
        for column in self.raw["columns"]:
            if column["type"] != "searches":
                expanded.append(column)
                continue
            for search_id, name in self.searches:
                expanded.append(
                    {
                        "field": column["field"],
                        "header": name,
                        "type": SEARCH_COLUMN_TYPE,
                        "width": column.get("width", 14),
                        "search_id": search_id,
                    }
                )
        object.__setattr__(self, "_columns", expanded)

    @property
    def columns(self) -> list[dict[str, Any]]:
        return self._columns  # type: ignore[attr-defined]

    def bind_searches(self, searches: Sequence[tuple[str, str]]) -> ColumnsSpec:
        """Columns with one ``Sí``/empty column per search, after validating headers.

        Raises
        ------
        ConfigError
            If a search name repeats the header of another column or the name
            of another search (SPEC section 7).
        """
        bound = ColumnsSpec(self.raw, tuple((str(i), str(n)) for i, n in searches))
        fixed = [c["header"] for c in bound.user_columns] + [
            c["header"] for c in bound.columns if c["type"] != SEARCH_COLUMN_TYPE
        ]
        fixed.append(self.raw["csv_url_header"])
        seen: set[str] = set()
        for search_id, name in bound.searches:
            key = name.strip().casefold()
            if key in {h.strip().casefold() for h in fixed}:
                raise ConfigError(
                    f"Search {search_id!r}: its name {name!r} repeats a column header of columns.json."
                )
            if key in seen:
                raise ConfigError(f"Search {search_id!r}: its name {name!r} repeats another search name.")
            seen.add(key)
        return bound

    @property
    def user_columns(self) -> list[dict[str, Any]]:
        return self.raw["user_columns"]

    @property
    def labels(self) -> dict[str, dict[str, str]]:
        return self.raw["labels"]

    @property
    def info(self) -> dict[str, str]:
        return self.raw["info"]

    @property
    def formats(self) -> dict[str, str]:
        return self.raw["formats"]

    @property
    def list_separator(self) -> str:
        return self.raw["list_separator"]

    def label(self, field: str, value: str | None) -> str | None:
        if value is None:
            return None
        return self.labels[field].get(value, value)

    def csv_headers(self) -> list[str]:
        headers = []
        for column in self.columns:
            headers.append(column["header"])
            if column["type"] == "link":
                headers.append(self.raw["csv_url_header"])
        return headers

    def excel_headers(self) -> list[str]:
        return [c["header"] for c in self.user_columns] + [c["header"] for c in self.columns]


def parse_columns(raw: dict[str, Any]) -> ColumnsSpec:
    """Validate the mapping from ``config/columns.json``."""
    try:
        columns = raw["columns"]
        user_columns = raw["user_columns"]
        labels = raw["labels"]
        for key in ("sheets", "info", "formats", "list_separator", "csv_url_header"):
            raw[key]
    except (KeyError, TypeError) as error:
        raise ColumnsError(f"Missing key in columns.json: {error}") from error
    fields = [c.get("field") for c in columns]
    unknown = [f for f in fields if f not in OUTPUT_COLUMNS]
    if unknown:
        raise ColumnsError(f"Unknown fields in columns.json: {unknown}")
    if len(set(fields)) != len(fields):
        raise ColumnsError("A field appears twice in columns.json.")
    if [c.get("type") for c in columns].count("searches") > 1:
        raise ColumnsError("columns.json can have only one 'searches' column.")
    if "process_id" not in fields:
        raise ColumnsError("columns.json must include 'process_id' (SPEC section 7).")
    for column in columns:
        if column.get("type") not in COLUMN_TYPES:
            raise ColumnsError(f"Invalid type for {column.get('field')!r}: {column.get('type')!r}")
        if column["type"] == "label" and column["field"] not in labels:
            raise ColumnsError(f"No labels for {column['field']!r} in columns.json.")
        if not column.get("header"):
            raise ColumnsError(f"Column {column['field']!r} needs a header.")
    if [c["type"] for c in columns].count("link") != 1:
        raise ColumnsError("columns.json needs exactly one 'link' column.")
    for key in ("url_type", "search_match"):
        if key not in labels:
            raise ColumnsError(f"columns.json needs 'labels.{key}'.")
    headers = [c["header"] for c in user_columns] + [
        c["header"] for c in columns if c["type"] != "searches"
    ]
    if len(set(headers)) != len(headers):
        raise ColumnsError("Duplicated headers in columns.json.")
    return ColumnsSpec(raw)


def load_columns(path: Path) -> ColumnsSpec:
    """Read and validate ``config/columns.json``."""
    with Path(path).open(encoding="utf-8") as handle:
        return parse_columns(json.load(handle))


def format_local_datetime(value: dt.datetime | None) -> str | None:
    """ISO 8601 with Colombia's fixed offset; the clock time is not changed.

    Colombia has no daylight saving time, so ``-05:00`` is always correct and
    lets a browser in any time zone read the instant correctly.
    """
    if value is None:
        return None
    return value.strftime("%Y-%m-%dT%H:%M:%S") + COLOMBIA_UTC_OFFSET


def serialize_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only output columns, in order, with dates as text."""
    output: dict[str, Any] = {}
    for column in OUTPUT_COLUMNS:
        value = record.get(column)
        if isinstance(value, dt.datetime):
            value = format_local_datetime(value)
        output[column] = value
    return output


def source_metadata(last_modified: str | None = None) -> dict[str, Any]:
    """Attribution required by the license (SPEC section 3)."""
    return {
        "name": SOURCE_NAME,
        "dataset_url": SOURCE_DATASET_URL,
        "license": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "source_last_modified": last_modified,
    }


def encode_json(payload: Any) -> bytes:
    """Compact UTF-8 JSON."""
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def build_processes_payload(
    records: Iterable[Mapping[str, Any]], generated_at: str, last_modified: str | None
) -> dict[str, Any]:
    return {
        "generated_at": generated_at,
        "source": source_metadata(last_modified),
        "columns": list(OUTPUT_COLUMNS),
        "processes": [serialize_record(r) for r in records],
    }


def gzip_size(data: bytes) -> int:
    """Size in bytes after gzip at the default level used by web servers."""
    return len(gzip.compress(data, compresslevel=6, mtime=0))


# --- Cell values shared by CSV and Excel -----------------------------------


def cell_value(
    record: Mapping[str, Any],
    column: Mapping[str, Any],
    spec: ColumnsSpec,
) -> Any:
    """Value of one column for one record, before file-specific formatting.

    Text types give ``str`` or ``None``; ``number`` gives ``int``/``float``;
    ``datetime`` gives a naive Colombia-time ``datetime``; ``search`` gives
    "Sí" or ``None``; ``link`` gives the Spanish label of ``url_type``
    ("Disponible", "Otra fase", "Documento" or "Sin enlace público").
    """
    value = record.get(column["field"])
    kind = column["type"]
    if kind == "label":
        return spec.label(column["field"], value)
    if kind == "list":
        return spec.list_separator.join(str(v) for v in value) if value else None
    if kind == SEARCH_COLUMN_TYPE:
        return spec.labels["search_match"] if column["search_id"] in (value or ()) else None
    if kind == "link":
        return link_label(record, spec)
    if kind == "datetime":
        return value if isinstance(value, dt.datetime) else None
    if kind == "number":
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    return None if value is None else str(value)


def link_label(record: Mapping[str, Any], spec: ColumnsSpec) -> str:
    """Spanish label of the record's link type; ``none`` when there is no URL."""
    url_type = record.get("url_type") if record.get("url") else "none"
    return spec.labels["url_type"].get(url_type or "process", url_type)


def format_csv_number(value: int | float) -> str:
    """Plain digits: no thousands separator and no exponent."""
    if isinstance(value, int) or float(value).is_integer():
        return str(int(value))
    return format(Decimal(repr(value)), "f")


def guard_csv_text(text: str) -> str:
    """Prefix ``'`` to texts that a spreadsheet would read as a formula."""
    return CSV_TEXT_GUARD + text if text.startswith(CSV_FORMULA_PREFIXES) else text


def build_csv(
    records: Sequence[Mapping[str, Any]], spec: ColumnsSpec
) -> bytes:
    """``processes.csv``: comma separated, UTF-8 with BOM (SPEC section 7)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(spec.csv_headers())
    datetime_format = spec.formats["datetime_csv"]
    for record in records:
        row: list[str] = []
        for column in spec.columns:
            value = cell_value(record, column, spec)
            if value is None:
                row.append("")
            elif isinstance(value, dt.datetime):
                row.append(value.strftime(datetime_format))
            elif isinstance(value, (int, float)):
                row.append(format_csv_number(value))
            else:
                row.append(guard_csv_text(value))
            if column["type"] == "link":
                row.append(record.get(column["field"]) or "")
        writer.writerow(row)
    return buffer.getvalue().encode("utf-8-sig")


@dataclass(frozen=True)
class WorkbookInfo:
    """Values for the ``Información`` sheet."""

    generated_at: dt.datetime
    source_last_modified: str | None
    latest_published_at: dt.datetime | None
    published_since: dt.date
    searches: Sequence[tuple[str, str]]  # (id, name)
    filters: str | None = None  # None means "full base"


def build_xlsx(
    records: Sequence[Mapping[str, Any]],
    spec: ColumnsSpec,
    info: WorkbookInfo,
) -> bytes:
    """``processes.xlsx`` with XlsxWriter (SPEC section 7).

    Automatic conversion of strings to formulas, numbers and links is off, and
    every source text is written with ``write_string``. ``Enlace`` hyperlinks
    are written explicitly with ``write_url``.
    """
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(
        output,
        {
            "in_memory": True,
            "strings_to_formulas": False,
            "strings_to_numbers": False,
            "strings_to_urls": False,
            "default_date_format": spec.formats["datetime_excel"],
        },
    )
    header_format = workbook.add_format({"bold": True, "bg_color": "#DDE6EE", "border": 1, "text_wrap": True, "valign": "top"})
    date_format = workbook.add_format({"num_format": spec.formats["datetime_excel"]})
    number_format = workbook.add_format({"num_format": spec.formats["number_excel"]})
    link_format = workbook.add_format({"font_color": "#0563C1", "underline": 1})
    user_format = workbook.add_format({"bg_color": "#FFF8DC"})

    sheet = workbook.add_worksheet(spec.raw["sheets"]["data"])
    headers = spec.excel_headers()
    offset = len(spec.user_columns)
    for col, header in enumerate(headers):
        sheet.write_string(0, col, header, header_format)
    for col, column in enumerate(spec.user_columns):
        sheet.set_column(col, col, column.get("width", 12), user_format)
    for index, column in enumerate(spec.columns):
        sheet.set_column(offset + index, offset + index, column.get("width", 14))

    hyperlinks = 0
    for row_index, record in enumerate(records, start=1):
        for index, column in enumerate(spec.columns):
            col = offset + index
            value = cell_value(record, column, spec)
            if column["type"] == "link":
                url = record.get(column["field"])
                if url and len(url) <= EXCEL_MAX_URL_LENGTH and hyperlinks < EXCEL_MAX_HYPERLINKS:
                    status = sheet.write_url(row_index, col, url, link_format, string=value)
                    if status == 0:
                        hyperlinks += 1
                        continue
                    logger.warning("Could not write hyperlink %r (code %s)", url, status)
                sheet.write_string(row_index, col, value)
            elif value is None:
                continue
            elif isinstance(value, dt.datetime):
                sheet.write_datetime(row_index, col, value, date_format)
            elif isinstance(value, (int, float)):
                sheet.write_number(row_index, col, value, number_format)
            else:
                sheet.write_string(row_index, col, value)

    last_row = max(len(records), 1)
    for col, column in enumerate(spec.user_columns):
        if column.get("options"):
            sheet.data_validation(
                1, col, last_row, col, {"validate": "list", "source": list(column["options"])}
            )
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, len(records), len(headers) - 1)

    _write_info_sheet(workbook, spec, info, len(records))
    workbook.close()
    return output.getvalue()


def _write_info_sheet(
    workbook: xlsxwriter.Workbook, spec: ColumnsSpec, info: WorkbookInfo, row_count: int
) -> None:
    texts = spec.info
    sheet = workbook.add_worksheet(spec.raw["sheets"]["info"])
    bold = workbook.add_format({"bold": True, "valign": "top"})
    wrap = workbook.add_format({"text_wrap": True, "valign": "top"})
    date_format = workbook.add_format({"num_format": spec.formats["datetime_excel"], "align": "left", "valign": "top"})
    link_format = workbook.add_format({"font_color": "#0563C1", "underline": 1, "valign": "top"})
    sheet.set_column(0, 0, 34)
    sheet.set_column(1, 1, 100)
    sheet.write_string(0, 0, texts["title"], workbook.add_format({"bold": True, "font_size": 14}))
    filters = info.filters or texts["full_base_filter"].format(
        published_since=info.published_since.isoformat()
    )
    searches = spec.list_separator.join(name for _, name in info.searches)
    rows: list[tuple[str, Any]] = [
        (texts["source_label"], SOURCE_NAME),
        (texts["source_url_label"], ("url", SOURCE_DATASET_URL)),
        (texts["license_label"], ("url", LICENSE_URL, LICENSE_NAME)),
        (texts["updated_label"], info.generated_at),
        (texts["source_updated_label"], info.source_last_modified),
        (texts["latest_published_label"], info.latest_published_at),
        (texts["rows_label"], row_count),
        (texts["filters_label"], filters),
        (texts["searches_label"], searches),
        (texts["validity_note_label"], texts["validity_note"]),
        (texts["user_columns_note_label"], texts["user_columns_note"]),
    ]
    for index, (label, value) in enumerate(rows, start=2):
        sheet.write_string(index, 0, label, bold)
        if value is None:
            continue
        if isinstance(value, tuple):
            sheet.write_url(index, 1, value[1], link_format, string=value[2] if len(value) > 2 else value[1])
        elif isinstance(value, dt.datetime):
            sheet.write_datetime(index, 1, value, date_format)
        elif isinstance(value, int):
            sheet.write_number(index, 1, value, wrap)
        else:
            sheet.write_string(index, 1, str(value), wrap)


# --- config.json -------------------------------------------------------------


def build_config_payload(
    config: PipelineConfig,
    spec: ColumnsSpec,
    generated_at: str | None,
    source_last_modified: str | None = None,
) -> dict[str, Any]:
    """``config.json`` (SPEC section 5): what the page needs from the configuration.

    Searches keep their written terms; ``synonym_terms`` lists the members each
    one brought, already expanded once, so the page does not need to repeat it.
    """
    return {
        "generated_at": generated_at,
        "source": source_metadata(source_last_modified),
        "published_since": config.published_since.isoformat(),
        "excluded_modalities": list(config.excluded_modalities),
        "record_types": {k: list(v) for k, v in config.record_types.items()},
        "synonyms": [list(group) for group in config.synonyms],
        "searches": [
            {
                "id": s.id,
                "name": s.name,
                "include": list(s.include),
                "exclude": list(s.exclude),
                "ignore_phrases": list(s.ignore_phrases),
                "unspsc_prefixes": list(s.unspsc_prefixes),
                "use_synonyms": s.use_synonyms,
                "synonym_terms": [{"term": t, "source": src} for t, src in s.synonym_terms],
            }
            for s in config.searches
        ],
        "document_datasets": list(config.document_datasets),
        "document_priority": list(config.document_priority),
        "columns": spec.raw,
    }


# --- Writing ---------------------------------------------------------------


def write_outputs(
    output_dir: Path,
    files: Mapping[str, bytes],
    status: Mapping[str, Any],
    dry_run: bool = False,
) -> None:
    """Write every file in ``files`` and then ``status.json``.

    All temporary files are written before any final file is replaced; if a
    temporary write fails, the temporary files are removed and the previous
    outputs stay untouched.
    """
    output_dir = Path(output_dir)
    status_bytes = json.dumps(status, ensure_ascii=False, indent=2).encode("utf-8")
    ordered = [*files.items(), (STATUS_FILE, status_bytes)]
    if dry_run:
        for name, data in ordered:
            logger.info("[dry-run] Would write %s (%d bytes)", output_dir / name, len(data))
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    temporaries: list[tuple[Path, Path]] = []
    try:
        for name, data in ordered:
            final = output_dir / name
            temporary = final.with_name(final.name + ".tmp")
            temporary.write_bytes(data)
            temporaries.append((temporary, final))
    except OSError:
        for temporary, _ in temporaries:
            temporary.unlink(missing_ok=True)
        raise
    for temporary, final in temporaries:
        os.replace(temporary, final)
        logger.info("Wrote %s (%d bytes)", final, final.stat().st_size)
