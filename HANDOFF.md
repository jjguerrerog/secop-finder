# Handoff

Actualizado: 2026-12-22 (hora de Colombia) · Tarea: 4, ajustes de la versión 0.4 y página · Estado: por revisar

## Hecho

- El usuario aprobó la tarea 3 el 2026-12-22.
- Tarea 4 terminada, partes A y B. Reporte: `docs/reports/task-04.md`.
- En GitHub (rama `main`):
  - `703f698`: SPEC v0.4 y `docs/tasks/task-04.md`.
  - `a99b13b`: parte A (términos v0.4, enlaces de respaldo, una columna por búsqueda, `config.json`).
  - `4f97492`: parte B (página en `site/`, ExcelJS 4.4.0 fija en `site/vendor/`, pruebas en Node, prueba en navegador).
  - Último commit: reporte, `config.json` con la fecha de la fuente, chequeo de carga fallida en `scripts/browser_check.py`, README y capturas.
- Corrida final en Actions: pasó. 165 pruebas de Python y 11 de Node; 214,6 s; 1.055 MB. <https://github.com/jjguerrerog/secop-finder/actions/runs/51204263720>
- Prueba en Edge real con los datos de esa corrida, a 360 y 1280 px: los 27 filtros dan el mismo número que Python; Ver documentos, copiar referencia y las dos descargas funcionan; Excel filtrado sin diferencias de celdas con el nocturno.
- Solo en el computador del dueño: `site/data/` con los cinco archivos de la corrida final (está en `.gitignore`).

## En curso

Nada.

## Siguiente paso

El dueño revisa:

1. Abrir la página: `micromamba run -r D:\micromamba -n secop python -m http.server 8000 --directory site`, luego <http://localhost:8000/>.
2. Abrir un archivo desde "Ver documentos" o "Abrir documento". No se pudo probar automáticamente.
3. Descargar el Excel filtrado y abrirlo en Excel y en Google Sheets.
4. Decidir sobre las frases nuevas de `flood_risk` (ver Problemas).

Después: tarea 5, cuando el dueño la apruebe.

## Decisiones

- `document_priority` usa las reglas de palabra de SPEC §4: frase completa, salvo que termine en `*`. "pliego" no encuentra "pliegos".
- Empate de documentos: misma frase → `fecha_carga` más reciente → `id_documento` mayor (`fecha_carga` trae solo la fecha).
- Contratos: si hay varios con `OpportunityDetail`, gana el de `ultima_actualizacion` más reciente.
- Si falla un conjunto de apoyo se descarta completo; la corrida sigue.
- Columna `Documento enlazado` (`document_name`) después de `Enlace`.
- La corrida de comparación (v0.3) usa `--skip-link-lookups`: solo cambia la configuración de búsquedas.
- "Disponible" agrupa `process` y `contract` en el filtro de enlace, porque comparten esa etiqueta en `config/columns.json`.
- Las fechas del Excel de la página se escriben con la hora de Colombia, igual que el nocturno.
- `matching.py`: corregido el filtro rápido para términos que empiezan con un signo. No cambia nada con la configuración actual.

## Problemas y hallazgos

- Documentos útiles entre los vigentes: 482; la referencia decía unos 520. Ver el reporte, "Diferencias", punto 1.
- `flood_risk`: entran 52 (referencia: unos 60) y salen 20. Varios de los que entran no parecen de interés: extintores y mercados "en ejecución del plan municipal para la gestión del riesgo", y un portal web.
- El conjunto `h4m3-b4e2` (archivos 2025) no aportó filas.
- El portal del SECOP responde 403 al navegador automático al abrir un archivo.
- El `config.json` de `site/data/` trae `source_last_modified` vacío. La corrección es posterior a la corrida y no se ve en la página.
- Tiempo hasta que la página se puede usar, simulando un celular 4 veces más lento: 0,86 a 1,99 s, sin red. No se midió en un celular real.

## Cómo verificar

```bat
micromamba run -r D:\micromamba -n secop python -m pytest --basetemp <carpeta propia>
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python scripts/browser_check.py --output %TEMP%\resultados-navegador.json
gh workflow run pipeline-run.yml --ref main
```

Última ejecución (pasó, artefacto `pipeline-output`): <https://github.com/jjguerrerog/secop-finder/actions/runs/51204263720>
