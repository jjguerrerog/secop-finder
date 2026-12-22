"""Orchestration: download → clean → deduplicate → status → searches → sets A and B.

Order from SPEC section 5. Outputs are written only after every step succeeds,
so a failed download keeps the previous files (SPEC section 10).
"""

from __future__ import annotations

import datetime as dt
import logging
import sys
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from secop import export
from secop.client import (
    DEFAULT_PAGE_SIZE,
    ROW_COUNT_TOLERANCE,
    SocrataClient,
    build_where_clause,
    check_row_count,
)
from secop.config import PipelineConfig
from secop.matching import match_process
from secop.transform import (
    DEADLINE_CLOSED,
    DEADLINE_NO_DEADLINE,
    DEADLINE_OPEN,
    DEADLINE_STATUSES,
    Deduplicator,
    clean_row,
    compute_deadline_status,
    is_current,
    is_published_since,
    strip_phase_suffixes,
)

logger = logging.getLogger(__name__)

STATUS_SORT_ORDER = {DEADLINE_OPEN: 0, DEADLINE_NO_DEADLINE: 1, DEADLINE_CLOSED: 2}


@dataclass
class SelectionResult:
    """Processed records and counts, before writing files."""

    output_records: list[dict[str, Any]]
    unique_processes: int
    status_counts_all: dict[str, int]
    status_counts_output: dict[str, int]
    search_counts: dict[str, dict[str, int]]
    current_count: int
    matched_since_count: int
    latest_published_at: dt.datetime | None
    records_without_published_at: int


@dataclass
class BuildSummary:
    """What a build did; also written to ``status.json``."""

    status: dict[str, Any] = field(default_factory=dict)


def peak_memory_mb() -> float | None:
    """Peak resident memory of this process in MiB, or ``None`` if unknown."""
    try:
        import resource  # Unix only
    except ImportError:
        return _windows_peak_memory_mb()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux reports KiB, macOS reports bytes.
    return round(peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024, 1)


def _windows_peak_memory_mb() -> float | None:
    try:
        import ctypes
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        process = ctypes.windll.kernel32.GetCurrentProcess()
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            process, ctypes.byref(counters), counters.cb
        ):
            return None
        return round(counters.PeakWorkingSetSize / (1024 * 1024), 1)
    except (AttributeError, OSError):
        return None


def sort_output(records: list[dict[str, Any]]) -> None:
    """Open first by nearest deadline; then no_deadline and closed, newest first.

    Two stable sorts: newest publication first, then by status rank and deadline.
    """
    records.sort(key=lambda r: (r["published_at"] or dt.datetime.min, r["process_id"]), reverse=True)
    records.sort(
        key=lambda r: (
            STATUS_SORT_ORDER[r["deadline_status"]],
            r["deadline_at"] if r["deadline_status"] == DEADLINE_OPEN else dt.datetime.min,
        )
    )


def select_records(
    deduplicator: Deduplicator,
    config: PipelineConfig,
    now_local: dt.datetime,
) -> SelectionResult:
    """Compute status and searches on deduplicated records and build sets A ∪ B."""
    records = list(deduplicator.records.values())
    strip_phase_suffixes(records, deduplicator.phase_names)

    status_counts_all: Counter[str] = Counter()
    search_counts = {s.id: {"total": 0, DEADLINE_OPEN: 0, DEADLINE_NO_DEADLINE: 0} for s in config.searches}
    output_records: list[dict[str, Any]] = []
    current_count = matched_since_count = without_published = 0

    for record in records:
        record["deadline_status"] = compute_deadline_status(
            record["status"], record["deadline_at"], now_local
        )
        status_counts_all[record["deadline_status"]] += 1
        matches = match_process(
            config.searches, record["title"], record["description"], record["unspsc_codes"]
        )
        record["matched_searches"] = [m.search_id for m in matches]
        if record["published_at"] is None:
            without_published += 1

        in_set_a = is_current(record, now_local)
        in_set_b = bool(matches) and is_published_since(record, config.published_since)
        if in_set_b:
            matched_since_count += 1
            for match in matches:
                counts = search_counts[match.search_id]
                counts["total"] += 1
                if record["deadline_status"] in counts:
                    counts[record["deadline_status"]] += 1
        if in_set_a:
            current_count += 1
        if in_set_a or in_set_b:
            output_records.append(record)

    sort_output(output_records)
    status_counts_output = Counter(r["deadline_status"] for r in output_records)
    published_dates = [r["published_at"] for r in output_records if r["published_at"]]
    return SelectionResult(
        output_records=output_records,
        unique_processes=len(records),
        status_counts_all={s: status_counts_all.get(s, 0) for s in DEADLINE_STATUSES},
        status_counts_output={s: status_counts_output.get(s, 0) for s in DEADLINE_STATUSES},
        search_counts=search_counts,
        current_count=current_count,
        matched_since_count=matched_since_count,
        latest_published_at=max(published_dates) if published_dates else None,
        records_without_published_at=without_published,
    )


def process_pages(pages: Iterable[list[dict[str, Any]]]) -> Deduplicator:
    """Clean and deduplicate rows page by page, keeping memory bounded."""
    deduplicator = Deduplicator()
    for page in pages:
        for raw in page:
            deduplicator.add(clean_row(raw))
    return deduplicator


def run_build(
    config: PipelineConfig,
    output_dir: Path,
    client: SocrataClient,
    now_local: dt.datetime,
    page_size: int = DEFAULT_PAGE_SIZE,
    cache_dir: Path | None = None,
    dry_run: bool = False,
) -> BuildSummary:
    """Run the whole pipeline and write ``processes.json`` and ``status.json``.

    Parameters
    ----------
    now_local : datetime
        Naive Colombia time used for "future deadline" and the 30-day window.
    dry_run : bool
        Log the query and the files that would be written, without network or disk.

    Raises
    ------
    secop.client.SocrataError
        Download failed or the row count did not match; nothing is written.
    """
    started = time.perf_counter()
    where = build_where_clause(config.published_since, config.excluded_modalities, now_local)
    logger.info("SoQL filter: %s", where)
    if dry_run:
        logger.info("[dry-run] Would download with page size %d and write to %s", page_size, output_dir)
        return BuildSummary(status={"dry_run": True, "where": where})

    expected_rows = client.count_rows(where)
    logger.info("count(*) = %d rows", expected_rows)
    deduplicator = process_pages(client.iter_pages(where, page_size=page_size, cache_dir=cache_dir))
    check_row_count(expected_rows, deduplicator.rows_seen)
    logger.info(
        "Received %d rows, %d unique processes", deduplicator.rows_seen, len(deduplicator.records)
    )

    selection = select_records(deduplicator, config, now_local)
    generated_at = export.format_local_datetime(now_local)
    payload = export.encode_json(
        export.build_processes_payload(selection.output_records, generated_at, client.last_modified)
    )
    status: dict[str, Any] = {
        "generated_at": generated_at,
        "source": export.source_metadata(client.last_modified),
        "parameters": {
            "published_since": config.published_since.isoformat(),
            "excluded_modalities": list(config.excluded_modalities),
            "searches": [s.id for s in config.searches],
            "page_size": page_size,
            "row_count_tolerance": ROW_COUNT_TOLERANCE,
            "where": where,
        },
        "rows_expected": expected_rows,
        "rows_received": deduplicator.rows_seen,
        "rows_without_id": deduplicator.rows_without_id,
        "unique_processes": selection.unique_processes,
        "unique_processes_without_published_at": selection.records_without_published_at,
        "output_processes": len(selection.output_records),
        "set_a_current": selection.current_count,
        "set_b_matched_since": selection.matched_since_count,
        "deadline_status_all": selection.status_counts_all,
        "deadline_status_output": selection.status_counts_output,
        "searches": {
            s.id: {"name": s.name, **selection.search_counts[s.id]} for s in config.searches
        },
        "latest_published_at": export.format_local_datetime(selection.latest_published_at),
        "processes_json_bytes": len(payload),
        "processes_json_gzip_bytes": export.gzip_size(payload),
        "duration_seconds": round(time.perf_counter() - started, 1),
        "peak_memory_mb": peak_memory_mb(),
    }
    export.write_outputs(output_dir, payload, status)
    return BuildSummary(status=status)
