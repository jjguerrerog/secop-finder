"""Fallback links for processes without their own link (SPEC section 5, table of links).

Order, first that exists:

1. ``process``: ``urlproceso`` of the kept row.
2. ``other_phase``: ``urlproceso`` of another row of the same process, the most
   recent one that has it (kept by :class:`secop.transform.Deduplicator`).
3. ``contract``: ``urlproceso`` in the electronic contracts dataset, only if it
   leads to ``OpportunityDetail``.
4. ``document``: the file whose normalized name first matches
   ``document_priority``; ties go to the most recently uploaded file.
5. ``none``: no link.

Steps 3 and 4 are queried in batches, only for output processes still without
a link. Files are never downloaded, only their metadata. Every address goes
through :func:`secop.transform.extract_url` (``secop.gov.co`` only, never the
login page). A support dataset that fails is skipped: the run goes on and the
failure is recorded in ``status.json``.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import requests

from secop.client import SocrataClient, SocrataError, soql_string
from secop.matching import compile_term, normalize_text
from secop.transform import extract_url, parse_source_datetime

logger = logging.getLogger(__name__)

URL_TYPE_PROCESS = "process"
URL_TYPE_OTHER_PHASE = "other_phase"
URL_TYPE_CONTRACT = "contract"
URL_TYPE_DOCUMENT = "document"
URL_TYPE_NONE = "none"
URL_TYPES = (
    URL_TYPE_PROCESS,
    URL_TYPE_OTHER_PHASE,
    URL_TYPE_CONTRACT,
    URL_TYPE_DOCUMENT,
    URL_TYPE_NONE,
)

STEP_CONTRACT = "contract"
STEP_DOCUMENT = "document"

DEFAULT_BATCH_SIZE = 100
DEFAULT_LOOKUP_PAGE_SIZE = 50_000

CONTRACT_PROCESS_FIELD = "proceso_de_compra"
CONTRACT_COLUMNS = (CONTRACT_PROCESS_FIELD, "id_contrato", "urlproceso", "ultima_actualizacion")
# A contract link is used only if it leads to the process notice.
OPPORTUNITY_PATH_MARKER = "/opportunitydetail/"

DOCUMENT_PROCESS_FIELD = "proceso"
DOCUMENT_COLUMNS = (
    DOCUMENT_PROCESS_FIELD,
    "id_documento",
    "nombre_archivo",
    "fecha_carga",
    "url_descarga_documento",
)
# SPEC section 5: "_", "-" and "." count as spaces in file names.
FILE_NAME_SEPARATORS = re.compile(r"[_\-.]+")

LOOKUP_ERRORS = (SocrataError, requests.RequestException, ValueError, TypeError, KeyError)


@dataclass
class LookupStatus:
    """Outcome of one support dataset, written to ``status.json``."""

    step: str
    dataset: str
    ok: bool = True
    skipped: bool = False
    processes_queried: int = 0
    batches: int = 0
    rows_received: int = 0
    processes_with_rows: int = 0
    links_added: int = 0
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LinkResult:
    """Every support dataset consulted, in order."""

    lookups: list[LookupStatus] = field(default_factory=list)

    @property
    def failed(self) -> list[LookupStatus]:
        return [lookup for lookup in self.lookups if not lookup.ok]


def apply_own_links(records: Iterable[dict[str, Any]], other_phase_url: Any) -> None:
    """Steps 1 and 2 on every record.

    Parameters
    ----------
    other_phase_url : callable
        ``process_id -> url or None``, usually
        :meth:`secop.transform.Deduplicator.other_phase_url`.
    """
    for record in records:
        record["document_name"] = None
        if record["url"]:
            record["url_type"] = URL_TYPE_PROCESS
            continue
        url = other_phase_url(record["process_id"])
        if url:
            record["url"] = url
            record["url_type"] = URL_TYPE_OTHER_PHASE
        else:
            record["url_type"] = URL_TYPE_NONE


def normalize_file_name(name: str | None) -> str:
    """Normalized file name with ``_``, ``-`` and ``.`` as spaces."""
    return normalize_text(FILE_NAME_SEPARATORS.sub(" ", name or ""))


def compile_priority(phrases: Sequence[str]) -> list[re.Pattern[str]]:
    """Patterns for ``document_priority``, with the word rules of SPEC section 4."""
    return [compile_term(phrase) for phrase in phrases]


def document_rank(name: str | None, patterns: Sequence[re.Pattern[str]]) -> int | None:
    """Index of the first priority phrase found in the file name, or ``None``."""
    normalized = normalize_file_name(name)
    for index, pattern in enumerate(patterns):
        if pattern.search(normalized):
            return index
    return None


def _number(value: Any) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return -1


def choose_document(
    rows: Iterable[Mapping[str, Any]], patterns: Sequence[re.Pattern[str]]
) -> tuple[str, str] | None:
    """``(url, file name)`` of the most useful file of one process, or ``None``.

    Only files with a valid address and a priority phrase are candidates. The
    best rank wins; ties go to the latest ``fecha_carga`` and then to the
    highest ``id_documento``.
    """
    best: tuple[tuple[int, dt.datetime, int], str, str] | None = None
    for row in rows:
        url = extract_url(row.get("url_descarga_documento"))
        if url is None:
            continue
        name = row.get("nombre_archivo")
        rank = document_rank(name, patterns)
        if rank is None:
            continue
        uploaded = parse_source_datetime(row.get("fecha_carga")) or dt.datetime.min
        key = (-rank, uploaded, _number(row.get("id_documento")))
        if best is None or key > best[0]:
            best = (key, url, str(name))
    return None if best is None else (best[1], best[2])


def choose_contract_url(rows: Iterable[Mapping[str, Any]]) -> str | None:
    """Valid ``urlproceso`` of a contract that leads to ``OpportunityDetail``.

    If several contracts qualify, the most recently updated one wins.
    """
    best: tuple[tuple[dt.datetime, int], str] | None = None
    for row in rows:
        url = extract_url(row.get("urlproceso"))
        if url is None or OPPORTUNITY_PATH_MARKER not in url.lower():
            continue
        key = (
            parse_source_datetime(row.get("ultima_actualizacion")) or dt.datetime.min,
            _number(str(row.get("id_contrato") or "").rsplit(".", 1)[-1]),
        )
        if best is None or key > best[0]:
            best = (key, url)
    return None if best is None else best[1]


def batched(items: Sequence[str], size: int) -> Iterator[list[str]]:
    if size <= 0:
        raise ValueError("batch size must be positive.")
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def fetch_by_process(
    client: SocrataClient,
    process_field: str,
    columns: Sequence[str],
    process_ids: Sequence[str],
    status: LookupStatus,
    batch_size: int = DEFAULT_BATCH_SIZE,
    page_size: int = DEFAULT_LOOKUP_PAGE_SIZE,
    cache_dir: Path | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Rows of a support dataset for ``process_ids``, grouped by process.

    Uses the client's waits, retries and page cache. Raises on failure.
    """
    wanted = set(process_ids)
    rows: dict[str, list[dict[str, Any]]] = {}
    for batch in batched(sorted(wanted), batch_size):
        where = f"{process_field} in ({', '.join(soql_string(i) for i in batch)})"
        status.batches += 1
        for page in client.iter_pages(where, columns=columns, page_size=page_size, cache_dir=cache_dir):
            for row in page:
                status.rows_received += 1
                key = row.get(process_field)
                if key in wanted:
                    rows.setdefault(key, []).append(row)
    status.processes_with_rows = len(rows)
    return rows


def apply_lookup_links(
    records: Sequence[dict[str, Any]],
    client: SocrataClient,
    contracts_dataset: str,
    document_datasets: Sequence[str],
    document_priority: Sequence[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
    cache_dir: Path | None = None,
    skip: bool = False,
) -> LinkResult:
    """Steps 3 and 4 for the output records still without a link (in place).

    Parameters
    ----------
    client : SocrataClient
        The processes client; :meth:`SocrataClient.for_dataset` gives one per
        support dataset with the same session, retries and waits.
    skip : bool
        Do not query support datasets (used for comparison runs); each step is
        recorded as skipped.
    """
    result = LinkResult()
    patterns = compile_priority(document_priority)
    steps: list[tuple[str, str]] = [(STEP_CONTRACT, contracts_dataset)]
    steps += [(STEP_DOCUMENT, dataset) for dataset in document_datasets]

    missing = [r for r in records if r["url_type"] == URL_TYPE_NONE]
    contract_status = LookupStatus(STEP_CONTRACT, contracts_dataset)
    result.lookups.append(contract_status)
    if skip:
        contract_status.skipped = True
    else:
        contract_status.processes_queried = len(missing)
        try:
            found = fetch_by_process(
                client.for_dataset(contracts_dataset),
                CONTRACT_PROCESS_FIELD,
                CONTRACT_COLUMNS,
                [r["process_id"] for r in missing],
                contract_status,
                batch_size,
                cache_dir=cache_dir,
            )
        except LOOKUP_ERRORS as error:
            _record_failure(contract_status, error)
        else:
            for record in missing:
                url = choose_contract_url(found.get(record["process_id"], ()))
                if url:
                    record["url"] = url
                    record["url_type"] = URL_TYPE_CONTRACT
                    contract_status.links_added += 1

    missing = [r for r in records if r["url_type"] == URL_TYPE_NONE]
    document_rows: dict[str, list[dict[str, Any]]] = {}
    document_statuses: list[LookupStatus] = []
    for step, dataset in steps[1:]:
        status = LookupStatus(step, dataset)
        result.lookups.append(status)
        document_statuses.append(status)
        if skip:
            status.skipped = True
            continue
        status.processes_queried = len(missing)
        if not patterns:
            continue
        try:
            found = fetch_by_process(
                client.for_dataset(dataset),
                DOCUMENT_PROCESS_FIELD,
                DOCUMENT_COLUMNS,
                [r["process_id"] for r in missing],
                status,
                batch_size,
                cache_dir=cache_dir,
            )
        except LOOKUP_ERRORS as error:
            _record_failure(status, error)
            continue
        for process_id, rows in found.items():
            document_rows.setdefault(process_id, []).extend((dataset, row) for row in rows)

    for record in missing:
        candidates = document_rows.get(record["process_id"])
        if not candidates:
            continue
        chosen = choose_document((row for _, row in candidates), patterns)
        if chosen is None:
            continue
        record["url"], record["document_name"] = chosen
        record["url_type"] = URL_TYPE_DOCUMENT
        source = next(d for d, row in candidates if extract_url(row.get("url_descarga_documento")) == chosen[0])
        for status in document_statuses:
            if status.dataset == source:
                status.links_added += 1
    return result


def _record_failure(status: LookupStatus, error: BaseException) -> None:
    status.ok = False
    status.error = f"{type(error).__name__}: {error}"[:1000]
    logger.warning(
        "Support dataset %s (%s) failed; continuing without it: %s",
        status.dataset,
        status.step,
        status.error,
    )


def count_url_types(records: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    counts = {key: 0 for key in URL_TYPES}
    for record in records:
        counts[record["url_type"] or URL_TYPE_NONE] += 1
    return counts
