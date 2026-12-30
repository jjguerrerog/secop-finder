# SPEC: Buscador de procesos del SECOP II

Versión 0.6 · 2026-12-29 · Primera versión (prueba) · Para construir con Claude Code

## 1. Objetivo

Una página web pública, sin servidor ni registro, para buscar procesos de contratación del SECOP II, filtrarlos y descargarlos en Excel. Los temas de interés son configuración, nunca código.

**Usuarios**
- El dueño del repositorio, que mantiene sus búsquedas guardadas (agua, por ahora).
- Cualquier persona con el enlace, que puede usar esas búsquedas, crear las suyas y descargar los datos.

**Fuera de alcance en esta versión**
- Leer o automatizar el portal `community.secop.gov.co`. Tiene reCAPTCHA; no se evade ni se resuelve. Solo se enlaza.
- Cuentas de usuario y sincronización de marcas entre equipos.
- SECOP I, alertas, copia o descarga masiva de documentos y resumen con IA (ver sección 11). Sí se enlazan los documentos.

## 2. Arquitectura

```
datos.gov.co (API Socrata)
      │  cada noche, GitHub Actions + Python
      ▼
limpiar → deduplicar → calcular estado → aplicar búsquedas guardadas
      │
      ▼
processes.json + processes.xlsx + processes.csv + config.json + status.json
      │  despliegue como artefacto de Pages
      ▼
Página estática (filtros locales + consulta en vivo opcional)
```

- El pipeline **reconstruye todo cada noche**. La fuente no permite detectar cambios por registro (ver 3.2), así que no hay lógica incremental.
- Los datos generados se publican como artefacto de Pages y **no se guardan en git**, para que el repositorio no crezca cada día.

## 3. Fuente de datos

Procesos: `https://www.datos.gov.co/resource/p6dx-8zbt.json`

Conjuntos de apoyo, para los enlaces (sección 5). Se cruzan con `id_del_portafolio`:

| Conjunto | Identificador | Campo de cruce |
|---|---|---|
| Contratos electrónicos | `jbjy-vk9h` | `proceso_de_compra` |
| Archivos 2026 | `dmgg-8hin` | `proceso` |
| Archivos 2025 | `h4m3-b4e2` | `proceso` |

Hay un conjunto de archivos por año. Los identificadores van en la configuración, porque en 2027 habrá que agregar uno.

Licencia declarada: CC BY-SA 4.0. La página y los archivos descargables deben citar la fuente (Agencia Nacional de Contratación Pública, Colombia Compra Eficiente) y la licencia.

### 3.1 Volumen medido

Corrida completa del 2026-12-22 con la versión 0.3, en GitHub Actions: 233 s y 1.010 MB de memoria.

| Medida | Resultado |
|---|---|
| Filas de modalidades competitivas desde 2025-01-01 | 339.958 |
| Procesos únicos | 269.306 |
| Procesos en la salida | 10.821 |
| De ellos: `open` / `no_deadline` / `closed` | 884 / 1.368 / 8.569 |
| `processes.json` | 12,4 MB (2,06 MB comprimido) |
| `processes.csv` / `processes.xlsx` | 8,7 MB / 2,4 MB |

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
17. La fuente ha fallado por tandas, y en esas filas `urlproceso` apunta a la página de inicio de sesión:
    - Del 3 de diciembre de 2026 a las 19:16 al 4 a las 15:00: también sin fase y con la modalidad "No Definido". Puede haber procesos competitivos ahí.
    - Del 14 al 16 de diciembre de 2026: sin fase, pero con modalidad.
    - No se sabe si la fuente lo corregirá ni si se repetirá. En la corrida del 22 de diciembre, 1.442 de los 2.252 vigentes o sin fecha de cierre no traían enlace.
18. De esos 1.442: 8 tienen enlace en otra fase, 24 en el conjunto de contratos y 1.108 tienen archivos en los conjuntos de archivos. Solo unos 520 tienen un documento útil para decidir (aviso, invitación, pliego, estudios previos); los demás son facturas, pólizas o certificados.
19. Los enlaces de archivos (`url_descarga_documento`) descargan de inmediato, sin captcha (probado por el dueño con un PDF).
20. El conjunto de archivos va más atrás que el de procesos: el 22 de diciembre llegaba hasta archivos del 15.
21. 318 títulos traen un sufijo de fase incompleto, por el corte a 200 caracteres. No se quita. 556 procesos traen la referencia como título; en ellos solo la descripción sirve para buscar.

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
  document_datasets: [dmgg-8hin, h4m3-b4e2]
  document_priority:
    - aviso de convocatoria
    - aviso convocatoria
    - pliego*
    - invitacion
    - solicitud de cotizacion
    - solicitud de informacion
    - estudios previos
    - estudio previo
    - terminos de referencia
    - anexo tecnico
    - ficha tecnica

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
      - "plan municipal de gestion del riesgo"
      - "planes municipales de gestion del riesgo"
      - "estudio basico de gestion del riesgo"
      - "estudios basicos de gestion del riesgo"
      - "estudio detallado de gestion del riesgo"
      - "estudios detallados de gestion del riesgo"
    ignore_phrases:
      - "marco del plan municipal de gestion del riesgo"
      - "desarrollo del plan municipal de gestion del riesgo"
      - "ejecucion del plan municipal de gestion del riesgo"
      - "cumplimiento del plan municipal de gestion del riesgo"
    exclude: ["seguros", "poda*", "ferreteria*"]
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

**Enlace (`url`) y su origen (`url_type`)**. Se usa el primero que exista:

| Orden | `url_type` | De dónde sale | Se muestra como |
|---|---|---|---|
| 1 | `process` | `urlproceso.url` de la fila conservada | Disponible |
| 2 | `other_phase` | `urlproceso.url` de otra fila del mismo proceso; la más reciente que tenga | Otra fase |
| 3 | `contract` | `urlproceso.url` del conjunto de contratos, si lleva a `OpportunityDetail` | Disponible |
| 4 | `document` | El archivo que primero cumpla `document_priority` | Documento |
| 5 | `none` | Nada; `url` queda vacía | Sin enlace público |

- Los pasos 3 y 4 solo se consultan para los procesos de la salida que siguen sin enlace, en lotes.
- `document_priority` se compara con el nombre del archivo normalizado, con `_`, `-` y `.` como espacios, y con las reglas de palabra de la sección 4 (`*` incluido). Gana la primera frase de la lista; en caso de empate, el archivo cargado más recientemente. Si ninguno cumple, no se enlaza un documento cualquiera.
- Solo se aceptan direcciones de `secop.gov.co` que no sean la página de inicio de sesión.
- Si un conjunto de apoyo falla, la corrida sigue sin ese paso, lo registra en `status.json` y avisa. No impide publicar.
- La base se reconstruye cada noche: si la fuente se corrige, vuelve el enlace normal.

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
| `url`, `url_type` | ver la tabla de enlaces |
| `document_name` | nombre del archivo, solo si `url_type` es `document` |

- Los valores de relleno (3.2, punto 8) se convierten en vacío (`null`). **Excepción:** una modalidad vacía o de relleno se guarda como "Sin modalidad informada", para poder filtrarla.
- Un valor de 0 en `base_price` o `awarded_value` significa que la fuente no lo informó: se guarda vacío.
- Las fechas se guardan con `-05:00`, sin cambiar la hora.
- El sufijo de fase se quita solo si su contenido es una fase vista en los datos.

**`config.json`:** el pipeline publica con los datos las búsquedas, los sinónimos, el contenido de `columns.json`, `document_datasets` y `document_priority`. La página los lee de ahí; no tiene copias escritas en el código.

## 6. Página

En español, usable en celular (desde 360 px de ancho). HTML, CSS y JavaScript sin framework ni paso de compilación.

**Filtros:** búsqueda guardada, texto libre, palabras por excluir, vigencia, tipo de registro, departamento, modalidad, enlace, rango de cuantía, rango de cierre y de publicación.

**Texto libre:** busca en título, descripción, entidad y referencia, con la normalización de la sección 4.
- Las palabras se separan por espacios y deben aparecer todas, en cualquier orden y campo. Cada una vale como prefijo: "acued" encuentra "acueducto".
- Lo que va entre comillas se busca como frase exacta.
- Aplica los sinónimos de la sección 4 a cada palabra o frase. Si el texto completo pertenece a un grupo, se trata como una frase, aunque no lleve comillas.
- Muestra qué palabras se agregaron y permite desactivarlas con "Incluir sinónimos", activo al abrir.

**Excluir palabras:** un campo aparte, junto al texto libre, que oculta los procesos que contengan alguna de esas palabras.
- Busca solo en título y descripción, no en la entidad ni en la referencia.
- **Se separa por comas**, y basta con que aparezca una de las partes. Cada parte es una palabra o una frase completa: `construcción de vías, interventoría` excluye esa frase y esa palabra, nunca "de".
- La última palabra de cada parte vale como prefijo: "construccion" también oculta "construcciones". Entre comillas se excluye la frase exacta; una coma dentro de las comillas no separa.
- El texto de ayuda lo dice: "Separe con comas. Ejemplo: construcción de vías, interventoría".
- No influyen tildes ni mayúsculas. No aplica sinónimos, para no ocultar procesos sin que se note.
- Se combina con los demás filtros, incluidas las búsquedas guardadas.
- Dice cuántos procesos ocultó y permite quitar la exclusión con un clic.
- Queda escrita en la hoja `Información` del Excel filtrado.

**Los resultados son lo primero:** al abrir, el título del primer resultado se ve sin bajar, tanto a 1280×720 como a 360×740.
- Las descargas no van entre los filtros y los resultados. Van en un botón "Descargar" junto al número de resultados, que abre las opciones.
- El botón al portal y la nota sobre el rezago van después de los resultados o dentro de ese mismo menú.
- En celular quedan a la vista el texto libre y un botón "Filtros", que dice cuántos hay activos. Los demás filtros van plegados ahí.
- "Ver documentos" va en la misma fila que el enlace principal de cada resultado, no debajo de los demás datos.

**Cuantía vacía:** se muestra "No informada".
**Datos viejos:** si la última actualización tiene más de 48 horas, la página lo advierte.

**Orden inicial:** vigentes, con el cierre más próximo primero.
**Tipo de registro:** al abrir se ve todo; las solicitudes de información y los registros sin determinar llevan una etiqueta.
**Enlace:** cada proceso muestra su enlace y dice de qué tipo es: "Ver proceso", "Ver otra fase" o "Abrir documento", con el nombre del archivo.
**Sin enlace público:** muestra un aviso con la referencia y la entidad para buscarlo en el portal, un botón para copiar la referencia y el botón al portal.
**Documentos:** en cualquier proceso, "Ver documentos" consulta en vivo los conjuntos de archivos y lista nombre, tipo, tamaño, fecha de carga y enlace. Primero los que cumplen `document_priority`. Se consulta solo al hacer clic. Si no hay resultados, aclara que esos datos llegan con varios días de atraso; si la API falla, lo dice y lo demás sigue funcionando.
**Siempre visible:** fecha de la última actualización, publicación más reciente incluida y número de resultados.

**Mis búsquedas**
- Cualquiera puede crear, editar, duplicar y borrar búsquedas en la página. Se guardan en `localStorage` y no cambian las del repositorio. Si el navegador no permite guardar, la página lo dice y la búsqueda funciona hasta cerrarla.
- Se puede empezar de cero o de una copia de una búsqueda guardada.
- El formulario pide un nombre y las palabras por incluir. Las palabras por excluir, las frases por ignorar, los sinónimos propios y "Usar sinónimos" van en "Opciones avanzadas".
- Las listas se separan por comas y siguen las reglas de la sección 4: aquí el prefijo solo vale con `*`. La ayuda lo explica con un ejemplo.
- Cada búsqueda usa los sinónimos del repositorio y los propios. Si una palabra queda en dos grupos, el formulario lo señala y no guarda.
- Antes de guardar muestra cuántos procesos de la base cumplen la búsqueda, y cuántos por cada palabra.
- Aparecen en el mismo selector que las guardadas, en un grupo aparte.
- La base local trae todos los procesos vigentes, pero el histórico solo de las búsquedas guardadas. Al usar una búsqueda propia, la página lo advierte y ofrece "Buscar en todo el SECOP".
- Se pueden exportar como YAML para pegarlas en `searches.yml`.

**Compartir**
- Genera un enlace con los filtros y, si es una búsqueda propia, con su definición. Va después de `#`, así no se envía al servidor.
- Quien lo abre ve los resultados y puede guardar la búsqueda. Nunca se guarda sola ni reemplaza una existente.
- Un enlace dañado, demasiado largo o de una versión desconocida muestra un mensaje claro y la página abre normal.
- Lo que llega en el enlace es texto de terceros: se valida (tipos, máximo 50 palabras y 100 caracteres cada una) y se muestra con `textContent`.

**Buscar en todo el SECOP**
- Consulta la API en vivo desde el navegador, solo al hacer clic, con la búsqueda y el texto libre activos.
- Trae máximo 1.000 filas, las publicadas más recientemente. Si hay más, lo dice y sugiere acortar las fechas.
- Permite elegir desde qué fecha (por defecto, 2025-01-01). Solo modalidades competitivas, con una casilla para incluir contratación directa y régimen especial.
- La API distingue tildes. Por cada palabra se envían la forma sin tilde, una por cada vocal con tilde y, si tiene "n", la forma con "ñ". Luego se aplica la coincidencia local, que decide.
- Se limpia, se deduplica y se calcula el estado con las mismas reglas de la sección 5, probadas con un archivo de casos común a Python y JavaScript.
- Los resultados se muestran en la misma lista, con un aviso de que son en vivo y un botón para volver a la base. Los demás filtros, "Ver documentos" y el Excel filtrado también funcionan sobre ellos.
- Muestra el avance y permite cancelar. Si la API falla, muestra un mensaje claro y la base local sigue funcionando.

**Enlace al portal:** botón "Buscar lo más reciente en el portal", que abre la búsqueda pública del SECOP II, con una nota sobre el rezago de los datos.

**Seguridad:** los textos vienen de terceros. Insertarlos con `textContent`, nunca con `innerHTML`. Solo enlazar a dominios `secop.gov.co`.

## 7. Descarga y marcas en Excel

**Descargar**, visible sin registro:
- **Base completa:** `processes.xlsx` y `processes.csv` (UTF-8 con BOM), generados cada noche.
- **Resultados filtrados:** `.xlsx` generado en el navegador.

**Formato del Excel**
- Hoja `Procesos`: encabezados en español, primera fila fija, autofiltro, fechas y valores con tipo real.
- Las tres primeras columnas son para el usuario: `Marca` (lista desplegable: Me interesa, En revisión, Descartado, Presentado), `Prioridad` (Alta, Media, Baja) y `Notas`.
- Los valores internos se muestran en español: vigencia (Vigente, Sin fecha de cierre, Cerrado), tipo de registro y tipo de enlace.
- Una columna por cada búsqueda guardada, con su `name` como encabezado: dice "Sí" si el proceso coincide y queda vacía si no. Reemplaza la columna que juntaba los nombres, porque al filtrarla se perdían los procesos de varias búsquedas.
- La columna `Enlace` dice "Disponible", "Otra fase" o "Documento", con el hipervínculo, o "Sin enlace público". Así sirve para filtrar y para abrir.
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
- Puede elegir entre actualizar solo los procesos de su archivo o agregar también los nuevos que cumplan los filtros activos de la página.
- Las filas con marca, prioridad o notas que ya no estén en la base se conservan con sus últimos datos. Las que no tienen nada escrito y ya no están, salen; la página dice cuántas.
- Una columna "Novedad" indica: Nuevo, Cambió, Sin cambios o Ya no está en la base.
- Las columnas que el usuario haya agregado se conservan al final. Los colores y otros formatos propios no se conservan, y la página lo advierte antes.
- Funciona con un archivo guardado desde Excel o descargado de Google Sheets.
- Todo ocurre en el navegador. El archivo no se sube a ningún servidor y el original no se modifica.

## 8. Estructura del repositorio

```
config/searches.yml        # búsquedas guardadas y sinónimos
config/columns.json        # columnas y etiquetas de los archivos descargables
src/secop/config.py        # lectura y validación de searches.yml
src/secop/client.py        # consultas, paginación, reintentos
src/secop/transform.py     # limpieza, deduplicación, estado calculado
src/secop/matching.py      # reglas de la sección 4
src/secop/links.py         # enlaces de respaldo de la sección 5
src/secop/pipeline.py      # orden del proceso
src/secop/export.py        # json, csv, xlsx y config.json
src/secop/report.py        # reporte y comparación entre corridas
src/secop/cli.py           # python -m secop.cli build --output site/data
site/index.html, app.js, matching.js, excel.js, styles.css
tests/                     # pytest, sin acceso a la red
.github/workflows/refresh.yml
start_page.bat             # abre la página local con doble clic (Windows)
environment.yml            # micromamba, entorno "secop", Python 3.12
README.md
```

- Nombres de funciones y variables en inglés estadounidense; interfaz y README en español.
- Python con anotaciones de tipo. Bibliotecas de JavaScript con versión fija y guardadas en el repositorio.
- Sin claves ni tokens en el código. El token de Socrata es opcional y va como secreto de Actions.
- Pausas y reintentos con espera creciente ante errores 429 y 5xx.

**Automatización (`refresh.yml`):** una vez al día, y también manual. Está programada a las 09:17 UTC, pero GitHub la atrasa: del 23 al 29 de diciembre de 2026 corrió todos los días, entre las 10:40 a. m. y las 3:00 p. m. de Colombia. Por eso la página y el README dicen "una vez al día", sin prometer una hora.
- Orden: pruebas → pipeline → comprobaciones → publicación en Pages.
- **No publica**, y queda la versión anterior, si fallan las pruebas o la descarga, si falta alguno de los cinco archivos o si las filas recibidas son menos del 80% de las publicadas.
- La cifra anterior se lee del `status.json` publicado. Si responde 404, es la primera publicación y se omite esa comprobación; con cualquier otro error, no publica.
- Solo una publicación a la vez.
- Publica únicamente la carpeta `site/`.
- La página pide los datos de forma que el navegador siempre compruebe si hay una versión nueva.

**En el computador del dueño:** `start_page.bat` abre la página local con doble clic.

## 9. Tareas para Code, en orden

Detenerse al final de cada tarea y mostrar el resultado antes de seguir.

1. **Prueba de conexión. Hecha el 2026-12-22:** GitHub Actions leyó una fila de la API (HTTP 200 en 0,55 s). Si más adelante se bloquea el acceso, el plan B es correr el pipeline en el computador del dueño y subir el resultado.
2. **Pipeline en Python. Aprobada el 2026-12-22.** Corrida completa en GitHub Actions con `processes.json` y `status.json`.
3. **Ajustes de la versión 0.3 y exportación** a CSV y Excel. **Aprobada el 2026-12-22.**
4. **Ajustes de la versión 0.4 y página** con filtros, documentos y descarga. **Aprobada el 2026-12-22.**
5. **Ajustes de la versión 0.5 y publicación:** página pública en Pages, con actualización diaria. **Aprobada el 2026-12-29.**
6. **Ajustes de la versión 0.6, Mis búsquedas, Compartir y Buscar en todo el SECOP.**
7. **Actualizar mi Excel.**

## 10. Criterios de aceptación

- [ ] Agregar o cambiar una búsqueda en `searches.yml` cambia los resultados sin tocar código ni pruebas. No hay términos temáticos en `src/` ni en `site/*.js`.
- [ ] "hidrologia", "HIDROLOGÍA" e "Hidrología" dan el mismo resultado.
- [ ] Excluir `construcción de vías` sin comillas oculta solo los procesos con esa frase.
- [ ] Una búsqueda propia sigue ahí al volver a abrir la página, y su enlace muestra lo mismo en otro navegador.
- [ ] "Buscar en todo el SECOP" encuentra "hidrología" escrita con y sin tilde.
- [ ] Excluir "construcción", "construccion" o "CONSTRUCCIÓN" oculta los mismos procesos, y la página dice cuántos.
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
- [ ] Un proceso sin enlace propio muestra otra fase, el contrato o un documento útil, si existe, y dice cuál es.
- [ ] Si fallan los conjuntos de apoyo, la base se genera igual.
- [ ] Al filtrar una búsqueda guardada en Excel aparecen todos sus procesos, también los que están en otra.
- [ ] "Ver documentos" lista los archivos de un proceso y sus enlaces descargan.
- [ ] La página se puede usar en un celular de 360 px de ancho.
- [ ] Al abrir la página se ve el primer resultado sin bajar, en computador y en celular.
- [ ] Las solicitudes de información se distinguen de las convocatorias y se pueden ocultar.
- [ ] Una persona sin cuenta descarga la base completa con un clic.
- [ ] Un Excel con marcas, pasado por "Actualizar mi Excel", conserva el 100% de las marcas y notas.
- [ ] La base inicial (JSON comprimido) pesa menos de 10 MB. Si pesa más, avisar antes de recortar datos.
- [ ] El pipeline completo termina en menos de 30 minutos en Actions. Si no, avisar.
- [ ] Una descarga fallida no reemplaza los datos publicados.
- [ ] La página pública se actualiza sola cada día y dice de cuándo son sus datos.

## 11. Después de esta versión

1. Descargar juntos los documentos de un proceso, o buscar dentro de ellos.
2. Aviso de procesos nuevos por búsqueda guardada.
3. Análisis de mercado: entidades, adjudicatarios y valores.
4. SECOP I.
5. Resumen de pliegos con IA.

## 12. Por verificar

- Cuánto tarda la API en responder a "Buscar en todo el SECOP" con búsquedas de muchas palabras (tarea 6).
- Si la fuente vuelve a cargar publicaciones recientes: el 29 de diciembre de 2026 la más reciente era del 22.
- Si la fuente corrige los registros de las dos tandas de diciembre (3.2, punto 17).
- En 2027: agregar el nuevo conjunto de archivos a `document_datasets`. Documentado en el README.
- GitHub desactiva las tareas programadas de repositorios públicos tras 60 días sin actividad. Documentar en el README cómo reactivarla.
