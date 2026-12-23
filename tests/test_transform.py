"""Cleaning, deduplication and deadline status on real rows (SPEC 3.2 and 5)."""

from __future__ import annotations

import datetime as dt

import pytest

from conftest import FIXTURE_NOW
from secop.transform import (
    DEADLINE_CLOSED,
    DEADLINE_NO_DEADLINE,
    DEADLINE_OPEN,
    NO_MODALITY,
    RECORD_TYPE_INFORMATION_REQUEST,
    RECORD_TYPE_TENDER,
    RECORD_TYPE_UNDETERMINED,
    clean_modality,
    clean_row,
    compute_record_type,
    clean_text,
    compute_deadline_status,
    deduplicate,
    extract_url,
    is_current,
    parse_amount,
    parse_number,
    parse_source_datetime,
    parse_unspsc_codes,
    split_trailing_parenthetical,
    strip_phase_suffix,
    strip_phase_suffixes,
)

PHASES = frozenset(
    {
        "presentacion de oferta",
        "presentacion de observaciones",
        "manifestacion de interes (menor cuantia)",
        "fase de seleccion (presentacion de ofertas)",
    }
)


def _deduplicated(rows):
    deduplicator = deduplicate(clean_row(r) for r in rows)
    strip_phase_suffixes(deduplicator.records.values(), deduplicator.phase_names)
    return deduplicator


@pytest.mark.parametrize(
    "value",
    ["No Definido", "No definido", "No Defenido", "No Adjudicado", "No Aplica", "No Especificado", "  ", "", None],
)
def test_filler_values_become_empty(value) -> None:
    assert clean_text(value) is None


def test_other_text_is_kept() -> None:
    assert clean_text("  Bogotá ") == "Bogotá"


@pytest.mark.parametrize("value", [None, "", "No Definido", "No Especificado"])
def test_missing_modality_gets_label(value) -> None:
    assert clean_modality(value) == NO_MODALITY == "Sin modalidad informada"


RECORD_TYPES_CONFIG = {
    "information_request": ("Solicitud de información a los Proveedores",),
    "undetermined": ("Subasta de prueba",),
}


@pytest.mark.parametrize(
    ("modality", "expected"),
    [
        ("Solicitud de información a los Proveedores", RECORD_TYPE_INFORMATION_REQUEST),
        ("SOLICITUD DE INFORMACION A LOS PROVEEDORES", RECORD_TYPE_INFORMATION_REQUEST),
        ("Subasta de prueba", RECORD_TYPE_UNDETERMINED),
        (NO_MODALITY, RECORD_TYPE_UNDETERMINED),
        (None, RECORD_TYPE_UNDETERMINED),
        ("Licitación pública", RECORD_TYPE_TENDER),
    ],
)
def test_record_type(modality, expected) -> None:
    assert compute_record_type(modality, RECORD_TYPES_CONFIG) == expected


def test_record_type_without_config_lists() -> None:
    assert compute_record_type("Subasta de prueba", {}) == RECORD_TYPE_TENDER
    assert compute_record_type(NO_MODALITY, {}) == RECORD_TYPE_UNDETERMINED


def test_fixture_modalities_and_contract_types(fixture_rows) -> None:
    records = [clean_row(r) for r in fixture_rows]
    assert all(r["modality"] for r in records)
    assert sum(r["modality"] == NO_MODALITY for r in records) == sum(
        r.get("modalidad_de_contratacion") == "No Definido" for r in fixture_rows
    )
    assert not any(r["contract_type"] == "No Especificado" for r in records)


def test_dates_are_not_converted() -> None:
    """SPEC 3.2 point 11: source dates are already Colombia time."""
    assert parse_source_datetime("2026-12-16T17:46:03.579") == dt.datetime(2026, 12, 16, 17, 46, 3)
    assert parse_source_datetime(None) is None
    assert parse_source_datetime("not a date") is None


def test_numbers() -> None:
    assert parse_number("150000000") == 150000000
    assert parse_number("1234.5") == 1234.5
    assert parse_number("No Definido") is None
    assert parse_number("0") == 0


@pytest.mark.parametrize("value", ["0", "0.0", " 0 ", None, "No Definido"])
def test_zero_or_missing_amount_is_empty(value) -> None:
    """SPEC section 5: 0 in base_price or awarded_value means "not reported"."""
    assert parse_amount(value) is None


def test_zero_amounts_are_stored_empty() -> None:
    record = clean_row({"id_del_portafolio": "CO1.BDOS.1", "precio_base": "0", "valor_total_adjudicacion": "0"})
    assert record["base_price"] is None
    assert record["awarded_value"] is None
    record = clean_row({"id_del_portafolio": "CO1.BDOS.2", "precio_base": "1500", "valor_total_adjudicacion": "1200.5"})
    assert (record["base_price"], record["awarded_value"]) == (1500, 1200.5)


def test_unspsc_codes_without_prefix_and_duplicates() -> None:
    assert parse_unspsc_codes("V1.81101500", "V1.81101500,V1.77101700") == ["81101500", "77101700"]
    assert parse_unspsc_codes("V1.81101500", "No definido") == ["81101500"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ({"url": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.1"},
         "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.1"),
        ({"url": "https://community.secop.gov.co/STS/Users/Login/Index?SkinName=CCE"}, None),
        ({"url": "https://evil.example.com/secop.gov.co"}, None),
        ({"url": "javascript:alert(1)"}, None),
        (None, None),
    ],
)
def test_extract_url(value, expected) -> None:
    assert extract_url(value) == expected


def test_split_trailing_parenthetical_nested() -> None:
    assert split_trailing_parenthetical("A (B (C))") == ("A", "B (C)")
    assert split_trailing_parenthetical("A") is None
    assert split_trailing_parenthetical("A B)") is None


@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        ("CMA-007-2026 (Presentación de oferta)", "CMA-007-2026"),
        ("CMA-007-2026", "CMA-007-2026"),
        ("SAMC-002-2026 (Manifestación de interés (Menor Cuantía)) (Presentación de oferta)", "SAMC-002-2026"),
        ("70007860 (Fase de Selección (Presentación de ofertas))", "70007860"),
        ("RH200.7.4.12 (26)", "RH200.7.4.12 (26)"),
        ("(Presentación de oferta)", "(Presentación de oferta)"),
    ],
)
def test_strip_phase_suffix(reference: str, expected: str) -> None:
    assert strip_phase_suffix(reference, PHASES) == expected


def test_title_loses_phase_suffix_with_same_rule() -> None:
    records = [
        {"reference": "CMA-1 (Presentación de oferta)", "title": "Estudio de la cuenca (Presentación de oferta)"},
        {"reference": "X", "title": "Obra (26)"},
        {"reference": "Y", "title": None},
    ]
    strip_phase_suffixes(records, ["Presentación de oferta"])
    assert [r["title"] for r in records] == ["Estudio de la cuenca", "Obra (26)", None]
    assert records[0]["reference"] == "CMA-1"


def test_fixture_references_lose_phase_suffix(fixture_groups) -> None:
    deduplicator = _deduplicated(fixture_groups["title_inundacion"] + fixture_groups["reference_numeric_suffix"])
    references = {r["process_id"]: r["reference"] for r in deduplicator.records.values()}
    assert references["CO1.BDOS.10126040"] == "SAMC-002-2026"
    assert references["CO1.BDOS.11280837"] == "RH200.7.4.12 (26)"


@pytest.mark.parametrize(
    ("status", "deadline", "expected"),
    [
        ("Publicado", dt.datetime(2026, 12, 30, 9), DEADLINE_OPEN),
        ("Publicado", None, DEADLINE_NO_DEADLINE),
        ("Publicado", dt.datetime(2026, 12, 22, 6, 0, 0), DEADLINE_CLOSED),
        ("Borrador", dt.datetime(2027, 1, 18), DEADLINE_CLOSED),
        ("Cancelado", dt.datetime(2027, 1, 18), DEADLINE_CLOSED),
        ("En aprobación", dt.datetime(2027, 1, 18), DEADLINE_CLOSED),
        ("Evaluación", dt.datetime(2027, 1, 18), DEADLINE_CLOSED),
        ("Abierto", dt.datetime(2027, 1, 18), DEADLINE_CLOSED),
        ("Cancelado", None, DEADLINE_CLOSED),
    ],
)
def test_deadline_status(status, deadline, expected) -> None:
    assert compute_deadline_status(status, deadline, FIXTURE_NOW) == expected


def test_cma_007_2026_is_one_row_in_offer_phase(fixture_groups) -> None:
    """SPEC §10: CO1.BDOS.11279010 appears in two phases and ends as one row."""
    rows = fixture_groups["cma_007_2026"]
    assert sum(r["id_del_portafolio"] == "CO1.BDOS.11279010" for r in rows) == 2
    deduplicator = _deduplicated(rows)
    record = deduplicator.records["CO1.BDOS.11279010"]
    assert record["phase"] == "Presentación de oferta"
    assert record["reference"] == "CMA-007-2026"
    assert record["entity"] == "MUNICIPIO DE UBATE"
    # Six entities use the same reference in competitive modalities (a seventh is
    # "Contratación régimen especial" and is filtered out); they must not be merged.
    assert len({r["id_del_portafolio"] for r in rows}) == len(deduplicator.records) == 6


def test_car_cm_012_2026_takes_status_of_latest_phase(fixture_groups) -> None:
    """SPEC 3.2 point 12 and §10: deduplicate before computing the status.

    With a "now" before the deadline, the older phase alone ("Publicado") would
    look open. The latest phase is "Evaluación", so the process is closed.
    """
    rows = fixture_groups["car_cm_012_2026"]
    before_deadline = dt.datetime(2026, 12, 10, 12, 0, 0)
    older_phase = next(r for r in rows if r["estado_del_procedimiento"] == "Publicado")
    older = clean_row(older_phase)
    assert compute_deadline_status(older["status"], older["deadline_at"], before_deadline) == DEADLINE_OPEN

    deduplicator = _deduplicated(rows)
    assert len(deduplicator.records) == 1
    record = deduplicator.records["CO1.BDOS.11231610"]
    assert record["status"] == "Evaluación"
    assert compute_deadline_status(record["status"], record["deadline_at"], before_deadline) == DEADLINE_CLOSED


def test_dates_match_source_without_shift(fixture_groups) -> None:
    """SPEC §10: published and deadline dates equal the source fields (no 5-hour shift)."""
    raw = next(
        r for r in fixture_groups["cma_007_2026"] if r["id_del_proceso"] == "CO1.REQ.11525887"
    )
    record = clean_row(raw)
    assert record["published_at"] == dt.datetime(2026, 12, 16, 17, 46, 3)
    assert record["deadline_at"] == dt.datetime(2026, 12, 30, 9, 0, 0)


def test_no_cancelled_draft_or_past_deadline_is_open(fixture_rows) -> None:
    """SPEC §10: nothing cancelled, in draft or with a past deadline is open."""
    deduplicator = _deduplicated(fixture_rows)
    for record in deduplicator.records.values():
        status = compute_deadline_status(record["status"], record["deadline_at"], FIXTURE_NOW)
        if status == DEADLINE_OPEN:
            assert record["status"] == "Publicado"
            assert record["deadline_at"] > FIXTURE_NOW
        if record["status"] in {"Cancelado", "Borrador", "En aprobación", "Evaluación"}:
            assert status == DEADLINE_CLOSED


def test_rows_without_deadline_are_kept_apart(fixture_groups) -> None:
    """SPEC §10: processes without deadline are separate and do not disappear."""
    deduplicator = _deduplicated(fixture_groups["published_no_deadline"] + fixture_groups["published_no_deadline_old"])
    statuses = []
    for record in deduplicator.records.values():
        record["deadline_status"] = compute_deadline_status(record["status"], record["deadline_at"], FIXTURE_NOW)
        statuses.append((record["deadline_status"], is_current(record, FIXTURE_NOW)))
    assert all(s == DEADLINE_NO_DEADLINE for s, _ in statuses)
    # Published on 2026-12-04: inside the 30-day window. Published 2026-05-27: outside.
    assert sum(current for _, current in statuses) == 6
    assert len(statuses) == 7


def test_login_url_becomes_empty(fixture_groups) -> None:
    for raw in fixture_groups["login_url_no_phase"]:
        assert "Login" in raw["urlproceso"]["url"]
        assert clean_row(raw)["url"] is None
