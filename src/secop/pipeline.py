"""Orchestration: download → clean → deduplicate → status → searches → sets A and B
→ fallback links → files.

Order from SPEC section 5. Outputs are written only after every step succeeds,
so a failed download keeps the previous files (SPEC section 10). A failed
support dataset (links) does not stop the run; it is recorded in status.json.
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

from secop import export, links
from secop.client import (
    CONTRACTS_DATASET,
    DEFAULT_PAGE_SIZE,
    ROW_COUNT_TOLERANCE,
    SocrataClient,
    build_where_clause,
    check_row_count,
)
from secop.config import PipelineConfig
from secop.matching import (
    IGNORED_BY_COMBINATION,
    Search,
    SearchMatch,
    ignored_by,
    match_search,
    normalize_text,
    strip_unspsc_prefix,
)
from secop.transform import (
    DEADLINE_CLOSED,
    DEADLINE_NO_DEADLINE,
    DEADLINE_OPEN,
    DEADLINE_STATUSES,
    NO_MODALITY,
    RECORD_TYPES,
    Deduplicator,
    clean_row,
    compute_deadline_status,
    compute_record_type,
    is_current,
    is_published_since,
    strip_phase_suffixes,
)

logger = logging.getLogger(__name__)

STATUS_SORT_ORDER = {DEADLINE_OPEN: 0, DEADLINE_NO_DEADLINE: 1, DEADLINE_CLOSED: 2}


@dataclass
class SearchStats:
    """Section 3 of task 3: effect of each term and ignore phrase on one search.

    Counted over the processes published since ``published_since`` (the
    universe of set B), whether or not they end up in the output.
    """

    term_counts: dict[tuple[str, str | None], list[int]]  # (term, source) -> [matches, only]
    ignored_counts: dict[str, int]  # phrase or IGNORED_BY_COMBINATION -> processes

    @classmethod
    def for_search(cls, search: Search) -> SearchStats:
        return cls(
            {(t.term, t.source): [0, 0] for t in search.terms},
            {**{p: 0 for p in search.ignore_phrases}, IGNORED_BY_COMBINATION: 0},
        )

    def add_match(self, match: SearchMatch) -> None:
        only = len(match.matched_terms) == 1 and not match.matched_unspsc_prefixes
        for term in match.matched_terms:
            counts = self.term_counts[(term.term, term.source)]
            counts[0] += 1
            counts[1] += int(only)

    def as_dict(self) -> dict[str, Any]:
        return {
            "terms": [
                {"term": term, "source": source, "processes": n, "only_match": only}
                for (term, source), (n, only) in self.term_counts.items()
            ],
            "ignore_phrases": [
                {"phrase": phrase, "processes_removed": n}
                for phrase, n in self.ignored_counts.items()
                if phrase != IGNORED_BY_COMBINATION
            ],
            "ignore_phrases_combination_removed": self.ignored_counts[IGNORED_BY_COMBINATION],
        }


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
    search_stats: dict[str, SearchStats] = field(default_factory=dict)
    output_counts: dict[str, Any] = field(default_factory=dict)
    current_ids: set[str] = field(default_factory=set)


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
    """Compute status and searches on deduplicated records and build sets A ∪ B.

    Searches run on the title after its phase suffix is removed. Links of
    steps 1 and 2 (``process`` and ``other_phase``) are set here on every
    record; steps 3 and 4 come later, only for the output.
    """
    records = list(deduplicator.records.values())
    strip_phase_suffixes(records, deduplicator.phase_names)
    links.apply_own_links(records, deduplicator.other_phase_url)
    search_stats = {s.id: SearchStats.for_search(s) for s in config.searches}

    status_counts_all: Counter[str] = Counter()
    search_counts = {s.id: {"total": 0, DEADLINE_OPEN: 0, DEADLINE_NO_DEADLINE: 0} for s in config.searches}
    output_records: list[dict[str, Any]] = []
    current_count = matched_since_count = without_published = 0
    current_ids: set[str] = set()

    for record in records:
        record["deadline_status"] = compute_deadline_status(
            record["status"], record["deadline_at"], now_local
        )
        record["record_type"] = compute_record_type(record["modality"], config.record_types)
        status_counts_all[record["deadline_status"]] += 1
        texts = (normalize_text(record["title"]), normalize_text(record["description"]))
        codes = [strip_unspsc_prefix(c) for c in record["unspsc_codes"]]
        since = is_published_since(record, config.published_since)
        matches: list[SearchMatch] = []
        for search in config.searches:
            match = match_search(search, texts, codes)
            if match is not None:
                matches.append(match)
                if since:
                    search_stats[search.id].add_match(match)
            elif since and search.ignore_phrases:
                reason = ignored_by(search, texts, codes)
                if reason is not None:
                    search_stats[search.id].ignored_counts[reason] += 1
        record["matched_searches"] = [m.search_id for m in matches]
        if record["published_at"] is None:
            without_published += 1

        in_set_a = is_current(record, now_local)
        in_set_b = bool(matches) and since
        if in_set_b:
            matched_since_count += 1
            for match in matches:
                counts = search_counts[match.search_id]
                counts["total"] += 1
                if record["deadline_status"] in counts:
                    counts[record["deadline_status"]] += 1
        if in_set_a:
            current_count += 1
            current_ids.add(record["process_id"])
        if in_set_a or in_set_b:
            output_records.append(record)

    sort_output(output_records)
    status_counts_output = Counter(r["deadline_status"] for r in output_records)
    published_dates = [r["published_at"] for r in output_records if r["published_at"]]
    current_records = [r for r in output_records if r["process_id"] in current_ids]
    output_counts = {
        "record_type_output": _count_record_types(output_records),
        "record_type_current": _count_record_types(current_records),
        "without_modality_output": sum(r["modality"] == NO_MODALITY for r in output_records),
        "without_modality_current": sum(r["modality"] == NO_MODALITY for r in current_records),
    }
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
        search_stats=search_stats,
        output_counts=output_counts,
        current_ids=current_ids,
    )


def _count_record_types(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(r["record_type"] for r in records)
    return {key: counts.get(key, 0) for key in RECORD_TYPES}


def link_counts(selection: SelectionResult) -> dict[str, Any]:
    """Counts by ``url_type``, in the output and among current processes (set A)."""
    records = selection.output_records
    current = [r for r in records if r["process_id"] in selection.current_ids]
    return {
        "url_type_output": links.count_url_types(records),
        "url_type_current": links.count_url_types(current),
        "without_url_output": sum(not r["url"] for r in records),
        "current_without_url": sum(not r["url"] for r in current),
    }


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
    columns: export.ColumnsSpec,
    page_size: int = DEFAULT_PAGE_SIZE,
    cache_dir: Path | None = None,
    dry_run: bool = False,
    skip_link_lookups: bool = False,
    link_batch_size: int = links.DEFAULT_BATCH_SIZE,
) -> BuildSummary:
    """Run the whole pipeline and write the JSON, CSV, Excel, config and status files.

    Parameters
    ----------
    now_local : datetime
        Naive Colombia time used for "future deadline" and the 30-day window.
    columns : ColumnsSpec
        ``config/columns.json``, for the CSV and Excel files.
    dry_run : bool
        Log the query and the files that would be written, without network or disk.
    skip_link_lookups : bool
        Do not query the contracts and documents datasets (comparison runs).

    Raises
    ------
    secop.client.SocrataError
        Download failed or the row count did not match; nothing is written.
        Any other error while building the files also leaves the previous
        outputs untouched, because files are written only at the end.
    """
    started = time.perf_counter()
    columns = columns.bind_searches([(s.id, s.name) for s in config.searches])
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
    links_started = time.perf_counter()
    link_result = links.apply_lookup_links(
        selection.output_records,
        client,
        CONTRACTS_DATASET,
        config.document_datasets,
        config.document_priority,
        batch_size=link_batch_size,
        cache_dir=cache_dir,
        skip=skip_link_lookups,
    )
    links_seconds = round(time.perf_counter() - links_started, 1)
    for failed in link_result.failed:
        logger.warning("Links: %s %s failed: %s", failed.step, failed.dataset, failed.error)
    generated_at = export.format_local_datetime(now_local)
    records = selection.output_records
    payload = export.encode_json(
        export.build_processes_payload(records, generated_at, client.last_modified)
    )
    config_bytes = export.encode_json(
        export.build_config_payload(config, columns, generated_at, client.last_modified)
    )
    csv_bytes = export.build_csv(records, columns)
    xlsx_bytes = export.build_xlsx(
        records,
        columns,
        export.WorkbookInfo(
            generated_at=now_local,
            source_last_modified=client.last_modified,
            latest_published_at=selection.latest_published_at,
            published_since=config.published_since,
            searches=[(s.id, s.name) for s in config.searches],
        ),
    )
    status: dict[str, Any] = {
        "generated_at": generated_at,
        "source": export.source_metadata(client.last_modified),
        "parameters": {
            "published_since": config.published_since.isoformat(),
            "excluded_modalities": list(config.excluded_modalities),
            "searches": [s.id for s in config.searches],
            "record_types": {k: list(v) for k, v in config.record_types.items()},
            "synonym_groups": len(config.synonyms),
            "contracts_dataset": CONTRACTS_DATASET,
            "document_datasets": list(config.document_datasets),
            "document_priority": list(config.document_priority),
            "skip_link_lookups": skip_link_lookups,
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
        **selection.output_counts,
        **link_counts(selection),
        "link_lookups": [lookup.as_dict() for lookup in link_result.lookups],
        "link_lookup_failures": [
            {"step": f.step, "dataset": f.dataset, "error": f.error} for f in link_result.failed
        ],
        "link_lookup_seconds": links_seconds,
        "searches": {
            s.id: {"name": s.name, **selection.search_counts[s.id]} for s in config.searches
        },
        "search_terms": {s.id: selection.search_stats[s.id].as_dict() for s in config.searches},
        "latest_published_at": export.format_local_datetime(selection.latest_published_at),
        "processes_json_bytes": len(payload),
        "processes_json_gzip_bytes": export.gzip_size(payload),
        "processes_csv_bytes": len(csv_bytes),
        "processes_xlsx_bytes": len(xlsx_bytes),
        "config_json_bytes": len(config_bytes),
        "duration_seconds": round(time.perf_counter() - started, 1),
        "peak_memory_mb": peak_memory_mb(),
    }
    export.write_outputs(
        output_dir,
        {
            export.PROCESSES_FILE: payload,
            export.CSV_FILE: csv_bytes,
            export.XLSX_FILE: xlsx_bytes,
            export.CONFIG_FILE: config_bytes,
        },
        status,
    )
    return BuildSummary(status=status)
