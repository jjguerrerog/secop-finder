"""Fallback links (SPEC section 5, table of links), without network.

``tests/fixtures/link_rows.json`` holds real responses saved by
``scripts/fetch_link_fixtures.py``: rows of the processes dataset for six
example processes and their rows in the contracts and documents datasets.
Synthetic rows cover the cases that real data rarely shows (ties, bad domains).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from conftest import COLUMNS_PATH, FIXTURE_NOW, FIXTURES_DIR
from secop import links
from secop.client import CONTRACTS_DATASET
from secop.export import load_columns
from secop.pipeline import run_build
from secop.transform import Deduplicator, clean_row
from test_pipeline import FakeClient

OTHER_PHASE = "CO1.BDOS.11056379"
CONTRACT_A = "CO1.BDOS.11285291"
CONTRACT_B = "CO1.BDOS.11284628"
DOCUMENT = "CO1.BDOS.11320954"
ONLY_OTHER_FILES = "CO1.BDOS.11322112"
NO_ROWS = "CO1.BDOS.11322564"
DOCUMENTS_2026 = "dmgg-8hin"
DOCUMENTS_2025 = "h4m3-b4e2"
LOGIN_URL = "https://community.secop.gov.co/STS/Users/Login/Index?SkinName=CCE"
OTHER_DOMAIN_URL = "https://secop.gov.co.example.com/Public/Tendering/OpportunityDetail/Index?x=1"
FILE_URL = "https://community.secop.gov.co/Public/Archive/RetrieveFile/Index?DocumentId={}"
NOTICE_URL = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.{}"
PRIORITY = ("aviso de convocatoria", "pliego", "invitacion", "estudios previos", "estudio previo")


@pytest.fixture(scope="module")
def link_rows() -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / "link_rows.json").read_text(encoding="utf-8"))


def _support(link_rows: dict[str, Any], extra: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, list]:
    support = {k: list(v) for k, v in link_rows["datasets"].items()}
    for dataset, rows in (extra or {}).items():
        support.setdefault(dataset, []).extend(rows)
    return support


def _document(process: str, doc_id: int, name: str, uploaded: str, url: str | None = None) -> dict[str, Any]:
    return {
        "proceso": process,
        "id_documento": str(doc_id),
        "nombre_archivo": name,
        "fecha_carga": uploaded,
        "url_descarga_documento": {"url": url or FILE_URL.format(doc_id)},
    }


def _build(tmp_path: Path, config, rows, **client_kwargs) -> tuple[dict[str, Any], dict[str, dict], FakeClient]:
    client = FakeClient(rows, **client_kwargs)
    summary = run_build(config, tmp_path, client, FIXTURE_NOW, load_columns(COLUMNS_PATH), page_size=20)
    processes = json.loads((tmp_path / "processes.json").read_text(encoding="utf-8"))["processes"]
    return summary.status, {p["process_id"]: p for p in processes}, client


# --- Real examples, end to end ---------------------------------------------


def test_each_link_type_from_saved_responses(tmp_path, config, fixture_rows, link_rows) -> None:
    status, by_id, client = _build(
        tmp_path, config, fixture_rows + link_rows["processes"], support=_support(link_rows)
    )
    other = by_id[OTHER_PHASE]
    assert other["url_type"] == "other_phase"
    assert other["url"].startswith("https://community.secop.gov.co/Public/Tendering/OpportunityDetail/")
    assert other["phase"] is None  # the kept row is the newest one, without phase or link
    for process_id in (CONTRACT_A, CONTRACT_B):
        assert by_id[process_id]["url_type"] == "contract"
        assert "/OpportunityDetail/" in by_id[process_id]["url"]
    document = by_id[DOCUMENT]
    assert document["url_type"] == "document"
    assert document["document_name"] == "8. AVISO DE CONVOCATORIA PROCESO SA-SI-004-2026.pdf"
    assert document["url"].startswith("https://community.secop.gov.co/Public/Archive/RetrieveFile/")
    for process_id in (ONLY_OTHER_FILES, NO_ROWS):
        assert by_id[process_id]["url_type"] == "none"
        assert by_id[process_id]["url"] is None and by_id[process_id]["document_name"] is None
    # Fixture rows with their own link keep it.
    assert by_id["CO1.BDOS.11279010"]["url_type"] == "process"
    assert all(p["document_name"] is None for p in by_id.values() if p["url_type"] != "document")
    assert all((p["url"] is None) == (p["url_type"] == "none") for p in by_id.values())
    # Counts in status.json, in total and among current processes.
    assert sum(status["url_type_output"].values()) == status["output_processes"]
    assert sum(status["url_type_current"].values()) == status["set_a_current"]
    assert status["url_type_output"]["contract"] == 2 and status["url_type_output"]["document"] == 1
    assert status["url_type_current"]["other_phase"] >= 1
    assert status["without_url_output"] == status["url_type_output"]["none"]
    assert [(lk["step"], lk["dataset"], lk["ok"]) for lk in status["link_lookups"]] == [
        ("contract", CONTRACTS_DATASET, True),
        ("document", DOCUMENTS_2026, True),
        ("document", DOCUMENTS_2025, True),
    ]
    assert status["link_lookup_failures"] == []


def test_only_output_processes_without_link_are_queried(tmp_path, config, fixture_rows, link_rows) -> None:
    status, by_id, client = _build(
        tmp_path, config, fixture_rows + link_rows["processes"], support=_support(link_rows)
    )
    contract_ids = {i for dataset, ids in client.support_queries if dataset == CONTRACTS_DATASET for i in ids}
    document_ids = {i for dataset, ids in client.support_queries if dataset != CONTRACTS_DATASET for i in ids}
    assert contract_ids <= set(by_id)
    assert OTHER_PHASE not in contract_ids and "CO1.BDOS.11279010" not in contract_ids
    assert {CONTRACT_A, CONTRACT_B, DOCUMENT, NO_ROWS} <= contract_ids
    # Contracts found first: their processes are not looked up in documents.
    assert CONTRACT_A not in document_ids and DOCUMENT in document_ids
    assert document_ids == {p for p in contract_ids if by_id[p]["url_type"] in ("document", "none")}


def test_order_between_link_types(tmp_path, config, fixture_rows, link_rows) -> None:
    """A process with its own link, another phase, a contract and files keeps
    the first one in the order of SPEC section 5."""
    extra = {
        CONTRACTS_DATASET: [
            {"proceso_de_compra": OTHER_PHASE, "id_contrato": "CO1.PCCNTR.1", "urlproceso": {"url": NOTICE_URL.format(1)}},
            {"proceso_de_compra": "CO1.BDOS.11279010", "id_contrato": "CO1.PCCNTR.2", "urlproceso": {"url": NOTICE_URL.format(2)}},
        ],
        DOCUMENTS_2026: [
            _document(CONTRACT_A, 1, "Aviso de convocatoria.pdf", "2026-12-10T19:00:00.000"),
            _document(OTHER_PHASE, 2, "Pliego de condiciones.pdf", "2026-12-10T19:00:00.000"),
        ],
    }
    _, by_id, _ = _build(tmp_path, config, fixture_rows + link_rows["processes"], support=_support(link_rows, extra))
    assert by_id["CO1.BDOS.11279010"]["url_type"] == "process"
    assert by_id[OTHER_PHASE]["url_type"] == "other_phase"
    assert by_id[CONTRACT_A]["url_type"] == "contract"
    assert by_id[DOCUMENT]["url_type"] == "document"


def test_lookups_go_in_batches(tmp_path, config, fixture_rows, link_rows) -> None:
    client = FakeClient(fixture_rows + link_rows["processes"], support=_support(link_rows))
    run_build(
        config, tmp_path, client, FIXTURE_NOW, load_columns(COLUMNS_PATH), page_size=20, link_batch_size=2
    )
    contract_batches = [ids for dataset, ids in client.support_queries if dataset == CONTRACTS_DATASET]
    assert len(contract_batches) >= 3 and all(len(ids) <= 2 for ids in contract_batches)


def test_excel_and_csv_show_link_type_and_document(tmp_path, config, fixture_rows, link_rows) -> None:
    _build(tmp_path, config, fixture_rows + link_rows["processes"], support=_support(link_rows))
    sheet = openpyxl.load_workbook(tmp_path / "processes.xlsx")["Procesos"]
    headers = [c.value for c in sheet[1]]
    rows = {r[headers.index("Identificador")].value: r for r in sheet.iter_rows(min_row=2)}
    expected = {
        OTHER_PHASE: "Otra fase",
        CONTRACT_A: "Disponible",
        DOCUMENT: "Documento",
        NO_ROWS: "Sin enlace público",
        "CO1.BDOS.11279010": "Disponible",
    }
    for process_id, label in expected.items():
        cell = rows[process_id][headers.index("Enlace")]
        assert cell.value == label
        assert (cell.hyperlink is None) == (label == "Sin enlace público")
    assert rows[DOCUMENT][headers.index("Documento enlazado")].value.startswith("8. AVISO DE CONVOCATORIA")
    assert rows[CONTRACT_A][headers.index("Documento enlazado")].value is None


# --- Support dataset failures ------------------------------------------------


@pytest.mark.parametrize("failing", [CONTRACTS_DATASET, DOCUMENTS_2026, DOCUMENTS_2025])
def test_failed_support_dataset_still_writes_output(tmp_path, config, fixture_rows, link_rows, failing) -> None:
    status, by_id, _ = _build(
        tmp_path,
        config,
        fixture_rows + link_rows["processes"],
        support=_support(link_rows),
        failing=(failing,),
    )
    for name in ("processes.json", "processes.csv", "processes.xlsx", "config.json", "status.json"):
        assert (tmp_path / name).stat().st_size > 0
    saved = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert saved["link_lookup_failures"] == [
        {"step": "contract" if failing == CONTRACTS_DATASET else "document", "dataset": failing, "error": saved["link_lookup_failures"][0]["error"]}
    ]
    assert "simulated failure" in saved["link_lookup_failures"][0]["error"]
    assert [lk["dataset"] for lk in saved["link_lookups"] if not lk["ok"]] == [failing]
    # Other steps still work.
    assert by_id[OTHER_PHASE]["url_type"] == "other_phase"
    if failing == CONTRACTS_DATASET:
        # Without contracts, the next step applies: this process also has a useful file.
        assert by_id[CONTRACT_A]["url_type"] == "document"
        assert by_id[DOCUMENT]["url_type"] == "document"
    elif failing == DOCUMENTS_2026:
        assert by_id[CONTRACT_A]["url_type"] == "contract"
        assert by_id[DOCUMENT]["url_type"] == "none"
    else:
        assert by_id[DOCUMENT]["url_type"] == "document"

    from secop.report import build_report

    report = build_report(tmp_path, config)
    assert f"**Advertencia:** el conjunto `{failing}`" in report
    assert "FALLÓ" in report


def test_all_support_datasets_failing_still_writes_output(tmp_path, config, fixture_rows, link_rows) -> None:
    status, by_id, _ = _build(
        tmp_path,
        config,
        fixture_rows + link_rows["processes"],
        support=_support(link_rows),
        failing=(CONTRACTS_DATASET, DOCUMENTS_2026, DOCUMENTS_2025),
    )
    assert len(status["link_lookup_failures"]) == 3
    assert {by_id[p]["url_type"] for p in (CONTRACT_A, DOCUMENT, NO_ROWS)} == {"none"}
    assert by_id[OTHER_PHASE]["url_type"] == "other_phase"


def test_skip_link_lookups_queries_nothing(tmp_path, config, fixture_rows, link_rows) -> None:
    client = FakeClient(fixture_rows + link_rows["processes"], support=_support(link_rows))
    summary = run_build(
        config, tmp_path, client, FIXTURE_NOW, load_columns(COLUMNS_PATH), page_size=20, skip_link_lookups=True
    )
    assert client.support_queries == []
    assert all(lk["skipped"] for lk in summary.status["link_lookups"])
    assert summary.status["url_type_output"]["contract"] == summary.status["url_type_output"]["document"] == 0


# --- Validation of addresses in every step -----------------------------------


@pytest.mark.parametrize("bad_url", [LOGIN_URL, OTHER_DOMAIN_URL, "javascript:alert(1)", "http://example.com/x"])
def test_bad_addresses_are_rejected_in_every_step(bad_url) -> None:
    # 1. Own link.
    assert clean_row({"id_del_portafolio": "P1", "urlproceso": {"url": bad_url}})["url"] is None
    # 2. Other phase: a row with a bad link does not count.
    deduplicator = Deduplicator()
    deduplicator.add(clean_row({"id_del_portafolio": "P1", "id_del_proceso": "R1", "fecha_de_ultima_publicaci": "2026-12-01T00:00:00", "urlproceso": {"url": bad_url}}))
    deduplicator.add(clean_row({"id_del_portafolio": "P1", "id_del_proceso": "R2", "fecha_de_ultima_publicaci": "2026-12-02T00:00:00"}))
    assert deduplicator.other_phase_url("P1") is None
    # 3. Contract.
    assert links.choose_contract_url([{"urlproceso": {"url": bad_url}}]) is None
    # 4. Document.
    patterns = links.compile_priority(PRIORITY)
    assert links.choose_document([_document("P1", 1, "Pliego.pdf", "2026-12-01T19:00:00.000", bad_url)], patterns) is None


def test_contract_link_must_lead_to_opportunity_detail() -> None:
    other_page = "https://community.secop.gov.co/Public/Tendering/ContractNoticePhases/View?PPI=CO1.PPI.1"
    assert links.choose_contract_url([{"urlproceso": {"url": other_page}}]) is None
    assert links.choose_contract_url([{"urlproceso": other_page}, {"urlproceso": {"url": NOTICE_URL.format(7)}}]) == NOTICE_URL.format(7)


def test_other_phase_takes_the_most_recent_row_with_a_link() -> None:
    deduplicator = Deduplicator()
    rows = [
        ("R1", "2026-11-01T00:00:00", NOTICE_URL.format(1)),
        ("R2", "2026-11-20T00:00:00", NOTICE_URL.format(2)),
        ("R3", "2026-12-10T00:00:00", LOGIN_URL),
    ]
    for row_id, date, url in rows:
        deduplicator.add(clean_row({"id_del_portafolio": "P1", "id_del_proceso": row_id, "fecha_de_ultima_publicaci": date, "urlproceso": {"url": url}}))
    record = deduplicator.records["P1"]
    assert record["url"] is None  # kept row R3 has the login page
    links.apply_own_links([record], deduplicator.other_phase_url)
    assert (record["url_type"], record["url"]) == ("other_phase", NOTICE_URL.format(2))


# --- Choosing the useful file ------------------------------------------------


def test_file_name_normalization() -> None:
    assert links.normalize_file_name("02_Estudios-Previos.FINAL.pdf") == "02 estudios previos final pdf"
    assert links.normalize_file_name("INVITACIÓN_PÚBLICA") == "invitacion publica"


def test_document_chosen_by_priority_then_upload_date_then_id() -> None:
    patterns = links.compile_priority(PRIORITY)
    rows = [
        _document("P", 10, "Estudios_previos.pdf", "2026-12-12T19:00:00.000"),
        _document("P", 11, "INVITACION publica.pdf", "2026-12-01T19:00:00.000"),
        _document("P", 12, "invitación-ajustada.pdf", "2026-12-05T19:00:00.000"),
        _document("P", 13, "Factura.pdf", "2026-12-20T19:00:00.000"),
    ]
    # "invitacion" comes before "estudios previos"; between the two, the newest.
    assert links.choose_document(rows, patterns) == (FILE_URL.format(12), "invitación-ajustada.pdf")
    same_day = [
        _document("P", 20, "Pliego v1.pdf", "2026-12-05T19:00:00.000"),
        _document("P", 21, "Pliego v2.pdf", "2026-12-05T19:00:00.000"),
    ]
    assert links.choose_document(same_day, patterns)[1] == "Pliego v2.pdf"
    # A better phrase wins even if it is older.
    older = rows + [_document("P", 5, "Aviso de convocatoria.pdf", "2025-01-01T19:00:00.000")]
    assert links.choose_document(older, patterns)[1] == "Aviso de convocatoria.pdf"


def test_only_invoices_or_certificates_give_none() -> None:
    patterns = links.compile_priority(PRIORITY)
    rows = [
        _document("P", 1, "FACTURA ELECTRONICA 123.pdf", "2026-12-01T19:00:00.000"),
        _document("P", 2, "CERTIFICADO DE DISPONIBILIDAD PRESUPUESTAL.pdf", "2026-12-01T19:00:00.000"),
        _document("P", 3, "Poliza de cumplimiento.pdf", "2026-12-01T19:00:00.000"),
    ]
    assert links.choose_document(rows, patterns) is None


def test_priority_phrases_follow_word_rules() -> None:
    """Section 4 rules: whole words unless the phrase ends with '*'."""
    patterns = links.compile_priority(["pliego", "estudio previo"])
    assert links.document_rank("PLIEGO DE CONDICIONES.pdf", patterns) == 0
    assert links.document_rank("PROYECTO DE PLIEGOS.pdf", patterns) is None
    assert links.document_rank("ESTUDIOS PREVIOS.pdf", patterns) is None
    assert links.document_rank("subpliego.pdf", patterns) is None
    assert links.document_rank("PROYECTO DE PLIEGOS.pdf", links.compile_priority(["pliego*"])) == 0


# --- config.json -------------------------------------------------------------


def test_config_json_has_searches_synonyms_columns_and_documents(tmp_path, config, fixture_rows) -> None:
    _build(tmp_path, config, fixture_rows)
    published = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in published["searches"]] == [s.id for s in config.searches]
    hydrology = published["searches"][0]
    assert hydrology["include"] == list(config.searches[0].include)
    assert hydrology["ignore_phrases"] == ["gato hidraulic*"]
    assert published["synonyms"] == [list(g) for g in config.synonyms]
    water = next(s for s in published["searches"] if s["id"] == "water_supply")
    assert {"term": "sistema de abastecimiento de agua", "source": "acueducto*"} in water["synonym_terms"]
    assert published["columns"] == json.loads(COLUMNS_PATH.read_text(encoding="utf-8"))
    assert published["document_datasets"] == list(config.document_datasets) == [DOCUMENTS_2026, DOCUMENTS_2025]
    assert published["document_priority"] == list(config.document_priority)
    assert published["source"]["license"] == "CC BY-SA 4.0"
