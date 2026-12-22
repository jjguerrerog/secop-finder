"""Download real rows used by the offline tests into ``tests/fixtures/secop_rows.json``.

Run once, from the repository root, when the fixtures need refreshing:

    PYTHONPATH=src python scripts/fetch_fixtures.py

Tests never call the network; they read the saved file. Groups are labeled so
each test can pick the rows it needs. Changing this file changes the fixtures,
which may change test expectations: review the diff before committing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from pathlib import Path

from secop.client import SELECTED_COLUMNS, SocrataClient, soql_string

logger = logging.getLogger("fetch_fixtures")

DEFAULT_OUTPUT = Path("tests/fixtures/secop_rows.json")
EXCLUDED = "modalidad_de_contratacion not in ('Contratación régimen especial', 'Contratación directa')"

# (label, extra SoQL condition, limit)
GROUPS: tuple[tuple[str, str, int], ...] = (
    ("cma_007_2026", "referencia_del_proceso like 'CMA-007-2026%'", 50),
    ("car_cm_012_2026", "referencia_del_proceso like 'CAR-CM-012-2026%'", 50),
    ("title_hidrolog", "upper(nombre_del_procedimiento) like '%HIDROLOG%' AND fecha_de_publicacion_del >= '2026-06-01T00:00:00'", 8),
    ("title_hidrolog_accent", "upper(nombre_del_procedimiento) like '%HIDROLÓG%' AND fecha_de_publicacion_del >= '2025-01-01T00:00:00'", 4),
    ("text_hidrocarburo", "upper(descripci_n_del_procedimiento) like '%HIDROCARBURO%' AND upper(descripci_n_del_procedimiento) like '%HIDRAULIC%'", 3),
    ("text_gato_hidraulico", "upper(descripci_n_del_procedimiento) like '%GATO HIDR%'", 3),
    ("title_inundacion", "upper(nombre_del_procedimiento) like '%INUNDACI%' AND fecha_de_publicacion_del >= '2026-01-01T00:00:00'", 6),
    ("title_acueducto", "upper(nombre_del_procedimiento) like '%ACUEDUCTO%' AND fecha_de_publicacion_del >= '2026-06-01T00:00:00'", 6),
    ("open_published", "estado_del_procedimiento = 'Publicado' AND fecha_de_recepcion_de > {now}", 10),
    ("future_deadline_not_published", "estado_del_procedimiento in ('Borrador', 'Cancelado', 'En aprobación', 'Evaluación', 'Suspendido') AND fecha_de_recepcion_de > {now}", 10),
    ("published_no_deadline", "estado_del_procedimiento = 'Publicado' AND fecha_de_recepcion_de is null AND fecha_de_publicacion_del >= '2026-11-25T00:00:00'", 6),
    ("published_no_deadline_old", "estado_del_procedimiento = 'Publicado' AND fecha_de_recepcion_de is null AND fecha_de_publicacion_del < '2026-10-01T00:00:00' AND fecha_de_publicacion_del >= '2025-01-01T00:00:00'", 3),
    ("login_url_no_phase", "fase is null AND fecha_de_publicacion_del >= '2026-12-01T00:00:00'", 3),
    ("missing_published_at", "fecha_de_publicacion_del is null AND fecha_de_recepcion_de > {now}", 3),
    ("reference_numeric_suffix", "referencia_del_proceso like '%(26)'", 2),
)


def fetch_groups(client: SocrataClient, now_local: dt.datetime) -> dict[str, list[dict]]:
    now_literal = soql_string(now_local.strftime("%Y-%m-%dT%H:%M:%S"))
    groups: dict[str, list[dict]] = {}
    for label, condition, limit in GROUPS:
        where = f"{EXCLUDED} AND {condition.format(now=now_literal)}"
        rows = client.get_json(
            {
                "$select": ",".join(SELECTED_COLUMNS),
                "$where": where,
                "$order": ":id",
                "$limit": str(limit),
            }
        )
        logger.info("%s: %d rows", label, len(rows))
        groups[label] = rows
    return groups


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--now", type=dt.datetime.fromisoformat, required=True, help="Colombia time")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    client = SocrataClient()
    groups = fetch_groups(client, args.now)
    payload = {
        "fetched_with_now": args.now.isoformat(),
        "source": "https://www.datos.gov.co/resource/p6dx-8zbt.json",
        "source_last_modified": client.last_modified,
        "license": "CC BY-SA 4.0 - Agencia Nacional de Contratación Pública, Colombia Compra Eficiente",
        "groups": groups,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("Wrote %s", args.output)


if __name__ == "__main__":
    main()
