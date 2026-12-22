# SPEC: Buscador de procesos del SECOP II

Versión 0.3 · 2026-12-22 · Primera versión (prueba) · Para construir con Claude Code

## 1. Objetivo

Una página web pública, sin servidor ni registro, para buscar procesos de contratación del SECOP II, filtrarlos y descargarlos en Excel. Los temas de interés son configuración, nunca código.

**Usuarios**
- El dueño del repositorio, que mantiene sus búsquedas guardadas (agua, por ahora).
- Cualquier persona con el enlace, que puede usar esas búsquedas, crear las suyas y descargar los datos.

**Fuera de alcance en esta versión**
- Leer o automatizar el portal `community.secop.gov.co`. Tiene reCAPTCHA; no se evade ni se resuelve. Solo se enlaza.
- Cuentas de usuario y sincronización de marcas entre equipos.
- SECOP I, alertas, descarga de documentos y resumen con IA (ver sección 11).

## 2. Arquitectura

```
datos.gov.co (API Socrata)
      │  cada noche, GitHub Actions + Python
      ▼
limpiar → deduplicar → calcular estado → aplicar búsquedas guardadas
      │
      ▼
processes.json + processes.xlsx + processes.csv + status.json
      │  despliegue como artefacto de Pages
      ▼
Página estática (filtros locales + consulta en vivo opcional)
```

- El pipeline **reconstruye todo cada noche**. La fuente no permite detectar cambios por registro (ver 3.2), así que no hay lógica incremental.
- Los datos generados se publican como artefacto de Pages y **no se guardan en git**, para que el repositorio no crezca cada día.

## 3. Fuente de datos

Procesos: `https://www.datos.gov.co/resource/p6dx-8zbt.json`
Archivos de 2026 (fase futura): `https://www.datos.gov.co/resource/dmgg-8hin.json`; se cruza `proceso` con `id_del_portafolio`.

Licencia declarada: CC BY-SA 4.0. La página y los archivos descargables deben citar la fuente (Agencia Nacional de Contratación Pública, Colombia Compra Eficiente) y la licencia.

### 3.1 Volumen medido

Corrida completa del 2026-12-22 en GitHub Actions: 2 min 40 s y 1.006 MB de memoria.

| Medida | Resultado |
|---|---|
| Filas de modalidades competitivas desde 2025-01-01 | 338.756 |
| Procesos únicos | 268.296 |
| Procesos en la salida | 11.222 |
| De ellos: `open` / `no_deadline` / `closed` | 555 / 1.412 / 9.255 |
| `processes.json` | 12,6 MB (2,15 MB comprimido) |

"Competitivas" = todas menos `Contratación régimen especial` y `Contratación directa`. Las variantes `(con ofertas)`, `No Definido`, `Subasta de prueba` y `Solicitud de información a los Proveedores` sí se incluyen y se identifican (sección 5).

### 3.2 Particularidades comprobadas

1. `:updated_at` es igual en todas las filas. No sirve para actualizar de forma incremental.
2. `estado_de_apertura_del_proceso` no es confiable: marca "Abierto" procesos ya cerrados. No usarlo.
3. Un mismo proceso aparece varias veces, una por fase, con distinto `id_del_proceso` y `urlproceso`, pero igual `id_del_portafolio`.
4. Hay registros en borrador, cancelados o en aprobación que tienen fecha de cierre futura.
5. Muchos registros publicados no traen `fecha_de_recepcion_de`.
6. El texto mezcla tildes y mayúsculas de forma irregular ("HIDROLÓGICA", "HIDRAULICO", "PRESTACIoN").
7. `$q` busca palabras exactas y devolvió 0 resultados donde `like` encontró 3. No usarlo.
8. Hay valores de relleno: "No Definido", "No definido", "No Defenido", "No Adjudicado", "No Aplica", "No Especificado".
9. Los datos van atrás del portal. La carga del 21 de diciembre llegaba hasta publicaciones del 16; la del 22, hasta el 20.
10. `urlproceso` llega como objeto `{"url": "..."}` y a veces apunta a la página de inicio de sesión.
11. `fecha_de_publicacion_del`, `fecha_de_ultima_publicaci` y `fecha_de_recepcion_de` ya vienen en hora de Colombia, sin indicarlo; coinciden con el portal. **No convertirlas.** Los campos `fecha_de_publicacion` y `fecha_de_publicacion_fase*` vienen 5 horas atrasados; no usarlos.
12. Una fase anterior puede seguir como "Publicado" cuando la más reciente ya está en "Evaluación" (ejemplo: `CAR-CM-012-2026`). Por eso se deduplica antes de calcular el estado.
13. La fuente corta los títulos a 200 caracteres y las descripciones a 500. La búsqueda no ve lo que queda por fuera.
14. El sufijo de fase aparece en `referencia_del_proceso` y también en `nombre_del_procedimiento`.
15. Existe el estado "Abierto". Ninguno tenía cierre futuro; se trata como `closed`.
16. Una misma referencia la pueden usar varias entidades (`CMA-007-2026` la usan 7). Los procesos se identifican por `id_del_portafolio`, nunca por la referencia.
17. Falla puntual de la fuente: entre el 3 de diciembre de 2026 a las 19:16 y el 4 a las 15:00, muchos registros quedaron con la modalidad "No Definido", sin fase ni enlace público. Puede haber procesos competitivos ahí. No se sabe si la fuente lo corregirá ni si se repetirá.
18. Algunos procesos vigentes con modalidad real tampoco traen fase ni enlace público (130 de 555 en la corrida del 22 de diciembre).

## 4. Búsquedas guardadas (sin nada quemado en el código)

Archivo `config/searches.yml`. Agregar un tema = agregar un bloque.

```yaml
defaults:
  published_since: 2025-01-01
  excluded_modalities:
    - Contratación régimen especial
    - Contratación directa
  record_types:
    information_request:
      - Solicitud de información a los Proveedores
    undetermined:
      - Subasta de prueba

synonyms:
  - ["movimiento en masa", "movimientos en masa", "remocion en masa", "deslizamiento*"]
  - ["avenida torrencial", "avenidas torrenciales", "avalancha*", "creciente subita", "crecientes subitas"]
  - ["ptap", "planta de tratamiento de agua potable", "plantas de tratamiento de agua potable"]
  - ["ptar", "planta de tratamiento de aguas residuales", "plantas de tratamiento de aguas residuales"]

searches:
  - id: hydrology
    name: Hidrología e hidráulica
    include: ["hidrolog*", "hidraulic*", "cuenca*", "caudal*", "batimetr*"]
    ignore_phrases:
      - "red hidraulic*"
      - "redes hidraulic*"
      - "instalacion hidraulic*"
      - "instalaciones hidraulic*"
      - "excavadora hidraulic*"
      - "excavadoras hidraulic*"
      - "bomba hidraulic*"
      - "bombas hidraulic*"
      - "cilindro hidraulic*"
      - "cilindros hidraulic*"
      - "aceite hidraulic*"
      - "aceites hidraulic*"
      - "gato hidraulic*"
      - "gatos hidraulic*"
      - "electro hidraulic*"
      - "concreto hidraulic*"
      - "pavimento hidraulic*"
      - "cuenca sedimentaria"
      - "cuencas sedimentarias"
    exclude: ["hidrocarburo*"]
    unspsc_prefixes: []

  - id: flood_risk
    name: Inundaciones y movimientos en masa
    include:
      - "inundacion*"
      - "control de crecientes"
      - "avenida torrencial"
      - "jarillon*"
      - "dragado*"
      - "mitigacion del riesgo"
      - "movimiento en masa"
    ignore_phrases: []
    exclude: ["seguros"]
    unspsc_prefixes: []

  - id: water_supply
    name: Acueducto y saneamiento
    include: ["acueducto*", "alcantarillado*", "agua potable", "ptap", "ptar"]
    ignore_phrases: []
    exclude: []
    unspsc_prefixes: []
```

Los términos son un punto de partida; el dueño los ajusta. `id` es interno; la página y el Excel muestran `name`.

**Reglas de coincidencia**
- Se busca en `nombre_del_procedimiento` y `descripci_n_del_procedimiento`, cada uno por separado.
- Texto y términos se normalizan igual: minúsculas, sin tildes, espacios colapsados.
- `*` al final significa prefijo de palabra. Sin `*`, coincide la palabra o frase completa.
- **`exclude`:** si aparece en cualquiera de los dos campos, el proceso no entra a esa búsqueda. Se evalúa sobre el texto original.
- **`ignore_phrases`:** opcional. Cada frase se tapa en el texto antes de buscar los `include`. Si queda otra coincidencia, el proceso entra.
  - Todas las frases se ubican sobre el texto original y se tapan juntas, así que el orden de la lista no importa.
  - Con `*`, se tapa la palabra completa. El espacio tapado separa: no puede formar una frase nueva con lo que queda a los lados.
- Un proceso entra si, después de tapar, cumple algún `include` o si cumple algún `unspsc_prefixes`, y no cumple ningún `exclude`.
- `exclude` e `ignore_phrases` afectan solo a su propia búsqueda.
- **`synonyms`:** opcional. Cada grupo reúne palabras o frases equivalentes. Si un término de `include` pertenece a un grupo, se busca también todo el grupo.
  - Vale para todas las búsquedas: las guardadas, las que cree cualquier usuario y el texto libre de la página. Una búsqueda se puede salir con `use_synonyms: false`.
  - Un término pertenece a un grupo si es igual a uno de sus miembros, sin contar el `*` final, o si lo cubre un miembro con `*`: "deslizamientos" pertenece por `deslizamiento*`.
  - No se aplica a `exclude` ni a `ignore_phrases`, para no ocultar procesos sin que se note.
  - Se expande una sola vez. Un término no puede pertenecer a dos grupos; si pasa, la configuración da error.
  - El resultado indica la palabra que de verdad coincidió, no la que se escribió.
  - No corrige errores de escritura ni adivina equivalencias: solo usa los grupos escritos.
- `unspsc_prefixes` compara contra `codigo_principal_de_categoria` y `categorias_adicionales`, sin el prefijo `V1.`.
- Un proceso puede pertenecer a varias búsquedas (`matched_searches`).
- Una palabra se compone de `[0-9a-z]` después de normalizar, para que Python y JavaScript coincidan.
- La misma lógica existe en Python y en JavaScript. Ambas se prueban con un solo archivo de casos, `tests/fixtures/matching_cases.json`. Ese archivo trae sus propias búsquedas y sinónimos de ejemplo y **no depende de `searches.yml`**: cambiar términos o sinónimos no puede romper las pruebas.

## 5. Contenido de la base de datos

**Descarga:** modalidades competitivas que cumplan `fecha_de_publicacion_del >= published_since` **o** `fecha_de_recepcion_de` futura. Se piden solo las columnas necesarias.
- Páginas con orden estable (`$order=:id`), para no repetir ni saltar filas.
- Antes de paginar se consulta `count(*)` con el mismo filtro. Si las filas recibidas difieren en más de 0,5%, el pipeline falla.

**Orden del proceso:** descargar → limpiar → deduplicar → calcular estado → aplicar búsquedas → armar los conjuntos A y B.

Unión de dos conjuntos:
- **A.** Todos los procesos vigentes, de cualquier tema. Así la página sirve para otras personas.
- **B.** Todos los procesos desde `published_since` que coincidan con alguna búsqueda guardada.

**Deduplicación:** una fila por `id_del_portafolio`; se conserva la de `fecha_de_ultima_publicaci` más reciente. En caso de empate, la de `fecha_de_publicacion_del` más reciente y luego la de número mayor en `id_del_proceso`. Si falta el identificador, se usa `id_del_proceso`.

**Estado calculado (`deadline_status`)**, en hora de Colombia (`America/Bogota`):

| Valor | Condición |
|---|---|
| `open` | Estado "Publicado" y fecha de cierre futura |
| `no_deadline` | Estado "Publicado" y sin fecha de cierre |
| `closed` | Todo lo demás |

La página recalcula `open`/`closed` al abrirse, porque los datos pueden tener horas o días. En el conjunto A entran `open` y también `no_deadline` publicados en los últimos 30 días. Al cumplirlos salen de la base, salvo que coincidan con una búsqueda guardada.

**Tipo de registro (`record_type`)**, según `defaults.record_types`:

| Valor | Se muestra como | Condición |
|---|---|---|
| `information_request` | Solicitud de información | Modalidad en la lista `information_request` |
| `undetermined` | Sin determinar | Modalidad en la lista `undetermined`, o sin modalidad |
| `tender` | Convocatoria | Todas las demás |

**Columnas**

| Campo | Origen |
|---|---|
| `process_id` | `id_del_portafolio` |
| `reference` | `referencia_del_proceso`, sin el sufijo de fase |
| `record_type` | calculado |
| `entity`, `entity_tax_id` | `entidad`, `nit_entidad` |
| `department`, `city` | `departamento_entidad`, `ciudad_entidad` |
| `title`, `description` | `nombre_del_procedimiento` sin el sufijo de fase, `descripci_n_del_procedimiento` |
| `modality`, `contract_type` | `modalidad_de_contratacion` (o "Sin modalidad informada"), `tipo_de_contrato` |
| `phase`, `status` | `fase`, `estado_del_procedimiento` |
| `base_price` | `precio_base` (COP) |
| `published_at`, `last_published_at` | `fecha_de_publicacion_del`, `fecha_de_ultima_publicaci` |
| `deadline_at`, `deadline_status` | `fecha_de_recepcion_de`, calculado |
| `unspsc_codes` | códigos principal y adicionales |
| `awarded_supplier`, `awarded_value` | `nombre_del_proveedor`, `valor_total_adjudicacion` |
| `matched_searches` | calculado |
| `url` | `urlproceso.url`; vacío si es la página de inicio de sesión |

- Los valores de relleno (3.2, punto 8) se convierten en vacío (`null`). **Excepción:** una modalidad vacía o de relleno se guarda como "Sin modalidad informada", para poder filtrarla.
- Las fechas se guardan con `-05:00`, sin cambiar la hora.
- El sufijo de fase se quita solo si su contenido es una fase vista en los datos.
- `url` queda vacía si es la página de inicio de sesión o si el dominio no es `secop.gov.co`. La página y el Excel muestran entonces "Sin enlace público".

## 6. Página

En español, usable en celular. HTML, CSS y JavaScript sin framework ni paso de compilación.

**Filtros:** búsqueda guardada, texto libre, vigencia, tipo de registro, departamento, modalidad, enlace (disponible o sin enlace público), rango de cuantía, rango de cierre y de publicación.
**Texto libre:** usa las reglas y los sinónimos de la sección 4. Muestra qué palabras se agregaron y permite desactivarlas con "Incluir sinónimos", activo al abrir.
**Orden inicial:** vigentes, con el cierre más próximo primero.
**Tipo de registro:** al abrir se ve todo; las solicitudes de información y los registros sin determinar llevan una etiqueta.
**Sin enlace público:** el proceso muestra un aviso con la referencia y la entidad para buscarlo en el portal, y un botón para copiar la referencia.
**Siempre visible:** fecha de la última actualización, publicación más reciente incluida y número de resultados.

**Mis búsquedas**
- Cualquiera puede crear, editar y borrar búsquedas en la página, con las mismas reglas de la sección 4. Se guardan en `localStorage` y no cambian las del repositorio.
- Se puede partir de una copia de una búsqueda guardada.
- Cada búsqueda usa los sinónimos del repositorio, y el usuario puede agregar los suyos. También quedan en su navegador y viajan en el enlace de "Compartir".
- La base local trae todos los procesos vigentes, pero el histórico solo de las búsquedas guardadas. Al usar una búsqueda propia, la página lo advierte y ofrece "Buscar en todo el SECOP".
- "Compartir" genera un enlace con la búsqueda y los filtros en la URL.
- Se pueden exportar como YAML para pegarlas en `searches.yml`.

**Buscar en todo el SECOP**
- Consulta la API en vivo desde el navegador, con límite de 1.000 resultados y aviso si hay más.
- Envía las variantes con y sin tilde de cada término, incluidos sus sinónimos, y luego aplica la coincidencia local.
- Si la API falla, muestra un mensaje claro y la base local sigue funcionando.

**Enlace al portal:** botón "Buscar lo más reciente en el portal", que abre la búsqueda pública del SECOP II, con una nota sobre el rezago de los datos.

**Seguridad:** los textos vienen de terceros. Insertarlos con `textContent`, nunca con `innerHTML`. Solo enlazar a dominios `secop.gov.co`.

## 7. Descarga y marcas en Excel

**Descargar**, visible sin registro:
- **Base completa:** `processes.xlsx` y `processes.csv` (UTF-8 con BOM), generados cada noche.
- **Resultados filtrados:** `.xlsx` generado en el navegador.

**Formato del Excel**
- Hoja `Procesos`: encabezados en español, primera fila fija, autofiltro, fechas y valores con tipo real.
- Las tres primeras columnas son para el usuario: `Marca` (lista desplegable: Me interesa, En revisión, Descartado, Presentado), `Prioridad` (Alta, Media, Baja) y `Notas`.
- Los valores internos se muestran en español: vigencia (Vigente, Sin fecha de cierre, Cerrado), tipo de registro y nombre de cada búsqueda.
- La columna `Enlace` dice "Disponible", con el hipervínculo al proceso, o "Sin enlace público". Así sirve para filtrar y para abrir.
- La columna `Identificador` (`process_id`) siempre va, porque de ella depende "Actualizar mi Excel".
- Hoja `Información` con fuente, licencia, fecha de actualización, filtros aplicados y la aclaración de que la vigencia corresponde a esa fecha.
- Todo texto de la fuente se escribe como texto, nunca como fórmula.
- Debe abrir en Excel y en Google Sheets con filtros y listas funcionando.

**Formato del CSV**
- Mismas columnas de datos y encabezados que el Excel, sin las tres del usuario y con una columna `URL`.
- Separado por comas, UTF-8 con BOM. Fechas como `AAAA-MM-DD HH:MM:SS`, en hora de Colombia. Valores sin separador de miles.
- Anteponer `'` a los textos que empiecen con `=`, `+`, `-`, `@`, tabulación o retorno de carro.

**Definición única de columnas:** `config/columns.json` contiene campo, encabezado, tipo y ancho, y las etiquetas en español de los valores internos. La usan Python y JavaScript, para que el archivo nocturno y el del navegador sean iguales.

**Actualizar mi Excel**
- El usuario carga su archivo anterior y recibe uno nuevo con los datos del día y sus marcas, prioridades y notas intactas. Se cruza por `process_id`.
- Las filas marcadas que ya no estén en la base se conservan.
- Todo ocurre en el navegador. El archivo no se sube a ningún servidor.

## 8. Estructura del repositorio

```
config/searches.yml        # búsquedas guardadas y sinónimos
config/columns.json        # columnas y etiquetas de los archivos descargables
src/secop/config.py        # lectura y validación de searches.yml
src/secop/client.py        # consultas, paginación, reintentos
src/secop/transform.py     # limpieza, deduplicación, estado calculado
src/secop/matching.py      # reglas de la sección 4
src/secop/pipeline.py      # orden del proceso
src/secop/export.py        # json, csv, xlsx
src/secop/report.py        # reporte y comparación entre corridas
src/secop/cli.py           # python -m secop.cli build --output site/data
site/index.html, app.js, matching.js, excel.js, styles.css
tests/                     # pytest, sin acceso a la red
.github/workflows/refresh.yml
environment.yml            # micromamba, entorno "secop", Python 3.12
README.md
```

- Nombres de funciones y variables en inglés estadounidense; interfaz y README en español.
- Python con anotaciones de tipo. Bibliotecas de JavaScript con versión fija y guardadas en el repositorio.
- Sin claves ni tokens en el código. El token de Socrata es opcional y va como secreto de Actions.
- Pausas y reintentos con espera creciente ante errores 429 y 5xx.

**Automatización (`refresh.yml`):** una vez al día y también manual. Si la descarga falla, llega con menos del 80% de las filas anteriores o no pasa las pruebas, **no despliega** y queda la versión anterior.

## 9. Tareas para Code, en orden

Detenerse al final de cada tarea y mostrar el resultado antes de seguir.

1. **Prueba de conexión. Hecha el 2026-12-22:** GitHub Actions leyó una fila de la API (HTTP 200 en 0,55 s). Si más adelante se bloquea el acceso, el plan B es correr el pipeline en el computador del dueño y subir el resultado.
2. **Pipeline en Python. Aprobada el 2026-12-22.** Corrida completa en GitHub Actions con `processes.json` y `status.json`.
3. **Ajustes de la versión 0.3 y exportación** a CSV y Excel.
4. **Página** con filtros y descarga.
5. **Mis búsquedas, consulta en vivo y "Actualizar mi Excel".**
6. **Automatización diaria** y publicación en Pages.

## 10. Criterios de aceptación

- [ ] Agregar o cambiar una búsqueda en `searches.yml` cambia los resultados sin tocar código ni pruebas. No hay términos temáticos en `src/` ni en `site/*.js`.
- [ ] "hidrologia", "HIDROLOGÍA" e "Hidrología" dan el mismo resultado.
- [ ] Python y JavaScript pasan los mismos casos de coincidencia.
- [ ] Buscar "deslizamientos" también trae procesos que dicen "movimientos en masa" o "remoción en masa", y al revés.
- [ ] Agregar un sinónimo en `searches.yml` amplía los resultados sin tocar código ni pruebas.
- [ ] Una frase de `ignore_phrases` no hace entrar un proceso, pero tampoco lo saca si hay otra coincidencia.
- [ ] El proceso `CO1.BDOS.11279010` (`CMA-007-2026`), que aparece en dos fases, queda en una sola fila, con la fase "Presentación de oferta".
- [ ] `CAR-CM-012-2026` queda en una sola fila, con el estado de su fase más reciente.
- [ ] Las fechas de publicación y de cierre coinciden con las del portal, sin corrimiento de 5 horas.
- [ ] Ningún proceso cancelado, en borrador o con cierre pasado aparece como vigente.
- [ ] Los procesos sin fecha de cierre se ven aparte y siguen en la base hasta cumplir 30 días de publicados.
- [ ] Los procesos sin modalidad se pueden filtrar como "Sin modalidad informada", y los que no tienen enlace, como "Sin enlace público".
- [ ] Las solicitudes de información se distinguen de las convocatorias y se pueden ocultar.
- [ ] Una persona sin cuenta descarga la base completa con un clic.
- [ ] Un Excel con marcas, pasado por "Actualizar mi Excel", conserva el 100% de las marcas y notas.
- [ ] La base inicial (JSON comprimido) pesa menos de 10 MB. Si pesa más, avisar antes de recortar datos.
- [ ] El pipeline completo termina en menos de 30 minutos en Actions. Si no, avisar.
- [ ] Una descarga fallida no reemplaza los datos publicados.

## 11. Después de esta versión

1. Documentos de cada proceso, con el conjunto de archivos. Falta comprobar que los enlaces descarguen sin captcha.
2. Aviso de procesos nuevos por búsqueda guardada.
3. Análisis de mercado: entidades, adjudicatarios y valores.
4. SECOP I.
5. Resumen de pliegos con IA.

## 12. Por verificar

- Efecto de los términos y sinónimos nuevos de la sección 4: cuántos procesos entran y salen por cada búsqueda (tarea 3).
- Tamaño de `processes.xlsx` y `processes.csv` (tarea 3).
- Que el Excel abra bien en Google Sheets, con filtros y listas (tarea 3, lo prueba el dueño).
- Si la fuente corrige los registros del 3 y 4 de diciembre (3.2, punto 17).
- GitHub desactiva las tareas programadas de repositorios públicos tras 60 días sin actividad. Documentar en el README cómo reactivarla.
