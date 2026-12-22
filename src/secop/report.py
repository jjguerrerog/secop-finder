"""Markdown report of a build: counts, sizes and random samples per search."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from secop.config import PipelineConfig
from secop.export import PROCESSES_FILE, STATUS_FILE
from secop.matching import match_process

DEFAULT_SAMPLE_SIZE = 10
DEFAULT_SEED = 20261222


def _megabytes(value: int | None) -> str:
    return "?" if value is None else f"{value / 1_000_000:.2f} MB ({value:,} bytes)"


def _cell(text: Any) -> str:
    return str(text or "").replace("|", "/").replace("\n", " ")


def sample_matches(
    processes: list[dict[str, Any]],
    config: PipelineConfig,
    sample_size: int,
    seed: int,
) -> dict[str, list[dict[str, Any]]]:
    """Pick ``sample_size`` random set-B processes per search, with matched terms."""
    rng = random.Random(seed)
    since = config.published_since.isoformat()
    samples: dict[str, list[dict[str, Any]]] = {}
    for search in config.searches:
        candidates = [
            p
            for p in processes
            if search.id in p["matched_searches"] and (p["published_at"] or "") >= since
        ]
        chosen = rng.sample(candidates, min(sample_size, len(candidates)))
        rows = []
        for process in chosen:
            match = next(
                m
                for m in match_process(
                    [search], process["title"], process["description"], process["unspsc_codes"]
                )
            )
            rows.append(
                {
                    "reference": process["reference"],
                    "title": process["title"],
                    "terms": list(match.matched_terms) + list(match.matched_unspsc_prefixes),
                    "deadline_status": process["deadline_status"],
                }
            )
        samples[search.id] = rows
    return samples


def build_report(
    data_dir: Path,
    config: PipelineConfig,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
) -> str:
    """Read ``processes.json`` and ``status.json`` from ``data_dir`` and format a report."""
    status = json.loads((Path(data_dir) / STATUS_FILE).read_text(encoding="utf-8"))
    payload = json.loads((Path(data_dir) / PROCESSES_FILE).read_text(encoding="utf-8"))
    processes = payload["processes"]

    lines = [
        "## Resultado del pipeline",
        "",
        f"- Generado: {status['generated_at']} · Fuente modificada: {status['source']['source_last_modified']}",
        f"- Filas esperadas (count): {status['rows_expected']:,}",
        f"- Filas recibidas: {status['rows_received']:,}",
        f"- Procesos únicos: {status['unique_processes']:,}"
        f" (sin fecha de publicación: {status['unique_processes_without_published_at']:,};"
        f" filas sin identificador: {status['rows_without_id']:,})",
        f"- Procesos en la salida: {status['output_processes']:,}"
        f" (conjunto A vigentes: {status['set_a_current']:,};"
        f" conjunto B búsquedas desde {status['parameters']['published_since']}:"
        f" {status['set_b_matched_since']:,})",
        f"- Publicación más reciente incluida: {status['latest_published_at']}",
        "",
        "### Estado calculado",
        "",
        "| Estado | Todos los procesos únicos | En la salida |",
        "|---|---:|---:|",
    ]
    for key in ("open", "no_deadline", "closed"):
        lines.append(
            f"| `{key}` | {status['deadline_status_all'][key]:,} | {status['deadline_status_output'][key]:,} |"
        )
    lines += [
        "",
        "### Búsquedas guardadas (procesos desde published_since)",
        "",
        "| Búsqueda | Total | open | no_deadline |",
        "|---|---:|---:|---:|",
    ]
    for search_id, counts in status["searches"].items():
        lines.append(
            f"| `{search_id}` {counts['name']} | {counts['total']:,} | {counts['open']:,} | {counts['no_deadline']:,} |"
        )
    lines += [
        "",
        "### Recursos",
        "",
        f"- Duración del pipeline: {status['duration_seconds']} s",
        f"- Memoria máxima (proceso Python): {status['peak_memory_mb']} MB",
        f"- processes.json: {_megabytes(status['processes_json_bytes'])}",
        f"- processes.json comprimido (gzip): {_megabytes(status['processes_json_gzip_bytes'])}",
        "",
        f"### Muestra al azar (semilla {seed}, hasta {sample_size} por búsqueda)",
    ]
    for search_id, rows in sample_matches(processes, config, sample_size, seed).items():
        lines += [
            "",
            f"#### `{search_id}`",
            "",
            "| Referencia | Título | Término | Estado |",
            "|---|---|---|---|",
        ]
        for row in rows:
            lines.append(
                f"| {_cell(row['reference'])} | {_cell(row['title'])} | {_cell(', '.join(row['terms']))} | {row['deadline_status']} |"
            )
    return "\n".join(lines) + "\n"
