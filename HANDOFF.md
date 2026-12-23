# Handoff

Actualizado: 2026-12-22, 23:25 (hora de Colombia) · Tarea: 5, ajustes de la versión 0.5 y publicación · Estado: en curso

## Hecho

- El usuario aprobó la tarea 4 el 2026-12-22.
- Pages verificado: activo, fuente "GitHub Actions" (`build_type: workflow`), <https://jjguerrerog.github.io/secop-finder/>. El entorno `github-pages` solo deja publicar desde `main`.
- En GitHub (rama `main`):
  - `d9888da`: SPEC v0.5, `docs/tasks/task-05.md` y `start_page.bat`.
  - `504df33`: parte A (términos v0.5 y copia `config/baselines/searches-v0.4.yml`, cuantía 0 vacía, "Excluir palabras", página reorganizada, `browser_check.py` nuevo).
  - Último commit: arreglo del conteo en celular y este HANDOFF.
- Corrida de prueba con la parte A (no publica): pasó. 173 pruebas de Python, 13 de Node; 3:24 min; 1.055 MB. <https://github.com/jjguerrerog/secop-finder/actions/runs/51243280245>
  - `flood_risk` 585 → 571 (salen 14, ninguno entra); `hydrology` y `water_supply` sin cambios.
  - Cuantía 0: ninguna; 1.636 vacías en `base_price`.
- Prueba en Edge local con los datos de esa corrida, a 360×740 y 1280×720: los 37 filtros (10 de exclusión) dan lo mismo que Python; primer título a 520 px (celular) y 491 px (computador).
- Solo en el computador: `site/data/` con los cinco archivos de esa corrida (está en `.gitignore`).
- Solo en el computador, sin commit: `refresh.yml`, `src/secop/publish_check.py` con sus pruebas (28, pasan) y README nuevo (parte B).

## En curso

Parte B: commit de lo anterior, borrar `connection-test.yml`, ejecutar `refresh.yml`.

## Siguiente paso

`gh workflow run refresh.yml --ref main`, luego comprobar la página pública con `scripts/browser_check.py --url ... --network`.

## Decisiones

- La exclusión usa la misma división del texto libre, sin sinónimos. Sin comillas, "movimientos en masa" se divide en palabras (incluida "en"); con comillas es una frase.
- El conteo "ocultó N" cuenta los procesos que cumplían los demás filtros.
- Cuantía en la página: un valor no numérico o menor o igual a 0 se muestra "No informada".
- La nota de las columnas del usuario en `Información` ahora dice que llegan vacías en cada archivo nuevo.
- Las comprobaciones de publicación van en `src/secop/publish_check.py` (módulo nuevo, no estaba en SPEC §8).

## Problemas y hallazgos

- Texto libre y exclusión iguales ("acueducto") dejan 23 procesos: la palabra solo está en su entidad o referencia, y la exclusión no mira esos campos (SPEC §6).
- En celular, "Ver documentos" del primer resultado queda a 859 px (abajo de la pantalla); el título sí se ve.
- Sigue lo de la tarea 4: el portal responde 403 al navegador automático al abrir un archivo.

## Cómo verificar

```bat
micromamba run -r D:\micromamba -n secop python -m pytest --basetemp <carpeta propia>
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python scripts/browser_check.py --output %TEMP%\resultados-navegador.json
gh workflow run pipeline-run.yml --ref main
```

Última ejecución (pasó, artefacto `pipeline-output`): <https://github.com/jjguerrerog/secop-finder/actions/runs/51243280245>
