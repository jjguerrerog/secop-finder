"""Command line: ``python -m secop.cli build --output site/data``.

Run from the repository root with ``PYTHONPATH=src`` (see README).
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import sys
from pathlib import Path

from secop.client import DEFAULT_PAGE_SIZE, SocrataClient, SocrataError
from secop.config import ConfigError, load_config
from secop.export import ColumnsError, load_columns
from secop.pipeline import run_build
from secop.report import (
    DEFAULT_COMPARE_SAMPLE_SIZE,
    DEFAULT_SAMPLE_SIZE,
    DEFAULT_SEED,
    build_report,
)
from secop.transform import now_in_bogota

logger = logging.getLogger("secop")

DEFAULT_CONFIG_PATH = Path("config/searches.yml")
DEFAULT_COLUMNS_PATH = Path("config/columns.json")
APP_TOKEN_ENV_VAR = "SOCRATA_APP_TOKEN"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="secop", description="Pipeline del buscador SECOP II")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--columns", type=Path, default=DEFAULT_COLUMNS_PATH)
    parser.add_argument("-v", "--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser(
        "build", help="Descargar y generar processes.json, .csv, .xlsx, config.json y status.json"
    )
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--page-size", type=int, default=DEFAULT_PAGE_SIZE)
    build.add_argument("--cache-dir", type=Path, default=None, help="Guardar y reutilizar páginas")
    build.add_argument(
        "--now",
        type=dt.datetime.fromisoformat,
        default=None,
        help="Hora de Colombia a usar como 'ahora' (YYYY-MM-DDTHH:MM:SS); por defecto, la actual",
    )
    build.add_argument("--dry-run", action="store_true")
    build.add_argument(
        "--skip-link-lookups",
        action="store_true",
        help="No consultar contratos ni archivos (corridas de comparación)",
    )

    report = commands.add_parser("report", help="Reporte en Markdown de una salida")
    report.add_argument("--input", type=Path, required=True)
    report.add_argument("--sample-size", type=int, default=DEFAULT_SAMPLE_SIZE)
    report.add_argument("--seed", type=int, default=DEFAULT_SEED)
    report.add_argument("--output", type=Path, default=None, help="Archivo .md; por defecto, stdout")
    report.add_argument(
        "--compare",
        type=Path,
        default=None,
        help="Otra salida (carpeta) para comparar búsqueda por búsqueda",
    )
    report.add_argument(
        "--compare-config",
        type=Path,
        default=None,
        help="searches.yml con el que se generó la salida de --compare",
    )
    report.add_argument("--compare-sample-size", type=int, default=DEFAULT_COMPARE_SAMPLE_SIZE)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        config = load_config(args.config)
        columns = load_columns(args.columns).bind_searches([(s.id, s.name) for s in config.searches])
        compare_config = None
        if args.command == "report" and args.compare is not None:
            if args.compare_config is None:
                logger.error("--compare needs --compare-config")
                return 2
            compare_config = load_config(args.compare_config)
    except (OSError, ConfigError, ColumnsError, ValueError) as error:
        logger.error("Invalid configuration: %s", error)
        return 2

    if args.command == "build":
        now_local = (args.now.replace(tzinfo=None) if args.now else None) or now_in_bogota()
        client = SocrataClient(app_token=os.environ.get(APP_TOKEN_ENV_VAR) or None)
        try:
            summary = run_build(
                config,
                args.output,
                client,
                now_local,
                columns,
                page_size=args.page_size,
                cache_dir=args.cache_dir,
                dry_run=args.dry_run,
                skip_link_lookups=args.skip_link_lookups,
            )
        except SocrataError as error:
            logger.error("Build failed, previous output kept: %s", error)
            return 1
        logger.info(
            "Build finished: %s",
            {
                k: summary.status.get(k)
                for k in ("rows_received", "unique_processes", "output_processes", "duration_seconds")
            },
        )
        for failure in summary.status.get("link_lookup_failures", []):
            logger.warning("Support dataset failed (output written anyway): %s", failure)
        return 0

    text = build_report(
        args.input,
        config,
        args.sample_size,
        args.seed,
        columns=columns,
        compare_dir=args.compare,
        compare_config=compare_config,
        compare_sample_size=args.compare_sample_size,
    )
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
