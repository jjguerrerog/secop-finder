"""Download saved responses for the offline link tests into ``tests/fixtures/link_rows.json``.

Run from the repository root when the examples need refreshing:

    PYTHONPATH=src python scripts/fetch_link_fixtures.py --now 2026-12-22T17:30:00

For each example process it saves every row of the processes dataset and its
rows in the contracts and documents datasets (metadata only; files are never
downloaded). Tests never call the network. Review the diff before committing:
changing the examples may change test expectations.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from pathlib import Path

from secop.client import CONTRACTS_DATASET, SELECTED_COLUMNS, SocrataClient, soql_string
from secop.links import CONTRACT_COLUMNS, DOCUMENT_COLUMNS

logger = logging.getLogger("fetch_link_fixtures")

DEFAULT_OUTPUT = Path("tests/fixtures/link_rows.json")
DOCUMENT_DATASETS = ("dmgg-8hin", "h4m3-b4e2")
# Extra file metadata used by the page ("Ver documentos").
DOCUMENT_EXTRA_COLUMNS = ("extensi_n", "tamanno_archivo")

# Example processes, all current and without their own link on 2026-12-22.
EXAMPLES: dict[str, str] = {
    "CO1.BDOS.11056379": "other_phase: the latest row has no link; an older phase has one",
    "CO1.BDOS.11285291": "contract: the contracts dataset links to OpportunityDetail",
    "CO1.BDOS.11284628": "contract: the contracts dataset links to OpportunityDetail",
    "CO1.BDOS.11320954": "document: several useful files; 'aviso de convocatoria' wins",
    "CO1.BDOS.11322112": "none: files exist but none matches document_priority",
    "CO1.BDOS.11322564": "none: no rows in any support dataset",
}


def in_clause(field: str, ids: list[str]) -> str:
    return f"{field} in ({', '.join(soql_string(i) for i in ids)})"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--now", type=dt.datetime.fromisoformat, required=True, help="Colombia time")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ids = sorted(EXAMPLES)
    client = SocrataClient()
    processes = client.get_json(
        {
            "$select": ",".join(SELECTED_COLUMNS),
            "$where": in_clause("id_del_portafolio", ids),
            "$order": ":id",
            "$limit": "1000",
        }
    )
    datasets = {
        CONTRACTS_DATASET: client.for_dataset(CONTRACTS_DATASET).get_json(
            {
                "$select": ",".join(CONTRACT_COLUMNS),
                "$where": in_clause("proceso_de_compra", ids),
                "$order": ":id",
                "$limit": "1000",
            }
        )
    }
    for dataset in DOCUMENT_DATASETS:
        datasets[dataset] = client.for_dataset(dataset).get_json(
            {
                "$select": ",".join(DOCUMENT_COLUMNS + DOCUMENT_EXTRA_COLUMNS),
                "$where": in_clause("proceso", ids),
                "$order": ":id",
                "$limit": "5000",
            }
        )
    for name, rows in [("processes", processes), *datasets.items()]:
        logger.info("%s: %d rows", name, len(rows))
    payload = {
        "description": "Respuestas reales guardadas para las pruebas de enlaces (SPEC sección 5).",
        "fetched_with_now": args.now.isoformat(),
        "license": "CC BY-SA 4.0 - Agencia Nacional de Contratación Pública, Colombia Compra Eficiente",
        "examples": EXAMPLES,
        "processes": processes,
        "datasets": datasets,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("Wrote %s", args.output)


if __name__ == "__main__":
    main()
