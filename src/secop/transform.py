"""Cleaning, deduplication and computed deadline status (SPEC sections 3.2 and 5).

All functions are pure: no network, no disk. Dates from the source are naive
and already in Colombia time (SPEC 3.2, point 11); they are parsed without any
conversion and compared against a naive "now" in ``America/Bogota``.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from secop.matching import normalize_text, strip_unspsc_prefix

BOGOTA_TZ = ZoneInfo("America/Bogota")
PUBLISHED_STATUS = "Publicado"
RECENT_NO_DEADLINE_DAYS = 30
ALLOWED_URL_DOMAIN = "secop.gov.co"
LOGIN_PATH_MARKER = "/sts/users/login"

# SPEC 3.2, point 8, compared after normalize_text().
FILLER_VALUES = frozenset(
    {"no definido", "no defenido", "no adjudicado", "no aplica", "no especificado"}
)
# SPEC section 5: an empty or filler modality is kept with this label.
NO_MODALITY = "Sin modalidad informada"

RECORD_TYPE_INFORMATION_REQUEST = "information_request"
RECORD_TYPE_UNDETERMINED = "undetermined"
RECORD_TYPE_TENDER = "tender"
RECORD_TYPES = (RECORD_TYPE_TENDER, RECORD_TYPE_INFORMATION_REQUEST, RECORD_TYPE_UNDETERMINED)

DEADLINE_OPEN = "open"
DEADLINE_NO_DEADLINE = "no_deadline"
DEADLINE_CLOSED = "closed"
DEADLINE_STATUSES = (DEADLINE_OPEN, DEADLINE_NO_DEADLINE, DEADLINE_CLOSED)

NUMERIC_TAIL = re.compile(r"(\d+)$")

# Internal keys used during processing and dropped on export.
ROW_ID_KEY = "_row_id"


def now_in_bogota() -> dt.datetime:
    """Current time in Colombia as a naive datetime, comparable with source dates."""
    return dt.datetime.now(BOGOTA_TZ).replace(tzinfo=None, microsecond=0)


def clean_text(value: Any) -> str | None:
    """Strip whitespace; turn empty strings and filler values into ``None``."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or normalize_text(text) in FILLER_VALUES:
        return None
    return text


def parse_source_datetime(value: Any) -> dt.datetime | None:
    """Parse a Socrata floating timestamp without changing its time zone.

    ``"2026-12-16T17:46:03.579"`` becomes ``datetime(2026, 12, 16, 17, 46, 3)``;
    fractions of a second are dropped.
    """
    text = clean_text(value)
    if text is None:
        return None
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed.replace(tzinfo=None, microsecond=0)


def parse_number(value: Any) -> int | float | None:
    """Parse a numeric text; integral values become ``int``."""
    text = clean_text(value)
    if text is None:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number.is_integer() else number


def parse_amount(value: Any) -> int | float | None:
    """Parse a money amount. SPEC section 5: 0 means the source did not report
    it, so it becomes ``None`` (empty cell; no amount on the page)."""
    number = parse_number(value)
    return None if number == 0 else number


def parse_unspsc_codes(principal: Any, additional: Any) -> list[str]:
    """Main code first, then additional ones; ``V1.`` removed, no duplicates."""
    codes: list[str] = []
    for raw in (principal, additional):
        text = clean_text(raw)
        if text is None:
            continue
        for part in text.split(","):
            code = strip_unspsc_prefix(part)
            if code and code not in codes:
                codes.append(code)
    return codes


def extract_url(value: Any) -> str | None:
    """Return ``urlproceso.url``, or ``None`` for the login page or other domains."""
    url = value.get("url") if isinstance(value, Mapping) else value
    url = clean_text(url)
    if url is None:
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        return None
    if host != ALLOWED_URL_DOMAIN and not host.endswith("." + ALLOWED_URL_DOMAIN):
        return None
    if parsed.path.lower().startswith(LOGIN_PATH_MARKER):
        return None
    return url


def split_trailing_parenthetical(text: str) -> tuple[str, str] | None:
    """Split ``"A (B (C))"`` into ``("A", "B (C)")``, honoring nested parentheses.

    Returns ``None`` when the text does not end with a balanced parenthetical.
    """
    stripped = text.rstrip()
    if not stripped.endswith(")"):
        return None
    depth = 0
    for index in range(len(stripped) - 1, -1, -1):
        char = stripped[index]
        if char == ")":
            depth += 1
        elif char == "(":
            depth -= 1
            if depth == 0:
                return stripped[:index].rstrip(), stripped[index + 1 : -1]
    return None


def strip_phase_suffix(reference: str | None, phase_names: frozenset[str]) -> str | None:
    """Remove trailing ``" (<phase>)"`` suffixes from a process reference.

    Only parentheticals whose content is a known phase name (normalized) are
    removed, so references such as ``"SA-12 (26)"`` stay intact. Repeated and
    nested suffixes are handled: ``"X (Manifestación de interés (Menor
    Cuantía)) (Presentación de oferta)"`` becomes ``"X"``.
    """
    if reference is None:
        return None
    result = reference
    while True:
        parts = split_trailing_parenthetical(result)
        if parts is None or not parts[0] or normalize_text(parts[1]) not in phase_names:
            return result
        result = parts[0]


def clean_modality(value: Any) -> str:
    """Modality text, or :data:`NO_MODALITY` when empty or a filler value."""
    return clean_text(value) or NO_MODALITY


def compute_record_type(
    modality: str | None, record_types: Mapping[str, Iterable[str]]
) -> str:
    """``information_request``, ``undetermined`` or ``tender`` (SPEC section 5).

    Modality lists come from ``defaults.record_types`` in ``searches.yml`` and
    are compared after :func:`normalize_text`. No modality name lives in code.
    """
    if modality is None or modality == NO_MODALITY:
        return RECORD_TYPE_UNDETERMINED
    normalized = normalize_text(modality)
    for record_type in (RECORD_TYPE_INFORMATION_REQUEST, RECORD_TYPE_UNDETERMINED):
        if normalized in {normalize_text(m) for m in record_types.get(record_type, ())}:
            return record_type
    return RECORD_TYPE_TENDER


def row_sort_number(row_id: str | None) -> int:
    """Numeric tail of ``id_del_proceso`` (``CO1.REQ.11525887`` → 11525887), for ties."""
    if not row_id:
        return -1
    match = NUMERIC_TAIL.search(row_id)
    return int(match.group(1)) if match else -1


def clean_row(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Map one source row to the output columns of SPEC section 5.

    ``reference`` and ``title`` keep the phase suffix here; it is removed after
    all phase names are known (:func:`strip_phase_suffixes`). ``record_type``,
    ``deadline_status`` and ``matched_searches`` are filled later.
    """
    portfolio_id = clean_text(raw.get("id_del_portafolio"))
    row_id = clean_text(raw.get("id_del_proceso"))
    return {
        "process_id": portfolio_id or row_id,
        "reference": clean_text(raw.get("referencia_del_proceso")),
        "record_type": None,
        "entity": clean_text(raw.get("entidad")),
        "entity_tax_id": clean_text(raw.get("nit_entidad")),
        "department": clean_text(raw.get("departamento_entidad")),
        "city": clean_text(raw.get("ciudad_entidad")),
        "title": clean_text(raw.get("nombre_del_procedimiento")),
        "description": clean_text(raw.get("descripci_n_del_procedimiento")),
        "modality": clean_modality(raw.get("modalidad_de_contratacion")),
        "contract_type": clean_text(raw.get("tipo_de_contrato")),
        "phase": clean_text(raw.get("fase")),
        "status": clean_text(raw.get("estado_del_procedimiento")),
        "base_price": parse_amount(raw.get("precio_base")),
        "published_at": parse_source_datetime(raw.get("fecha_de_publicacion_del")),
        "last_published_at": parse_source_datetime(raw.get("fecha_de_ultima_publicaci")),
        "deadline_at": parse_source_datetime(raw.get("fecha_de_recepcion_de")),
        "deadline_status": None,
        "unspsc_codes": parse_unspsc_codes(
            raw.get("codigo_principal_de_categoria"), raw.get("categorias_adicionales")
        ),
        "awarded_supplier": clean_text(raw.get("nombre_del_proveedor")),
        "awarded_value": parse_amount(raw.get("valor_total_adjudicacion")),
        "matched_searches": [],
        "url": extract_url(raw.get("urlproceso")),
        "url_type": None,
        "document_name": None,
        ROW_ID_KEY: row_id,
    }


def _recency_key(record: Mapping[str, Any]) -> tuple[dt.datetime, dt.datetime, int]:
    return (
        record["last_published_at"] or dt.datetime.min,
        record["published_at"] or dt.datetime.min,
        row_sort_number(record.get(ROW_ID_KEY)),
    )


class Deduplicator:
    """Keep one record per ``process_id``: the most recent ``last_published_at``.

    Ties fall back to ``published_at`` and then to the numeric part of
    ``id_del_proceso``. Records without any identifier are dropped and counted.
    Built incrementally so pages can be processed as they arrive.

    ``latest_urls`` keeps, for each process, the valid ``url`` of its most
    recent row that has one, even if that row is not the one kept. It feeds
    the ``other_phase`` link (SPEC section 5, table of links).
    """

    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}
        self.latest_urls: dict[str, tuple[tuple[dt.datetime, dt.datetime, int], str]] = {}
        self.phase_names: set[str] = set()
        self.rows_seen = 0
        self.rows_without_id = 0

    def add(self, record: dict[str, Any]) -> None:
        self.rows_seen += 1
        if record["phase"]:
            self.phase_names.add(normalize_text(record["phase"]))
        key = record["process_id"]
        if key is None:
            self.rows_without_id += 1
            return
        recency = _recency_key(record)
        if record["url"]:
            latest = self.latest_urls.get(key)
            if latest is None or recency > latest[0]:
                self.latest_urls[key] = (recency, record["url"])
        current = self.records.get(key)
        if current is None or recency > _recency_key(current):
            self.records[key] = record

    def other_phase_url(self, process_id: str) -> str | None:
        """Most recent valid ``url`` among all rows of ``process_id``."""
        latest = self.latest_urls.get(process_id)
        return latest[1] if latest else None


def deduplicate(records: Iterable[dict[str, Any]]) -> Deduplicator:
    """Convenience wrapper around :class:`Deduplicator`."""
    deduplicator = Deduplicator()
    for record in records:
        deduplicator.add(record)
    return deduplicator


def strip_phase_suffixes(
    records: Iterable[dict[str, Any]], phase_names: Iterable[str]
) -> None:
    """Remove phase suffixes from ``reference`` and ``title`` in place
    (see :func:`strip_phase_suffix`)."""
    known = frozenset(normalize_text(p) for p in phase_names if p)
    for record in records:
        record["reference"] = strip_phase_suffix(record["reference"], known)
        record["title"] = strip_phase_suffix(record["title"], known)


def compute_deadline_status(
    status: str | None, deadline_at: dt.datetime | None, now_local: dt.datetime
) -> str:
    """``open``, ``no_deadline`` or ``closed`` (SPEC section 5)."""
    if status != PUBLISHED_STATUS:
        return DEADLINE_CLOSED
    if deadline_at is None:
        return DEADLINE_NO_DEADLINE
    return DEADLINE_OPEN if deadline_at > now_local else DEADLINE_CLOSED


def is_current(record: Mapping[str, Any], now_local: dt.datetime) -> bool:
    """Set A membership: ``open``, or ``no_deadline`` published in the last 30 days."""
    if record["deadline_status"] == DEADLINE_OPEN:
        return True
    if record["deadline_status"] == DEADLINE_NO_DEADLINE:
        published_at = record["published_at"]
        cutoff = now_local - dt.timedelta(days=RECENT_NO_DEADLINE_DAYS)
        return published_at is not None and published_at >= cutoff
    return False


def is_published_since(record: Mapping[str, Any], published_since: dt.date) -> bool:
    """True when ``published_at`` is on or after ``published_since``."""
    published_at = record["published_at"]
    return published_at is not None and published_at.date() >= published_since
