# Handoff

Actualizado: 2026-12-30, 20:11 (hora de Colombia) · Tarea: 6, versión 0.6, Mis búsquedas, Compartir y Buscar en todo el SECOP · Estado: aprobada

## Hecho

- El usuario aprobó la tarea 5 el 2026-12-29, después de probar la página en su celular.
- Tarea 6, parte A: exclusión separada por comas (Python, JavaScript y casos comunes), README sin hora fija y acciones de GitHub con Node.js 24. Publicada (ejecución 52841351297).
- Parte B: Mis búsquedas y Compartir (`site/my-searches.js`, `tests/js/my-searches.test.mjs`, `tests/test_my_searches.py`). Probada en Edge a 360 y 1280 px con el servidor local.
- Parte C: Buscar en todo el SECOP (`site/live-search.js`, `tests/fixtures/live_cases.json`, `tests/test_live_cases.py`, `tests/js/live-search.test.mjs`). Probada con API simulada y con consultas reales.

- Todo está en GitHub (`main`) y publicado desde `b760753` (ejecución 52845280874). La página pública abrió una vez a 1280 px y la consulta en vivo respondió.
- El usuario aprobó la tarea 6 el 2026-12-30, después de probar la página pública en su PC (excluir por comas, crear una búsqueda, consulta en vivo y su Excel) y en su celular (enlace compartido y uso general). Todo funcionó.
- Reporte: `docs/reports/task-06.md`.
- Solo en el computador: `site/data/` del 2026-12-22 (en `.gitignore`). Las siete capturas `task-05-local-*` sin subir se borraron con permiso del usuario; ningún documento las usaba.

## En curso

Nada.

## Siguiente paso

`docs/tasks/task-07.md` ("Actualizar mi Excel") es un **borrador**. El usuario lo revisa con Chat y confirma las decisiones D1 a D9. No empezar la tarea 7 hasta que la apruebe.

## Decisiones

- Una parte sin comillas es una frase cuya última palabra vale como prefijo. Lo que va entre comillas es siempre su propia parte.
- El límite de 50 palabras y 100 caracteres de los enlaces también vale en el formulario, para que todo lo guardado se pueda compartir.
- El YAML se exporta como un archivo completo que carga con `load_config`; para `searches.yml` se pegan solo los bloques que indica.

## Problemas y hallazgos

- Con datos de más de 48 horas, el aviso baja el primer resultado: en 360×740 el título no se ve completo.
- El controlador de Playwright se cae al cerrar después de una descarga; los resultados ya quedaron guardados.
- La conexión del dueño puede ser lenta y con datos limitados: ver "Conexión del dueño" en la tarea 6.
- GitHub rechazó un push por la protección de correo privado de la cuenta. Los commits nuevos usan la dirección `noreply` de GitHub, sin cambiar la configuración de git.

## Cómo verificar

```bat
micromamba run -r D:\micromamba -n secop python -m pytest --basetemp <carpeta propia>
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python scripts/browser_check_searches.py --width 360 --output %TEMP%\busquedas.json
```

Última publicación: <https://github.com/jjguerrerog/secop-finder/actions/runs/52845280874>
