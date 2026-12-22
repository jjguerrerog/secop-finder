# Handoff

Actualizado: 2026-12-22 01:50 (hora de Colombia) · Tarea: 2, pipeline en Python · Estado: en curso

## Hecho
- Tarea 1 aprobada (workflow `connection-test.yml`).
- `a4d2bb8`: SPEC v0.2 y `docs/tasks/task-02.md`.
- Sección 1 de la tarea (construir), en el commit que agrega este archivo:
  - `environment.yml` y entorno `secop` creado en `D:\micromamba\envs\secop` (solo en el computador del dueño).
  - `src/secop/`: `client.py`, `transform.py`, `matching.py`, `export.py` (solo JSON), `cli.py`, más `config.py`, `pipeline.py` y `report.py`.
  - `config/searches.yml` con el ejemplo de SPEC §4.
- Probado: `build --dry-run` arma el filtro SoQL. La descarga completa todavía no se ha corrido.

## En curso
- Sección 2: pruebas con pytest. `scripts/fetch_fixtures.py` ya guardó 81 filas reales en `tests/fixtures/secop_rows.json` (solo local).

## Siguiente paso
Escribir `tests/` y correr `micromamba run -r D:\micromamba -n secop python -m pytest`.

## Decisiones
- Módulos extra (`config.py`, `pipeline.py`, `report.py`) para que `cli.py` quede delgado.
- Fechas en la salida con `-05:00` agregado, sin cambiar la hora (SPEC §3.2.11). Colombia no tiene horario de verano.
- Valores de relleno pasan a `null` en JSON.
- `reference`: se quitan los sufijos finales entre paréntesis solo si su contenido es una fase vista en los datos. Hay sufijos anidados y repetidos.
- Desempate de la deduplicación: `last_published_at`, luego `published_at`, luego número de `id_del_proceso`.
- `url` vacía si es la página de inicio de sesión o si el dominio no es `secop.gov.co`.
- Palabra = `[0-9a-z]` tras normalizar, para que Python y JavaScript coincidan.

## Problemas y hallazgos
Ver el reporte final (pendiente). Anotados hasta ahora: `CMA-007-2026` lo usan 7 entidades; estado "Abierto" y relleno "No Especificado" no están en el SPEC; 82 filas con cierre futuro sin fecha de publicación; descripción truncada a 500 caracteres; no se encontró ningún vigente publicado antes de 2025 (SPEC §3.2.13).

## Cómo verificar
```
micromamba run -r D:\micromamba -n secop python -m pytest
set PYTHONPATH=src && micromamba run -r D:\micromamba -n secop python -m secop.cli build --output site/data
```
Última ejecución en Actions: ninguna todavía para la tarea 2.
