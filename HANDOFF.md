# Handoff

Actualizado: 2026-12-22 02:00 (hora de Colombia) · Tarea: 2, pipeline en Python · Estado: por revisar

## Hecho

Todo esto ya está en GitHub (rama `main`):

- `a4d2bb8`: SPEC v0.2 y `docs/tasks/task-02.md`.
- `1d2c96e`, sección 1: `environment.yml`, `config/searches.yml` y `src/secop/` (`client`, `transform`, `matching`, `export` solo JSON, `cli`, más `config`, `pipeline` y `report`).
- `08370ff`, sección 2: 75 pruebas sin red. Filas reales en `tests/fixtures/secop_rows.json` y casos compartidos en `tests/fixtures/matching_cases.json`.
- `d8b1ef4` y `bb57cd8`, sección 3: workflow manual `.github/workflows/pipeline-run.yml`.
  - La primera ejecución falló por un error del propio script del workflow (`exit "${PIPESTATUS[0]}"`); se cambió por `set -o pipefail`.
  - La segunda ejecución pasó.

Solo en el computador del dueño: el entorno `secop` en `D:\micromamba\envs\secop`.

## En curso

Nada. Falta que el dueño revise el reporte final.

## Siguiente paso

Esperar la revisión del dueño. No empezar la tarea 3 hasta que la apruebe.

## Decisiones

- Módulos extra (`config.py`, `pipeline.py`, `report.py`) para que `cli.py` quede delgado.
- Fechas en la salida con `-05:00` agregado, sin cambiar la hora (SPEC §3.2.11).
- Los valores de relleno pasan a `null`. "No Especificado" no se toca porque no está en la lista de SPEC §3.2.8.
- `reference`: se quitan los sufijos finales entre paréntesis (anidados o repetidos) solo si su contenido es una fase vista en los datos.
- Desempate de la deduplicación: `last_published_at`, luego `published_at`, luego el número de `id_del_proceso`.
- `url` vacía si es la página de inicio de sesión o si el dominio no es `secop.gov.co`.
- Palabra = `[0-9a-z]` tras normalizar, para que Python y JavaScript coincidan.
- `unspsc_codes` sin el prefijo `V1.`.

## Problemas y hallazgos

Diferencias entre el SPEC y los datos; no se resolvieron, esperan decisión del dueño:

1. Los 1.412 `no_deadline` vigentes no tienen modalidad, fase ni enlace público. Todos se publicaron entre el 3 y el 14 de diciembre. Entran porque solo se excluyen dos modalidades.
2. 130 de los 555 `open` no tienen fase ni enlace (`url` apunta a la página de inicio de sesión).
3. Entran como "competitivas" modalidades dudosas: "Solicitud de información a los Proveedores" (1.663 en la salida), "Subasta de prueba" y "No Definido".
4. Estado "Abierto" (321 en la salida) no está en el SPEC; se trata como `closed`. No hay ninguno con cierre futuro.
5. El relleno "No Especificado" (en `tipo_de_contrato`) no está en la lista de SPEC §3.2.8.
6. 1.095 títulos traen el sufijo de fase; el SPEC solo lo quita de `reference`.
7. La fuente trunca los títulos a 200 caracteres y las descripciones a 500.
8. SPEC §3.2.13 no se reproduce: ningún vigente se publicó antes de 2025 (el más antiguo es de 2025-01-30).
9. `CMA-007-2026` lo usan 7 entidades (6 en modalidades competitivas); el del SPEC es `CO1.BDOS.11279010`.
10. 82 filas con cierre futuro no tienen fecha de publicación; casi todas son borradores o cancelados.
11. Los términos dan falsos positivos: "hidraulic*" atrapa pavimento hidráulico y ascensores; "gestion del riesgo" atrapa compras genéricas.

## Cómo verificar

```bash
micromamba run -r D:\micromamba -n secop python -m pytest
# Si Windows niega acceso a la carpeta temporal: añadir --basetemp <carpeta propia>
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python -m secop.cli build --output site/data
micromamba run -r D:\micromamba -n secop python -m secop.cli report --input site/data
gh workflow run pipeline-run.yml --ref main
```

Última ejecución (pasó, artefacto `pipeline-output`): https://github.com/jjguerrerog/secop-finder/actions/runs/50994190421
