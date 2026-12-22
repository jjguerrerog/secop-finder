"""Queries to the datos.gov.co Socrata API: paging, counts and retries.

SPEC sections 3, 5 ("Descarga") and 8 (retries with growing waits on 429 and
5xx errors). The optional app token is read by the CLI from the
``SOCRATA_APP_TOKEN`` environment variable; it is never stored in code.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

RESOURCE_URL_TEMPLATE = "https://www.datos.gov.co/resource/{dataset}.json"
PROCESSES_DATASET = "p6dx-8zbt"
# Support dataset for links (SPEC sections 3 and 5). Document datasets, one per
# year, are listed in searches.yml (defaults.document_datasets).
CONTRACTS_DATASET = "jbjy-vk9h"
DATASET_URL = RESOURCE_URL_TEMPLATE.format(dataset=PROCESSES_DATASET)
DEFAULT_PAGE_SIZE = 50_000
DEFAULT_TIMEOUT_SECONDS = 600
DEFAULT_MAX_RETRIES = 6
DEFAULT_BACKOFF_SECONDS = 5.0
MAX_BACKOFF_SECONDS = 300.0
ROW_COUNT_TOLERANCE = 0.005
RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
STABLE_ORDER = ":id"

# Only the columns that SPEC section 5 needs.
SELECTED_COLUMNS: tuple[str, ...] = (
    "id_del_portafolio",
    "id_del_proceso",
    "referencia_del_proceso",
    "entidad",
    "nit_entidad",
    "departamento_entidad",
    "ciudad_entidad",
    "nombre_del_procedimiento",
    "descripci_n_del_procedimiento",
    "modalidad_de_contratacion",
    "tipo_de_contrato",
    "fase",
    "estado_del_procedimiento",
    "precio_base",
    "fecha_de_publicacion_del",
    "fecha_de_ultima_publicaci",
    "fecha_de_recepcion_de",
    "codigo_principal_de_categoria",
    "categorias_adicionales",
    "nombre_del_proveedor",
    "valor_total_adjudicacion",
    "urlproceso",
)


class SocrataError(RuntimeError):
    """The API returned an error or could not be reached after retries."""


class RowCountMismatchError(SocrataError):
    """Received rows differ from ``count(*)`` by more than the tolerance."""


def soql_string(value: str) -> str:
    """Quote a value as a SoQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def soql_timestamp(value: dt.datetime) -> str:
    """Format a naive Colombia-time datetime as a SoQL floating timestamp."""
    return soql_string(value.strftime("%Y-%m-%dT%H:%M:%S"))


def build_where_clause(
    published_since: dt.date,
    excluded_modalities: Sequence[str],
    now_local: dt.datetime,
) -> str:
    """SoQL filter from SPEC section 5: competitive modalities, and published
    since ``published_since`` or with a future deadline.

    ``now_local`` is naive Colombia time; source dates are already in Colombia
    time (SPEC 3.2, point 11), so nothing is converted.
    """
    since = dt.datetime.combine(published_since, dt.time())
    conditions = []
    if excluded_modalities:
        quoted = ", ".join(soql_string(m) for m in excluded_modalities)
        conditions.append(f"modalidad_de_contratacion not in ({quoted})")
    conditions.append(
        f"(fecha_de_publicacion_del >= {soql_timestamp(since)}"
        f" OR fecha_de_recepcion_de > {soql_timestamp(now_local)})"
    )
    return " AND ".join(conditions)


def check_row_count(
    expected: int, received: int, tolerance: float = ROW_COUNT_TOLERANCE
) -> None:
    """Raise :class:`RowCountMismatchError` if the difference exceeds ``tolerance``."""
    if expected <= 0:
        if received == 0:
            return
        raise RowCountMismatchError(f"count(*) returned {expected} but {received} rows arrived.")
    difference = abs(received - expected) / expected
    if difference > tolerance:
        raise RowCountMismatchError(
            f"Expected {expected} rows (count(*)) but received {received}"
            f" ({difference:.2%} difference, tolerance {tolerance:.2%})."
        )


class SocrataClient:
    """Minimal client for one Socrata dataset.

    Parameters
    ----------
    base_url : str
        Resource URL of the dataset.
    app_token : str, optional
        Socrata app token, sent as ``X-App-Token``.
    session : requests.Session, optional
        Injected for tests.
    timeout_seconds, max_retries, backoff_seconds :
        Network behavior. The wait doubles after each failed attempt.
    sleep : callable
        Injected for tests so retries do not actually wait.
    """

    def __init__(
        self,
        base_url: str = DATASET_URL,
        app_token: str | None = None,
        session: requests.Session | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url
        self.session = session or requests.Session()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.sleep = sleep
        self.headers = {"Accept": "application/json"}
        if app_token:
            self.headers["X-App-Token"] = app_token
        self.last_modified: str | None = None

    @property
    def dataset_id(self) -> str:
        """``p6dx-8zbt`` for ``.../resource/p6dx-8zbt.json``."""
        return self.base_url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".json")

    def for_dataset(self, dataset_id: str) -> SocrataClient:
        """A client for another dataset that shares the session, token, retries and waits."""
        client = SocrataClient(
            base_url=RESOURCE_URL_TEMPLATE.format(dataset=dataset_id),
            session=self.session,
            timeout_seconds=self.timeout_seconds,
            max_retries=self.max_retries,
            backoff_seconds=self.backoff_seconds,
            sleep=self.sleep,
        )
        client.headers = dict(self.headers)
        return client

    def _wait_seconds(self, attempt: int, response: requests.Response | None) -> float:
        if response is not None:
            retry_after = response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                return min(float(retry_after), MAX_BACKOFF_SECONDS)
        return min(self.backoff_seconds * 2**attempt, MAX_BACKOFF_SECONDS)

    def get_json(self, params: dict[str, str]) -> Any:
        """GET the dataset with SoQL ``params``, retrying 429, 5xx and network errors."""
        last_error = ""
        for attempt in range(self.max_retries + 1):
            response: requests.Response | None = None
            try:
                response = self.session.get(
                    self.base_url,
                    params=params,
                    headers=self.headers,
                    timeout=self.timeout_seconds,
                )
            except (requests.ConnectionError, requests.Timeout) as error:
                last_error = f"{type(error).__name__}: {error}"
            else:
                if response.status_code == 200:
                    self.last_modified = response.headers.get(
                        "X-SODA2-Truth-Last-Modified", self.last_modified
                    )
                    try:
                        return response.json()
                    except (ValueError, requests.exceptions.ChunkedEncodingError) as error:
                        last_error = f"Invalid response body: {error}"
                elif response.status_code in RETRY_STATUS_CODES:
                    last_error = f"HTTP {response.status_code}: {response.text[:500]}"
                else:
                    raise SocrataError(
                        f"HTTP {response.status_code} for {params}: {response.text[:1000]}"
                    )
            if attempt < self.max_retries:
                wait = self._wait_seconds(attempt, response)
                logger.warning(
                    "Attempt %d/%d failed (%s); retrying in %.0f s",
                    attempt + 1,
                    self.max_retries + 1,
                    last_error,
                    wait,
                )
                self.sleep(wait)
        raise SocrataError(f"Giving up after {self.max_retries + 1} attempts: {last_error}")

    def count_rows(self, where: str) -> int:
        """Return ``count(*)`` for a SoQL filter."""
        result = self.get_json({"$select": "count(*)", "$where": where})
        try:
            return int(result[0]["count"])
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise SocrataError(f"Unexpected count(*) response: {result!r}") from error

    def iter_pages(
        self,
        where: str,
        columns: Sequence[str] = SELECTED_COLUMNS,
        page_size: int = DEFAULT_PAGE_SIZE,
        cache_dir: Path | None = None,
    ) -> Iterator[list[dict[str, Any]]]:
        """Yield pages of rows in a stable order (``$order=:id``).

        Parameters
        ----------
        cache_dir : Path, optional
            When given, each page is saved as JSON and reused on the next run
            with the same query, so local reruns do not download again.
        """
        if page_size <= 0:
            raise ValueError("page_size must be positive.")
        params = {"$select": ",".join(columns), "$where": where, "$order": STABLE_ORDER}
        # The dataset is part of the cache key: two datasets can share a query.
        page_cache = _page_cache_dir(cache_dir, {**params, "dataset": self.dataset_id}, page_size)
        offset = 0
        while True:
            page = _read_cached_page(page_cache, offset)
            if page is None:
                started = time.perf_counter()
                page = self.get_json({**params, "$limit": str(page_size), "$offset": str(offset)})
                if not isinstance(page, list):
                    raise SocrataError(f"Expected a list of rows, got {type(page).__name__}.")
                logger.info(
                    "Page at offset %d of %s: %d rows in %.1f s",
                    offset,
                    self.dataset_id,
                    len(page),
                    time.perf_counter() - started,
                )
                _write_cached_page(page_cache, offset, page)
            if page:
                yield page
            if len(page) < page_size:
                return
            offset += page_size


def _page_cache_dir(
    cache_dir: Path | None, params: dict[str, str], page_size: int
) -> Path | None:
    if cache_dir is None:
        return None
    key = json.dumps({**params, "page_size": page_size}, sort_keys=True)
    path = Path(cache_dir) / hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read_cached_page(page_cache: Path | None, offset: int) -> list[dict[str, Any]] | None:
    if page_cache is None:
        return None
    path = page_cache / f"page_{offset:09d}.json"
    if not path.exists():
        return None
    logger.info("Using cached page %s", path)
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _write_cached_page(
    page_cache: Path | None, offset: int, page: list[dict[str, Any]]
) -> None:
    if page_cache is None:
        return
    path = page_cache / f"page_{offset:09d}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(page, handle, ensure_ascii=False)
