"""Write ``processes.json`` and ``status.json`` (SPEC sections 2 and 5).

CSV and Excel come in task 3. Files are written to a temporary name and then
moved into place, so a failed run never leaves half-written files.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import logging
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROCESSES_FILE = "processes.json"
STATUS_FILE = "status.json"
SOURCE_NAME = "Agencia Nacional de Contratación Pública - Colombia Compra Eficiente"
SOURCE_DATASET_URL = "https://www.datos.gov.co/d/p6dx-8zbt"
LICENSE_NAME = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
COLOMBIA_UTC_OFFSET = "-05:00"

# Column order of SPEC section 5.
OUTPUT_COLUMNS: tuple[str, ...] = (
    "process_id",
    "reference",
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
)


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


def write_bytes_atomically(path: Path, data: bytes, dry_run: bool = False) -> None:
    """Write to ``<name>.tmp`` and rename, so readers never see partial files."""
    if dry_run:
        logger.info("[dry-run] Would write %s (%d bytes)", path, len(data))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    logger.info("Wrote %s (%d bytes)", path, len(data))


def write_outputs(
    output_dir: Path,
    processes_payload: bytes,
    status: Mapping[str, Any],
    dry_run: bool = False,
) -> None:
    """Write ``processes.json`` first and ``status.json`` last."""
    write_bytes_atomically(Path(output_dir) / PROCESSES_FILE, processes_payload, dry_run)
    status_bytes = json.dumps(status, ensure_ascii=False, indent=2).encode("utf-8")
    write_bytes_atomically(Path(output_dir) / STATUS_FILE, status_bytes, dry_run)
