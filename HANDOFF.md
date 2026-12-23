# Handoff

Actualizado: 2026-12-23, 09:35 (hora de Colombia) · Tarea: 5, ajustes de la versión 0.5 y publicación · Estado: por revisar

## Hecho

- El usuario aprobó la tarea 4 el 2026-12-22.
- Página pública: <https://jjguerrerog.github.io/secop-finder/>, publicada desde `7b20dfc`, con datos del 2026-12-22 a las 23:39 (10.712 procesos).
- En GitHub (rama `main`):
  - `504df33` y `382a3c0`: parte A.
  - `aaa7976`: parte B (`refresh.yml`, `publish_check.py`, README; sin `connection-test.yml`).
  - `7b20dfc`: los datos no se cortan a los 30 s en conexiones lentas.
  - Último commit: reporte `docs/reports/task-05.md`, tres capturas, `docs/tasks/task-05-close.md` y este archivo.
- Una falla provocada no reemplazó lo publicado (ejecución 51250075445). La rama `prueba-falla-publicacion` se eliminó en GitHub y en el computador.
- Solo en el computador: `site/data/` con los cinco archivos de las 23:39 (en `.gitignore`) y siete capturas `task-05-local-*` sin subir.

## En curso

Nada.

## Siguiente paso

El usuario revisa la tarea 5 y prueba lo pendiente: filtros, "Ver documentos" y descargas en la página pública, un celular real y la actualización programada. No empezar la tarea 6 sin su aprobación.

```bat
gh run list --workflow refresh.yml --event schedule --limit 3
```

## Decisiones

- La exclusión usa la misma división del texto libre, sin sinónimos. Con comillas es una frase.
- El conteo "ocultó N" cuenta los procesos que cumplían los demás filtros.
- Los datos tienen hasta 5 minutos para cargar, con aviso a los 8 s; "Ver documentos" conserva 30 s.
- Las comprobaciones de publicación van en `src/secop/publish_check.py` (no estaba en SPEC §8).

## Problemas y hallazgos

- La actualización programada del 2026-12-23 (09:17 UTC) no aparecía a las 14:29 UTC. No está comprobada.
- `browser_check.py` contra la página pública no terminó: se agotaron los 30 s al abrirla a 360 px. Falta medir la transferencia y la red de celular simulada.
- En celular, "Ver documentos" del primer resultado queda a 859 px (abajo de la pantalla); el título sí se ve.
- Texto y exclusión iguales ("acueducto") dejan 23 procesos (SPEC §6).
- El dueño tiene conexión lenta y datos limitados: preguntar antes de abrir navegadores o descargar.

## Cómo verificar

```bat
micromamba run -r D:\micromamba -n secop python -m pytest --basetemp <carpeta propia>
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python scripts/browser_check.py --output %TEMP%\resultados-navegador.json
```

Última publicación: <https://github.com/jjguerrerog/secop-finder/actions/runs/51248900592>
