# Tarea 3: ajustes de la versión 0.3 y exportación a CSV y Excel

La tarea 2 quedó aprobada. Esta es la única tarea por hacer ahora. No sigas con la tarea 4.

## 0. Antes de empezar

1. Lee `HANDOFF.md`: puede que esta tarea ya esté empezada. Continúa desde donde quedó.
2. Lee `SPEC.md` completo y confirma que dice "Versión 0.3". Cambiaron las secciones 3, 4, 5, 6, 7, 8, 10 y 12.
3. Si aún no está hecho, haz commit solo de `SPEC.md` y de este archivo.
4. Antes de cambiar `config/searches.yml`, guarda una copia exacta en `config/baselines/searches-v0.2.yml`. Se usa en la sección 3.

No modifiques `SPEC.md`. Si algo no coincide con los datos reales o no se puede cumplir, no lo resuelvas por tu cuenta: explica la diferencia en el reporte.

## 1. Ajustar el pipeline

**Búsquedas (SPEC, sección 4)**
- Agrega `ignore_phrases` a `Search`, a la lectura de la configuración y a la coincidencia. Es opcional: una configuración sin ese campo debe seguir funcionando.
- Con `*`, el patrón que tapa debe consumir la palabra completa. Tapar "red hidraulic*" en "red hidraulica rural" no puede dejar "as" ni "a" sueltas.
- Ubica todas las frases sobre el texto original, une los tramos y tápalos juntos con un separador que no sea carácter de palabra.
- Agrega `synonyms` y `use_synonyms`, también opcionales. Expande los `include` una sola vez, al cargar la configuración, y valida que ningún término pertenezca a dos grupos.
- El reporte y `matched_terms` muestran la palabra que coincidió y, si vino de un sinónimo, el término de `include` que la trajo.
- Reemplaza `config/searches.yml` por el bloque de la sección 4 del SPEC.

**Pruebas de coincidencia**
- Elimina la dependencia entre `matching_cases.json` y `searches.yml`. Hoy `test_case_file_searches_equal_config` exige que sean iguales, así que ajustar un término rompería las pruebas. Las demás pruebas tampoco deben depender de los términos reales de `searches.yml`.
- Conserva una prueba que solo verifique que `searches.yml` carga y es válido.
- Agrega casos compartidos para:
  - frase tapada como única coincidencia: no entra
  - frase tapada más otra coincidencia en el mismo campo: entra
  - frase tapada en el título y coincidencia en la descripción: entra
  - la misma lista de frases en otro orden, y frases que se cruzan: mismo resultado
  - texto a los dos lados de lo tapado: no forma una frase nueva
  - `exclude` gana aunque su texto esté dentro de algo tapado
  - una frase tapada en una búsqueda no afecta a otra
  - coincidencia por UNSPSC con el texto tapado: entra
  - sinónimo en los dos sentidos: buscar A encuentra B, y buscar B encuentra A
  - término cubierto por un miembro con `*` ("deslizamientos" y `deslizamiento*`)
  - `use_synonyms: false`: no se expande
  - un sinónimo no amplía `exclude` ni `ignore_phrases`
- Agrega una prueba de que un término en dos grupos da error de configuración.

**Limpieza y columnas (SPEC, secciones 3.2 y 5)**
- "No Especificado" pasa a ser valor de relleno.
- `modality` vacía o de relleno se guarda como "Sin modalidad informada".
- Agrega `record_type`, leído de `defaults.record_types`. No escribas nombres de modalidades en `src/`.
- Quita el sufijo de fase también de `title`, con la misma función que usa `reference`. Aplica las búsquedas sobre el título ya limpio.

## 2. Exportar

Según la sección 7 del SPEC.

- Crea `config/columns.json` y úsalo para los dos archivos. El orden y los encabezados los propones tú; muéstralos en el reporte.
- `processes.xlsx`: usa XlsxWriter, con la conversión automática de textos a fórmulas y a enlaces desactivada. Escribe los hipervínculos de la columna `Enlace` de forma explícita.
- `processes.csv`: biblioteca estándar.
- Los dos salen del mismo conjunto de registros que `processes.json`, en el mismo orden.
- Los cuatro archivos se escriben solo si todo lo anterior terminó bien.
- Agrega a `status.json` el tamaño de los archivos nuevos y los conteos por `record_type`, sin modalidad y vigentes sin enlace.
- Agrega a `environment.yml` XlsxWriter y openpyxl con versión fija. openpyxl es solo para las pruebas.

**Pruebas**, abriendo los archivos generados:
- mismas filas e identificadores en JSON, CSV y Excel
- fechas y valores con tipo real, sin corrimiento de hora
- NIT, referencias e identificadores como texto, sin perder ceros
- un título que empieza por `=` queda como texto en Excel y con `'` en el CSV
- listas desplegables en `Marca` y `Prioridad`, en todas las filas de datos
- primera fila fija, autofiltro y hoja `Información`
- `Enlace` con hipervínculo cuando hay URL, y "Sin enlace público" cuando no

## 3. Medir el efecto de los términos nuevos

- Reporta por cada término de `include`, y por cada sinónimo que trajo, cuántos procesos lo cumplen y en cuántos es el único que coincide.
- Reporta por cada frase de `ignore_phrases` cuántos procesos salen de la búsqueda porque esa era su única coincidencia. Si salen por la combinación de varias frases, cuéntalos aparte.
- Agrega al comando `report` una opción para comparar con otra salida: por cada búsqueda, cuántos procesos entran, cuántos salen y 15 al azar de cada grupo, con semilla fija, referencia, entidad, título y término.
- Compara la configuración de `config/baselines/searches-v0.2.yml` contra la nueva **sobre la misma descarga y con el mismo `--now`** (`--cache-dir` ya permite reutilizar las páginas). Así la diferencia viene de los términos y no de datos nuevos.

## 4. Correr completo en GitHub Actions

1. Cuando pasen las pruebas, actualiza el workflow manual para generar los cuatro archivos y la comparación. No publiques en Pages ni programes ejecuciones diarias.
2. Súbelo y ejecútalo.
3. Descarga el artefacto y deja los cuatro archivos en `site/data/`, en el computador del dueño. Esa carpeta está en `.gitignore`: no la subas.
4. Guarda el reporte en `docs/reports/task-03.md` y súbelo. Los registros de Actions piden iniciar sesión, y así se puede revisar sin entrar.

## 5. Reporte final

En `docs/reports/task-03.md` y, resumido, en la conversación:

- pruebas que pasaron y que fallaron
- filas esperadas, filas recibidas, procesos únicos y procesos en la salida
- cantidad `open`, `no_deadline` y `closed`
- cantidad por `record_type`, sin modalidad y vigentes sin enlace público
- por búsqueda: total y vigentes, antes y después
- resultados de la sección 3
- columnas del Excel, con su orden
- duración, memoria máxima y tamaño de cada archivo
- enlace de la ejecución
- diferencias entre el SPEC y los datos reales, y todo lo que no se pudo probar

Al terminar, detente. El dueño abrirá el Excel en Excel y en Google Sheets antes de aprobar.

## 6. Entrega de sesión (handoff)

Mantén `HANDOFF.md` con el mismo formato y las mismas reglas de `docs/tasks/task-02.md`, sección 5. Actualízalo al terminar cada una de las secciones 1 a 4 y después del reporte final. Registra ahí que el usuario aprobó la tarea 2 el 2026-12-22.
