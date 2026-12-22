"""Markdown report of a build: counts, sizes, term effects, samples and comparison.

``build_report`` reads one output folder. With ``compare_dir`` and
``compare_config`` it also compares, search by search, against another output
built from the same download and the same ``--now`` (task 3, section 3).
"""

from __future__ import annotations

import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from secop.config import PipelineConfig
from secop.export import CONFIG_FILE, CSV_FILE, PROCESSES_FILE, STATUS_FILE, XLSX_FILE, ColumnsSpec
from secop.matching import (
    IGNORED_BY_COMBINATION,
    Search,
    ignored_by,
    is_excluded,
    match_process,
    normalize_text,
    strip_unspsc_prefix,
)

DEFAULT_SAMPLE_SIZE = 10
DEFAULT_COMPARE_SAMPLE_SIZE = 15
DEFAULT_SEED = 20261222

STATUS_KEYS = ("open", "no_deadline", "closed")
RECORD_TYPE_KEYS = ("tender", "information_request", "undetermined")
URL_TYPE_KEYS = ("process", "other_phase", "contract", "document", "none")


def _megabytes(value: int | None) -> str:
    return "?" if value is None else f"{value / 1_000_000:.2f} MB ({value:,} bytes)"


def _cell(text: Any) -> str:
    return str(text or "").replace("|", "/").replace("\n", " ")


def _read_output(data_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    status = json.loads((Path(data_dir) / STATUS_FILE).read_text(encoding="utf-8"))
    payload = json.loads((Path(data_dir) / PROCESSES_FILE).read_text(encoding="utf-8"))
    return status, payload["processes"]


def _search_labels(search: Search, process: dict[str, Any]) -> list[str]:
    matches = match_process(
        [search], process["title"], process["description"], process["unspsc_codes"]
    )
    return matches[0].labels if matches else []


def _members(
    processes: Sequence[dict[str, Any]], search_id: str, since: str
) -> dict[str, dict[str, Any]]:
    return {
        p["process_id"]: p
        for p in processes
        if search_id in p["matched_searches"] and (p["published_at"] or "") >= since
    }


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
        candidates = list(_members(processes, search.id, since).values())
        chosen = rng.sample(candidates, min(sample_size, len(candidates)))
        samples[search.id] = [
            {
                "reference": p["reference"],
                "title": p["title"],
                "terms": _search_labels(search, p),
                "deadline_status": p["deadline_status"],
            }
            for p in chosen
        ]
    return samples


def removal_reason(search: Search | None, process: dict[str, Any]) -> str:
    """Why ``process`` does not match ``search`` (the new configuration)."""
    if search is None:
        return "búsqueda eliminada"
    texts = (normalize_text(process["title"]), normalize_text(process["description"]))
    codes = [strip_unspsc_prefix(c) for c in process["unspsc_codes"]]
    if is_excluded(search, texts):
        hits = [t for t, p in search._exclude_patterns if any(p.search(x) for x in texts)]
        return "exclude: " + ", ".join(hits)
    phrase = ignored_by(search, texts, codes)
    if phrase == IGNORED_BY_COMBINATION:
        return "tapado por varias frases"
    if phrase is not None:
        return f"tapado por «{phrase}»"
    return "ningún término de la configuración nueva"


@dataclass
class SearchComparison:
    search_id: str
    name: str
    before: dict[str, int]
    after: dict[str, int]
    entered: list[dict[str, Any]]
    left: list[dict[str, Any]]
    entered_count: int
    left_count: int


def compare_outputs(
    new_dir: Path,
    new_config: PipelineConfig,
    old_dir: Path,
    old_config: PipelineConfig,
    sample_size: int = DEFAULT_COMPARE_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
) -> list[SearchComparison]:
    """Per search: processes that enter and leave, with a fixed-seed sample of each.

    Membership is ``search_id in matched_searches`` among processes published
    since the new configuration's ``published_since``.
    """
    new_status, new_processes = _read_output(new_dir)
    old_status, old_processes = _read_output(old_dir)
    since = new_config.published_since.isoformat()
    new_searches = {s.id: s for s in new_config.searches}
    old_searches = {s.id: s for s in old_config.searches}
    ids = list(new_searches) + [i for i in old_searches if i not in new_searches]
    rng = random.Random(seed)
    results = []
    empty = {"total": 0, "open": 0, "no_deadline": 0}
    for search_id in ids:
        new_members = _members(new_processes, search_id, since)
        old_members = _members(old_processes, search_id, since)
        entered_ids = sorted(set(new_members) - set(old_members))
        left_ids = sorted(set(old_members) - set(new_members))
        entered = []
        for pid in rng.sample(entered_ids, min(sample_size, len(entered_ids))):
            process = new_members[pid]
            entered.append({**process, "terms": _search_labels(new_searches[search_id], process)})
        left = []
        for pid in rng.sample(left_ids, min(sample_size, len(left_ids))):
            process = old_members[pid]
            old_search = old_searches.get(search_id)
            left.append(
                {
                    **process,
                    "terms": _search_labels(old_search, process) if old_search else [],
                    "reason": removal_reason(new_searches.get(search_id), process),
                }
            )
        name = (new_searches.get(search_id) or old_searches[search_id]).name
        results.append(
            SearchComparison(
                search_id=search_id,
                name=name,
                before=old_status["searches"].get(search_id, empty),
                after=new_status["searches"].get(search_id, empty),
                entered=entered,
                left=left,
                entered_count=len(entered_ids),
                left_count=len(left_ids),
            )
        )
    return results


def format_comparison(
    comparisons: list[SearchComparison], old_label: str, sample_size: int, seed: int
) -> list[str]:
    lines = [
        "",
        f"## Comparación con {old_label}",
        "",
        "Misma descarga y mismo `--now`; solo cambia la configuración de búsquedas.",
        "",
        "| Búsqueda | Total antes | Total después | open antes | open después"
        " | no_deadline antes | no_deadline después | Entran | Salen |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in comparisons:
        lines.append(
            f"| `{c.search_id}` {c.name} | {c.before['total']:,} | {c.after['total']:,}"
            f" | {c.before['open']:,} | {c.after['open']:,}"
            f" | {c.before['no_deadline']:,} | {c.after['no_deadline']:,}"
            f" | {c.entered_count:,} | {c.left_count:,} |"
        )
    for c in comparisons:
        lines += [
            "",
            f"### `{c.search_id}`: {c.entered_count:,} entran, {c.left_count:,} salen",
            "",
            f"Entran (hasta {sample_size} al azar, semilla {seed}; término de la configuración nueva):",
            "",
            "| Referencia | Entidad | Título | Término |",
            "|---|---|---|---|",
        ]
        if not c.entered:
            lines.append("| (ninguno) | | | |")
        for p in c.entered:
            lines.append(
                f"| {_cell(p['reference'])} | {_cell(p['entity'])} | {_cell(p['title'])}"
                f" | {_cell(', '.join(p['terms']))} |"
            )
        lines += [
            "",
            f"Salen (hasta {sample_size} al azar; término de la configuración anterior y motivo):",
            "",
            "| Referencia | Entidad | Título | Término anterior | Motivo |",
            "|---|---|---|---|---|",
        ]
        if not c.left:
            lines.append("| (ninguno) | | | | |")
        for p in c.left:
            lines.append(
                f"| {_cell(p['reference'])} | {_cell(p['entity'])} | {_cell(p['title'])}"
                f" | {_cell(', '.join(p['terms']))} | {_cell(p['reason'])} |"
            )
    return lines


def format_term_effects(status: dict[str, Any], config: PipelineConfig) -> list[str]:
    lines = [
        "",
        "### Efecto de cada término (procesos publicados desde published_since)",
        "",
        "«Único» = es el único término que coincide en esa búsqueda y no hay coincidencia por UNSPSC.",
    ]
    names = {s.id: s.name for s in config.searches}
    for search_id, stats in status.get("search_terms", {}).items():
        lines += [
            "",
            f"#### `{search_id}` {names.get(search_id, '')}",
            "",
            "| Término | Sinónimo de | Procesos | Único |",
            "|---|---|---:|---:|",
        ]
        for row in stats["terms"]:
            lines.append(
                f"| `{row['term']}` | {('`' + row['source'] + '`') if row['source'] else ''}"
                f" | {row['processes']:,} | {row['only_match']:,} |"
            )
        if stats["ignore_phrases"]:
            lines += [
                "",
                "| Frase de `ignore_phrases` | Procesos que salen solo por ella |",
                "|---|---:|",
            ]
            for row in stats["ignore_phrases"]:
                lines.append(f"| `{row['phrase']}` | {row['processes_removed']:,} |")
            lines.append(
                f"| (combinación de varias frases) | {stats['ignore_phrases_combination_removed']:,} |"
            )
    return lines


def format_links(status: dict[str, Any]) -> list[str]:
    """Counts by ``url_type`` and the outcome of each support dataset."""
    if "url_type_output" not in status:
        return []
    lines = [
        "",
        "### Enlaces por tipo (`url_type`)",
        "",
        "| `url_type` | En la salida | Vigentes |",
        "|---|---:|---:|",
    ]
    for key in URL_TYPE_KEYS:
        lines.append(
            f"| `{key}` | {status['url_type_output'][key]:,} | {status['url_type_current'][key]:,} |"
        )
    lines += [
        "",
        "### Conjuntos de apoyo",
        "",
        "| Paso | Conjunto | Resultado | Procesos consultados | Lotes | Filas | Procesos con filas | Enlaces agregados |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for lookup in status.get("link_lookups", []):
        outcome = "omitido" if lookup["skipped"] else ("bien" if lookup["ok"] else "FALLÓ")
        lines.append(
            f"| {lookup['step']} | `{lookup['dataset']}` | {outcome} | {lookup['processes_queried']:,}"
            f" | {lookup['batches']:,} | {lookup['rows_received']:,} | {lookup['processes_with_rows']:,}"
            f" | {lookup['links_added']:,} |"
        )
    for failure in status.get("link_lookup_failures", []):
        lines += [
            "",
            f"**Advertencia:** el conjunto `{failure['dataset']}` ({failure['step']}) falló y la"
            f" corrida siguió sin ese paso. Error: {_cell(failure['error'])}",
        ]
    return lines


def format_columns(columns: ColumnsSpec) -> list[str]:
    lines = [
        "",
        "### Columnas del Excel (hoja `Procesos`), en orden",
        "",
        "| # | Encabezado | Campo | Tipo |",
        "|---:|---|---|---|",
    ]
    number = 0
    for column in columns.user_columns:
        number += 1
        options = ", ".join(column.get("options", []))
        lines.append(
            f"| {number} | {column['header']} | (usuario) | {'lista: ' + options if options else 'texto libre'} |"
        )
    for column in columns.columns:
        number += 1
        source = f"`{column['field']}`" + (f" = `{column['search_id']}`" if column.get("search_id") else "")
        lines.append(f"| {number} | {column['header']} | {source} | {column['type']} |")
    lines.append("")
    lines.append(
        "El CSV tiene las mismas columnas sin las tres del usuario, y una columna"
        f" `{columns.raw['csv_url_header']}` después de `Enlace`."
    )
    return lines


def build_report(
    data_dir: Path,
    config: PipelineConfig,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    columns: ColumnsSpec | None = None,
    compare_dir: Path | None = None,
    compare_config: PipelineConfig | None = None,
    compare_sample_size: int = DEFAULT_COMPARE_SAMPLE_SIZE,
) -> str:
    """Read the output in ``data_dir`` and format a Markdown report."""
    status, processes = _read_output(data_dir)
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
    for key in STATUS_KEYS:
        lines.append(
            f"| `{key}` | {status['deadline_status_all'][key]:,} | {status['deadline_status_output'][key]:,} |"
        )
    if "record_type_output" in status:
        lines += [
            "",
            "### Tipo de registro, modalidad y enlace",
            "",
            "«Vigentes» = conjunto A (`open`, y `no_deadline` de los últimos 30 días).",
            "",
            "| | En la salida | Vigentes |",
            "|---|---:|---:|",
        ]
        for key in RECORD_TYPE_KEYS:
            lines.append(
                f"| `record_type` = `{key}` | {status['record_type_output'][key]:,}"
                f" | {status['record_type_current'][key]:,} |"
            )
        lines += [
            f"| Sin modalidad informada | {status['without_modality_output']:,} | {status['without_modality_current']:,} |",
            f"| Sin enlace público | {status['without_url_output']:,} | {status['current_without_url']:,} |",
        ]
    lines += format_links(status)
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
    lines += format_term_effects(status, config)
    if columns is not None:
        lines += format_columns(columns)
    lines += [
        "",
        "### Recursos",
        "",
        f"- Duración del pipeline: {status['duration_seconds']} s",
        f"- Memoria máxima (proceso Python): {status['peak_memory_mb']} MB",
        f"- {PROCESSES_FILE}: {_megabytes(status['processes_json_bytes'])}",
        f"- {PROCESSES_FILE} comprimido (gzip): {_megabytes(status['processes_json_gzip_bytes'])}",
        f"- {CSV_FILE}: {_megabytes(status.get('processes_csv_bytes'))}",
        f"- {XLSX_FILE}: {_megabytes(status.get('processes_xlsx_bytes'))}",
        f"- {CONFIG_FILE}: {_megabytes(status.get('config_json_bytes'))}",
        f"- Consulta de enlaces de respaldo: {status.get('link_lookup_seconds', '?')} s",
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
    if compare_dir is not None:
        if compare_config is None:
            raise ValueError("compare_config is required with compare_dir.")
        comparisons = compare_outputs(
            data_dir, config, compare_dir, compare_config, compare_sample_size, seed
        )
        lines += format_comparison(comparisons, f"`{compare_dir}`", compare_sample_size, seed)
    return "\n".join(lines) + "\n"
