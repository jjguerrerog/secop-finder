# Tarea 6: ajustes de la versión 0.6, Mis búsquedas, Compartir y Buscar en todo el SECOP

La tarea 5 quedó aprobada. Esta es la única tarea por hacer ahora. No sigas con la tarea 7 ("Actualizar mi Excel") ni dejes botones de esa función.

Tiene tres partes. Al terminar cada una: pruebas, commit, push y `HANDOFF.md`. Si la sesión se corta, la siguiente debe poder continuar desde ahí.

## Conexión del dueño

Puede ser lenta y con datos limitados. Mientras no diga lo contrario:
- Prueba en el navegador solo contra el servidor local, con los datos que ya están en `site/data/`.
- No descargues artefactos ni los archivos de datos publicados. Las corridas completas van en GitHub Actions.
- Las consultas de prueba a la API, con límite de filas y las menos posibles.
- No repitas pruebas que ya pasaron si no cambió el código que cubren.

## 0. Antes de empezar

1. Lee `HANDOFF.md`: puede que esta tarea ya esté empezada. Continúa desde donde quedó.
2. Lee `SPEC.md` completo y confirma que dice "Versión 0.6". Cambiaron las secciones 6, 7, 8, 9, 10 y 12.
3. Si aún no está hecho, haz commit solo de `SPEC.md` y de este archivo.

No modifiques `SPEC.md`. Si algo no coincide con los datos reales o no se puede cumplir, explica la diferencia en el reporte.

# Parte A. Ajustes

- **Excluir palabras, separadas por comas** (SPEC, sección 6). Cámbialo en Python y en JavaScript, en `free_text_cases.json` y en los textos de ayuda, del aviso y de la hoja `Información`. Actualiza los casos que probaban la separación por espacios y agrega:
  - `construcción de vías` sin comillas oculta la frase y no cada palabra
  - dos partes separadas por coma: basta con una
  - la última palabra de una frase vale como prefijo
  - coma dentro de comillas, comas repetidas y espacios sobrantes
- **Hora de la actualización:** quita "4:17 a. m." del README y del comentario de `refresh.yml`. El horario del workflow no cambia.
- **Acciones de GitHub:** actualiza a una versión vigente las que usan Node.js 20 (`checkout`, `configure-pages`, `setup-micromamba`), si ya existe.
- Publica la parte A con `refresh.yml` cuando pasen las pruebas y comprueba que terminó bien.

# Parte B. Mis búsquedas y Compartir

Según la sección 6 del SPEC.

- La lógica va en un módulo aparte, por ejemplo `site/my-searches.js`, sin acceso al DOM, para probarla en Node. La coincidencia usa `site/matching.js`; no la escribas de nuevo.
- Guarda una versión del formato junto con las búsquedas, para poder cambiarlo después sin perderlas.
- El YAML exportado debe cargar con `load_config` de Python y dar los mismos resultados. Pruébalo, también con nombres y palabras que tengan comillas, dos puntos, `#` y tildes.
- No puede haber términos temáticos en `site/*.js`.

**Pruebas**
- crear, editar, duplicar y borrar; se conservan al recargar
- almacenamiento lleno, bloqueado o con datos dañados: la página abre y lo dice
- una palabra en dos grupos de sinónimos: no guarda y señala cuál
- enlace compartido: ida y vuelta con tildes, comillas y emojis; dañado; demasiado largo; de otra versión; con `<script>` en el nombre
- abrir un enlace no guarda nada ni reemplaza una búsqueda con el mismo nombre
- la página sigue mostrando el primer resultado sin bajar, a 1280×720 y a 360×740

# Parte C. Buscar en todo el SECOP

Según la sección 6 del SPEC.

- La construcción de la consulta y la limpieza van en un módulo aparte, probado en Node. Escapa las comillas simples en SoQL.
- Las reglas de limpieza, deduplicación y estado se prueban con un archivo de casos común a Python y JavaScript, con filas reales de `tests/fixtures/secop_rows.json`.
- Una fila en vivo tiene los mismos campos que una de `processes.json`, para que la lista, los filtros y el Excel funcionen igual. De los enlaces de respaldo solo aplica "otra fase"; no consultes el conjunto de contratos.
- Si la consulta queda demasiado larga para una dirección, divídela en varias y une los resultados, sin pasar de 1.000 filas mostradas.
- Mide cuánto tarda la API con: una palabra, la búsqueda guardada `flood_risk` y la búsqueda guardada `water_supply`. Si alguna pasa de 30 segundos, repórtalo y propón cómo reducirla.

**Pruebas**
- variantes con tilde y con "ñ"; frase; prefijo; sinónimos
- la exclusión y las frases por ignorar se aplican a los resultados en vivo
- más de 1.000 filas: aviso; cero filas: mensaje claro
- cancelar, API caída y respuesta con error: la base local sigue funcionando
- volver a la base restaura los filtros que había
- una comparación real: los procesos en vivo de una búsqueda guardada deben incluir los de la base publicada con las mismas fechas. Explica las diferencias.

# Entrega

## Publicación

Publica con `refresh.yml` al final. En la página pública haz **una sola carga** para confirmar que abre y que la consulta en vivo responde desde ese dominio.

## Reporte final

En `docs/reports/task-06.md` y, resumido, en la conversación:

- pruebas que pasaron y que fallaron, en Python y en JavaScript
- tiempos de la API y la comparación entre la consulta en vivo y la base
- capturas a 360 px y a 1280 px: formulario, búsqueda propia en uso y resultados en vivo. Máximo 6 en total
- qué se probó en la página pública y qué solo en local
- enlaces de las ejecuciones
- diferencias entre el SPEC y los datos reales, y todo lo que no se pudo probar

Al terminar, detente.

## Handoff

Mantén `HANDOFF.md` con el formato y las reglas de `docs/tasks/task-02.md`, sección 5. Actualízalo al terminar cada parte y después del reporte. Registra que el usuario aprobó la tarea 5 el 2026-12-29, después de probar la página en su celular. No ha probado la página pública en un PC.
