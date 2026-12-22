# Tarea 4: ajustes de la versión 0.4 y página

La tarea 3 quedó aprobada. Esta es la única tarea por hacer ahora. No sigas con la tarea 5.

Tiene dos partes. Haz la A completa, con sus pruebas y su corrida, antes de empezar la B.

## 0. Antes de empezar

1. Lee `HANDOFF.md`: puede que esta tarea ya esté empezada. Continúa desde donde quedó.
2. Lee `SPEC.md` completo y confirma que dice "Versión 0.4". Cambiaron las secciones 2 a 12.
3. Si aún no está hecho, haz commit solo de `SPEC.md` y de este archivo.
4. Antes de cambiar `config/searches.yml`, guarda una copia exacta en `config/baselines/searches-v0.3.yml`.

No modifiques `SPEC.md`. Si algo no coincide con los datos reales o no se puede cumplir, explica la diferencia en el reporte.

# Parte A. Ajustes al pipeline

## A1. Términos

- Reemplaza `config/searches.yml` por el bloque de la sección 4 del SPEC.
- `document_datasets` y `document_priority` son opcionales al leer la configuración: las versiones anteriores deben seguir cargando.

## A2. Enlaces de respaldo (SPEC, sección 5, tabla de enlaces)

- Impleméntalos en `src/secop/links.py`.
- `other_phase`: guarda, durante la deduplicación, el enlace válido más reciente de cada proceso, aunque su fila no sea la que se conserva.
- `contract` y `document`: consulta por lotes solo los procesos de la salida que siguen sin enlace. Usa el cliente actual, con sus pausas, reintentos y caché. No descargues los archivos, solo sus datos.
- Aplica a todas las direcciones la misma validación que usa hoy `extract_url`.
- Si falla un conjunto de apoyo, la corrida termina bien, lo registra en `status.json` y lo advierte en el reporte.
- Agrega a la salida `url_type` y `document_name`, y a `status.json` los conteos por `url_type`, en total y entre los vigentes.

## A3. Excel y CSV

- Reemplaza la columna "Búsquedas guardadas" por una columna por búsqueda, con "Sí" o vacía. Salen de `searches.yml`, en su orden. Ubícalas después de "Tipo de registro".
- Si el nombre de una búsqueda repite el encabezado de otra columna o el de otra búsqueda, da error de configuración.
- `Enlace` usa las etiquetas nuevas de la sección 7.

## A4. `config.json`

Genera el archivo descrito en la sección 5, junto con los demás. Los cinco archivos se escriben solo si todo lo anterior terminó bien.

## A5. Pruebas y corrida

Pruebas sin red, con respuestas de ejemplo guardadas, para:
- cada tipo de enlace y el orden entre ellos
- dirección de inicio de sesión o de otro dominio: se rechaza en todos los pasos
- archivo útil elegido por prioridad y, en empate, por fecha; proceso que solo tiene facturas o certificados: `none`
- falla de cada conjunto de apoyo: la salida se genera igual
- un proceso que está en dos búsquedas tiene "Sí" en las dos columnas
- mismas filas, orden y encabezados en JSON, CSV y Excel

Después, corre completo en GitHub Actions y compara contra `searches-v0.3.yml` sobre la misma descarga.

**Referencias para revisar.** Medidas el 22 de diciembre sobre los vigentes o sin fecha de cierre que no tenían enlace; los datos nuevos las cambiarán un poco:
- 1.442 sin enlace propio: 8 con otra fase, 24 con contrato, cerca de 520 con un documento útil.
- `flood_risk`: salen 20 procesos, por "poda*" y "ferreteria*"; entran unos 60, por los planes y estudios de gestión del riesgo.

Si algún resultado se aleja mucho, detente y explícalo antes de seguir con la parte B.

# Parte B. Página

Según la sección 6 del SPEC. **"Mis búsquedas", "Compartir", "Buscar en todo el SECOP" y "Actualizar mi Excel" son de la tarea 5:** no los hagas ni dejes botones sin función.

## B1. Datos y coincidencia

- La página carga `data/config.json`, `data/status.json` y `data/processes.json`. Mientras carga, lo indica; si falla, muestra un mensaje claro.
- `site/matching.js` implementa la sección 4 completa, con sinónimos y frases tapadas. Pruébalo en Node con el mismo `tests/fixtures/matching_cases.json` que usa Python.
- El texto libre sigue las reglas de la sección 6. Agrega sus casos a un archivo compartido de pruebas.
- Las búsquedas guardadas filtran con `matched_searches`; no las recalcules.
- No puede haber términos temáticos en `site/*.js`.

## B2. Interfaz

- Primero lo útil: texto libre, búsquedas guardadas y vigencia a la vista. Los demás filtros, en un panel que se abre y se cierra. Un botón limpia todos.
- Cada resultado muestra título, entidad, lugar, modalidad, cuantía, cierre, etiquetas y enlace. La descripción y los demás datos se despliegan. Si el título es igual a la referencia, muestra también el comienzo de la descripción.
- Indica con claridad cuánto falta para el cierre, en hora de Colombia, y dilo.
- No dibujes miles de resultados de una vez: muestra por tandas.
- "Ver documentos" funciona como dice la sección 6. Muestra los nombres con `textContent` y valida cada dirección.
- Incluye fuente, licencia y la nota sobre el rezago de los datos.
- Usable con teclado, con etiquetas en los campos y contraste suficiente, en modo claro y oscuro.

## B3. Descargas

- "Base completa": enlaces a `data/processes.xlsx` y `data/processes.csv`.
- "Resultados filtrados": `.xlsx` hecho en el navegador, con las mismas columnas, listas desplegables, formato y hoja `Información` que el archivo nocturno, y con los filtros aplicados escritos en ella.
- Usa ExcelJS, con versión fija y guardada en el repositorio con su licencia. Cárgala solo cuando se pida la descarga.

## B4. Pruebas

- Pruebas de JavaScript en Node y las de Python, juntas en el workflow manual.
- En un navegador real, con los datos reales, a 360 px y a 1280 px de ancho: carga, cada filtro, "Ver documentos", copiar la referencia y las dos descargas. Compara el número de resultados de cada filtro con un conteo hecho en Python.
- Abre con openpyxl un Excel descargado de la página y compáralo con el nocturno.
- Mide el tiempo desde que abre la página hasta que se puede usar, también con el procesador limitado para simular un celular.
- Guarda capturas de las dos medidas en `docs/reports/img/`.

No publiques en Pages ni programes ejecuciones diarias: eso es la tarea 6.

# Entrega

## Reporte final

En `docs/reports/task-04.md` y, resumido, en la conversación:

- pruebas que pasaron y que fallaron, en Python y en JavaScript
- procesos en la salida, por estado, tipo de registro y `url_type`; estos últimos, también entre los vigentes
- por búsqueda: total y vigentes, antes y después, con 15 al azar de los que entran y salen
- duración, memoria y tamaño de cada archivo
- resultados de B4, con capturas
- **cómo abrir la página en el computador del dueño**, en Windows: un solo comando y la dirección
- enlace de la ejecución
- diferencias entre el SPEC y los datos reales, y todo lo que no se pudo probar

Deja los cinco archivos de datos en `site/data/`, en el computador del dueño, sin subirlos a git. Al terminar, detente: el dueño probará la página y el Excel filtrado antes de aprobar.

## Handoff

Mantén `HANDOFF.md` con el formato y las reglas de `docs/tasks/task-02.md`, sección 5. Actualízalo al terminar la parte A, al terminar la parte B y después del reporte. Registra que el usuario aprobó la tarea 3 el 2026-12-22.
