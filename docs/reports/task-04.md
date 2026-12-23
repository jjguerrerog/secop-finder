# Reporte de la tarea 4: ajustes de la versión 0.4 y página

Fecha: 2026-12-22 · SPEC versión 0.4 · Ejecución: <https://github.com/jjguerrerog/secop-finder/actions/runs/51204263720>

## Resumen

- Pruebas: 165 de Python y 11 de JavaScript (Node) pasaron; ninguna falló. Pasaron en Actions (juntas, en el workflow manual) y en el computador del dueño.
- Corrida completa en Actions con el código final de las partes A y B y la configuración v0.4, comparada contra `config/baselines/searches-v0.3.yml` sobre la misma descarga y con el mismo `--now`.
- Los cinco archivos de esa corrida (`processes.json`, `processes.csv`, `processes.xlsx`, `config.json`, `status.json`) están en `site/data/` del computador del dueño, sin subirlos a git. La prueba en el navegador (B4) se hizo con esos mismos archivos.
- Página: los 27 filtros probados dan el mismo número que el conteo en Python, a 360 y a 1280 px. "Ver documentos", copiar la referencia y las dos descargas funcionan. El Excel filtrado no tiene diferencias de celdas con el nocturno.
- Falta probar a mano (lo hace el dueño): abrir un archivo desde "Ver documentos" o "Abrir documento", y abrir el Excel filtrado en Excel y en Google Sheets. Detalle al final.

## Abrir la página en el computador del dueño (Windows)

En una terminal, dentro de la carpeta del repositorio:

```
micromamba run -r D:\micromamba -n secop python -m http.server 8000 --directory site
```

Luego abrir <http://localhost:8000/> en el navegador. Para cerrarla, `Ctrl+C` en la terminal.

Usa los archivos que estén en `site/data/`. No sirve abrir `site/index.html` con doble clic: lo probé en Edge y dice "No se pudieron cargar los datos", porque el navegador no deja leer los datos desde un archivo local. También está en `README.md`.

## Números de la corrida

| Medida | Resultado |
|---|---:|
| Filas esperadas (`count(*)`) / recibidas | 339.955 / 339.955 |
| Procesos únicos | 269.303 |
| Procesos en la salida | 10.729 |
| Vigentes (conjunto A) | 2.126 |
| Conjunto B (búsquedas desde 2025-01-01) | 8.669 |

**Por estado**

| Estado | En la salida |
|---|---:|
| `open` | 758 |
| `no_deadline` | 1.368 |
| `closed` | 8.603 |

**Por tipo de registro y por `url_type`.** «Vigentes» = conjunto A.

| | En la salida | Vigentes |
|---|---:|---:|
| `record_type` = `tender` | 7.745 | 664 |
| `record_type` = `information_request` | 1.605 | 94 |
| `record_type` = `undetermined` | 1.379 | 1.368 |
| `url_type` = `process` | 9.275 | 691 |
| `url_type` = `other_phase` | 8 | 7 |
| `url_type` = `contract` | 36 | 24 |
| `url_type` = `document` | 484 | 482 |
| `url_type` = `none` | 926 | 922 |

**Conjuntos de apoyo** (procesos de la salida sin enlace propio):

| Paso | Conjunto | Resultado | Procesos consultados | Filas | Procesos con filas | Enlaces agregados |
|---|---|---|---:|---:|---:|---:|
| contract | `jbjy-vk9h` | bien | 1.446 | 37 | 37 | 36 |
| document | `dmgg-8hin` (archivos 2026) | bien | 1.410 | 8.672 | 1.076 | 484 |
| document | `h4m3-b4e2` (archivos 2025) | bien | 1.410 | 0 | 0 | 0 |

## Búsquedas, antes (v0.3) y después (v0.4)

Procesos publicados desde 2025-01-01; misma descarga y mismo `--now` en las dos corridas.

| Búsqueda | Total antes | Total después | `open` antes | `open` después | `no_deadline` antes | `no_deadline` después | Entran | Salen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `hydrology` | 1.385 | 1.385 | 12 | 12 | 4 | 4 | 0 | 0 |
| `flood_risk` | 553 | 585 | 3 | 3 | 0 | 0 | 52 | 20 |
| `water_supply` | 6.983 | 6.983 | 40 | 40 | 11 | 11 | 0 | 0 |

- `flood_risk`: los 20 que salen salen por el `exclude` nuevo, `poda*` o `ferreteria*`. Los 52 que entran vienen de las frases de planes y estudios de gestión del riesgo: `plan municipal de gestion del riesgo` (38 en total), `plan municipal para la gestion del riesgo` (7), `estudios basicos de gestion del riesgo` (8), `estudio detallado…` (3) y `estudios detallados…` (1).
- Algunos de los que entran no parecen de interés, porque la frase está en la descripción como justificación del gasto. Ejemplos de la muestra: extintores y mercados "en ejecución del plan municipal para la gestión del riesgo" (Anapoima), y un portal web (Sucre).
- `hydrology` y `water_supply` no cambiaron, como se esperaba: la v0.4 no tocó sus términos.

Las 15 muestras al azar de los que entran y salen están en el reporte generado, al final, sección "Comparación con `run-output/baseline-v0.3`".

## Recursos y archivos

| Medida | Resultado |
|---|---:|
| Duración del pipeline (con descarga) | 214,6 s; 3 min 35 s de reloj |
| De eso, consulta de enlaces de respaldo | 32,4 s |
| Memoria máxima | 1.054,8 MB (medida por Python); 1.080.092 KB (`/usr/bin/time`) |
| `processes.json` | 12,79 MB (2,07 MB comprimido con gzip) |
| `processes.csv` | 8,52 MB |
| `processes.xlsx` | 2,42 MB |
| `config.json` | 7,5 KB |
| `status.json` | 11,6 KB |
| ExcelJS (`site/vendor/exceljs-4.4.0/exceljs.min.js`), solo al pedir el Excel filtrado | 0,95 MB |

La duración varía con la descarga: la corrida de la parte A tardó 337 s con el mismo código del pipeline (<https://github.com/jjguerrerog/secop-finder/actions/runs/51185201448>).

## Pruebas

| Grupo | Pasaron | Fallaron |
|---|---:|---:|
| Python (`pytest`), en Actions y en el computador | 165 | 0 |
| JavaScript (`node --test`), en Actions y en el computador | 11 | 0 |

Además de las pruebas de la parte A (enlaces, fallas de los conjuntos de apoyo, columnas por búsqueda, mismas filas en JSON, CSV y Excel), se agregaron:

- `tests/js/matching.test.mjs`: `site/matching.js` contra el mismo `tests/fixtures/matching_cases.json` que usa Python, y contra `tests/fixtures/free_text_cases.json` (23 casos de texto libre, sección 6), que también corre en Python. También: frases tapadas en otro orden, tildes y mayúsculas, sinónimos sin cadena, y prioridad de archivos igual a `links.py`.
- `tests/test_browser_excel.py`: arma con Node el Excel de la página (`site/excel.js` + ExcelJS) y lo compara con el nocturno, celda por celda.
- Ningún término temático en `site/*.js` (`tests/test_pipeline.py`).

## Prueba en el navegador (B4)

Script: `scripts/browser_check.py`. Microsoft Edge 159 sin ventana (Playwright), con la página servida desde el computador y los datos de la corrida de arriba. Todo lo de esta sección pasó a 360 px (como celular, con pantalla táctil) y a 1280 px.

**Cada filtro comparado con un conteo en Python** (mismas reglas, `secop.matching`):

| Filtro | Página = Python |
|---|---:|
| Sin filtros | 10.729 |
| Búsqueda guardada: Hidrología e hidráulica / Inundaciones… / Acueducto… | 1.385 / 585 / 6.983 |
| Texto: `acueducto` | 2.433 |
| Texto: `"agua potable"` (frase exacta) | 3.084 |
| Texto: `deslizamientos` con sinónimos / sin sinónimos | 146 / 21 |
| Texto: `ptap` | 883 |
| Texto: `movimientos en masa` (grupo completo, frase) | 146 |
| Texto: `raquira acued` (prefijos, las dos palabras) | 4 |
| Vigencia: solo Vigente / solo Sin fecha de cierre / solo Cerrado | 758 / 1.368 / 8.603 |
| Ocultar solicitudes de información | 9.124 |
| Departamento: Distrito Capital de Bogotá | 1.759 |
| Modalidad: Sin modalidad informada | 1.379 |
| Enlace: Disponible / Otra fase / Documento / Sin enlace público | 9.311 / 8 / 484 / 926 |
| Cuantía desde 100 millones / hasta 50 millones / entre 10 y 20 millones | 3.954 / 5.904 / 822 |
| Cierre entre 2026-12-22 y 2026-12-29 | 409 |
| Publicación del 1 al 15 de diciembre de 2026 | 1.911 |
| Combinado: búsqueda guardada + solo vigentes + texto | 1 |

27 filtros en total, con 0 diferencias en cada ancho. "Disponible" suma `process` y `contract` (9.275 + 36), porque las dos llevan esa etiqueta en `config/columns.json`.

**Lo demás:**

- Carga: con cualquiera de los tres archivos de datos bloqueado, la página dice "No se pudieron cargar los datos…" y no muestra filtros vacíos.
- "Ver documentos" (proceso `CO1.BDOS.11325486`): consulta la API en vivo y lista 2 archivos. El primero es el mismo que eligió el pipeline ("FICHA TECNICA - TRANSPORTE 2027.pdf"), y todas las direcciones son de `secop.gov.co`. Con la API bloqueada, dice que no pudo consultar y la página sigue filtrando.
- Copiar la referencia, en un proceso sin enlace: el portapapeles queda con "SDM-COT-115-2026".
- Base completa: `processes.xlsx` y `processes.csv` descargados desde la página son idénticos byte a byte a los de `site/data/`.
- Excel filtrado (búsqueda Hidrología e hidráulica), abierto con openpyxl y comparado con el nocturno: 1.385 filas, con los mismos identificadores, el mismo orden y los mismos encabezados que el conteo de Python, y 0 celdas distintas. Primera fila fija (`A2`), autofiltro `A1:AC1386`, las mismas listas desplegables, y en la hoja `Información` los filtros aplicados.
- Excel completo hecho con el código de la página (Node), comparado con el nocturno: 10.730 filas en `Procesos` y 13 en `Información`, 0 celdas distintas.
- Teclado: el primer Tab va a "Saltar a los resultados", el segundo a la búsqueda y el tercero a "Incluir sinónimos" (Espacio lo cambia). Ningún campo sin etiqueta.
- Sin desplazamiento horizontal en ninguno de los dos anchos.
- Errores en la consola: solo los dos de las consultas bloqueadas a propósito.
- Contraste (WCAG), calculado sobre los colores de `site/styles.css`: mínimo 6,4:1, en modo claro y en oscuro.

**Tiempo hasta que se puede usar** (datos cargados, filtros listos y primeros 25 resultados dibujados). Todas las mediciones de hoy, con los dos juegos de datos (partes A y B):

| Caso | Tiempo |
|---|---:|
| 1280 px | 0,29 a 0,54 s |
| 360 px | 0,22 a 0,37 s |
| 360 px, procesador 4 veces más lento | 0,86 a 1,99 s |
| 360 px, procesador 6 veces más lento | 1,38 a 4,25 s |
| 360 px, modo oscuro | 0,21 a 0,37 s |

La variación es grande porque el computador tenía otros programas abiertos; no lo controlé. Estas cifras no incluyen la red: el servidor está en el mismo computador y entrega el JSON sin comprimir.

Capturas:

- Carga a 1280 px: ![Carga a 1280 px](img/task-04-load-1280.png)
- Carga a 360 px con el procesador 4 veces más lento: ![Carga a 360 px, procesador limitado](img/task-04-load-360-cpu4x.png)
- 360 px en modo oscuro: ![Modo oscuro a 360 px](img/task-04-load-360-dark.png)
- "Ver documentos" abierto, filtro "Documento", 1280 px: ![Ver documentos](img/task-04-documents-1280.png)

## Diferencias entre el SPEC y los datos reales

1. **Documentos útiles: 482 vigentes en lugar de unos 520 (SPEC 3.2, punto 18; tarea 4, A5).** `document_priority` se compara con las reglas de palabra de SPEC §4: frase completa, salvo que termine en `*`. Por eso "pliego" no encuentra "pliegos". Con prefijo implícito saldrían unos 10 más (medido sobre 1.461 procesos en la parte A). La diferencia restante puede venir de otro criterio en la cifra de referencia; no lo pude comprobar. También cambió la base: hoy hay 1.076 procesos con archivos, de 1.410 consultados; el SPEC dice 1.108 de 1.442.
2. **`flood_risk`: entran 52 en lugar de unos 60 (tarea 4, A5).** Salen 20, como decía la referencia. Ver la sección de búsquedas: varios de los que entran no parecen de interés.
3. **El conjunto de archivos 2025 (`h4m3-b4e2`) no aportó nada.** Todos los procesos sin enlace son de 2026. Queda en la configuración, porque los del conjunto B desde 2025 podrían necesitarlo.
4. **`fecha_carga` solo trae la fecha (SPEC §5, empate "el archivo cargado más recientemente").** Si dos archivos cumplen la misma frase y se cargaron el mismo día, gana el de `id_documento` mayor.
5. **Otra fase y contrato** coinciden con el SPEC: 7 y 24 vigentes (la referencia: 8 y 24).
6. **Menos vigentes que en la tarea 3** (758 `open` hoy frente a 884). Las corridas fueron a distinta hora del mismo día, con la misma versión de la fuente (modificada el 22 de diciembre a las 07:44 GMT). Los procesos que cierran entre una corrida y otra pasan a `closed`.
7. **Base inicial (SPEC §10):** 2,07 MB comprimida, menos de 10 MB. Pipeline: 3 min 35 s, menos de 30 min.

## Cambios fuera de lo pedido

- `src/secop/matching.py`: al tapar frases de `ignore_phrases`, el filtro rápido no tenía en cuenta los términos que empiezan con un signo. Lo encontré al escribir la versión en JavaScript. No afecta la configuración actual: ningún término empieza ni termina con un signo. Hay un caso nuevo en `matching_cases.json` que falla con el código anterior.
- `config.json` traía `source_last_modified` vacío. Ya está corregido, con una prueba que falla sin la corrección. La corrección es posterior a la corrida de arriba, así que el `config.json` de `site/data/` todavía lo trae vacío. No se nota: la página toma esa fecha de `processes.json`.
- `README.md`: cómo abrir la página, cómo correr las pruebas, bibliotecas incluidas y qué hacer en 2027 con el nuevo conjunto de archivos.

## Lo que no se pudo probar

- **Abrir un archivo desde "Ver documentos" o "Abrir documento".** El portal del SECOP responde 403 (su cortafuegos) al navegador automático. Comprobé que las direcciones sean de `secop.gov.co` y que sean las que entrega la API; según SPEC 3.2, punto 19, el dueño ya descargó un PDF a mano. Debe probarlo de nuevo desde la página.
- **Abrir el Excel filtrado en Excel y en Google Sheets**, con sus filtros, listas e hipervínculos (lo hace el dueño). openpyxl solo confirma que están en el archivo.
- **Un celular real y la red.** Solo simulé un celular más lento. No medí la descarga de los 12,8 MB de JSON (2,07 MB comprimidos) ni si GitHub Pages los comprime: eso se ve en la tarea 6.
- **Otros navegadores.** Solo probé Edge (Chromium). No probé Firefox ni Safari.
- **Lector de pantalla.** Solo probé el teclado, las etiquetas y el contraste calculado.
- No revisé si hay una versión de ExcelJS más nueva que la 4.4.0, ni sus avisos de seguridad.

---

# Reporte generado por `secop.cli report`

Copia de `run-output/report.md` del artefacto `pipeline-output`.

## Resultado del pipeline

- Generado: 2026-12-22T19:05:06-05:00 · Fuente modificada: Tue, 22 Dec 2026 07:44:38 GMT
- Filas esperadas (count): 339,955
- Filas recibidas: 339,955
- Procesos únicos: 269,303 (sin fecha de publicación: 82; filas sin identificador: 0)
- Procesos en la salida: 10,729 (conjunto A vigentes: 2,126; conjunto B búsquedas desde 2025-01-01: 8,669)
- Publicación más reciente incluida: 2026-12-20T20:14:06-05:00

### Estado calculado

| Estado | Todos los procesos únicos | En la salida |
|---|---:|---:|
| `open` | 758 | 758 |
| `no_deadline` | 1,369 | 1,368 |
| `closed` | 267,176 | 8,603 |

### Tipo de registro, modalidad y enlace

«Vigentes» = conjunto A (`open`, y `no_deadline` de los últimos 30 días).

| | En la salida | Vigentes |
|---|---:|---:|
| `record_type` = `tender` | 7,745 | 664 |
| `record_type` = `information_request` | 1,605 | 94 |
| `record_type` = `undetermined` | 1,379 | 1,368 |
| Sin modalidad informada | 1,379 | 1,368 |
| Sin enlace público | 926 | 922 |

### Enlaces por tipo (`url_type`)

| `url_type` | En la salida | Vigentes |
|---|---:|---:|
| `process` | 9,275 | 691 |
| `other_phase` | 8 | 7 |
| `contract` | 36 | 24 |
| `document` | 484 | 482 |
| `none` | 926 | 922 |

### Conjuntos de apoyo

| Paso | Conjunto | Resultado | Procesos consultados | Lotes | Filas | Procesos con filas | Enlaces agregados |
|---|---|---|---:|---:|---:|---:|---:|
| contract | `jbjy-vk9h` | bien | 1,446 | 15 | 37 | 37 | 36 |
| document | `dmgg-8hin` | bien | 1,410 | 15 | 8,672 | 1,076 | 484 |
| document | `h4m3-b4e2` | bien | 1,410 | 15 | 0 | 0 | 0 |

### Búsquedas guardadas (procesos desde published_since)

| Búsqueda | Total | open | no_deadline |
|---|---:|---:|---:|
| `hydrology` Hidrología e hidráulica | 1,385 | 12 | 4 |
| `flood_risk` Inundaciones y movimientos en masa | 585 | 3 | 0 |
| `water_supply` Acueducto y saneamiento | 6,983 | 40 | 11 |

### Efecto de cada término (procesos publicados desde published_since)

«Único» = es el único término que coincide en esa búsqueda y no hay coincidencia por UNSPSC.

#### `hydrology` Hidrología e hidráulica

| Término | Sinónimo de | Procesos | Único |
|---|---|---:|---:|
| `hidrolog*` |  | 88 | 66 |
| `hidraulic*` |  | 882 | 850 |
| `cuenca*` |  | 384 | 378 |
| `caudal*` |  | 54 | 43 |
| `batimetr*` |  | 15 | 12 |

| Frase de `ignore_phrases` | Procesos que salen solo por ella |
|---|---:|
| `red hidraulic*` | 31 |
| `redes hidraulic*` | 100 |
| `instalacion hidraulic*` | 0 |
| `instalaciones hidraulic*` | 8 |
| `excavadora hidraulic*` | 4 |
| `excavadoras hidraulic*` | 0 |
| `bomba hidraulic*` | 1 |
| `bombas hidraulic*` | 12 |
| `cilindro hidraulic*` | 0 |
| `cilindros hidraulic*` | 0 |
| `aceite hidraulic*` | 0 |
| `aceites hidraulic*` | 1 |
| `gato hidraulic*` | 1 |
| `gatos hidraulic*` | 2 |
| `electro hidraulic*` | 1 |
| `concreto hidraulic*` | 16 |
| `pavimento hidraulic*` | 3 |
| `cuenca sedimentaria` | 0 |
| `cuencas sedimentarias` | 3 |
| (combinación de varias frases) | 2 |

#### `flood_risk` Inundaciones y movimientos en masa

| Término | Sinónimo de | Procesos | Único |
|---|---|---:|---:|
| `inundacion*` |  | 176 | 113 |
| `control de crecientes` |  | 0 | 0 |
| `avenida torrencial` |  | 13 | 3 |
| `avenidas torrenciales` | `avenida torrencial` | 32 | 2 |
| `avalancha*` | `avenida torrencial` | 1 | 1 |
| `creciente subita` | `avenida torrencial` | 1 | 0 |
| `crecientes subitas` | `avenida torrencial` | 4 | 2 |
| `jarillon*` |  | 16 | 16 |
| `dragado*` |  | 34 | 34 |
| `mitigacion del riesgo` |  | 222 | 191 |
| `movimiento en masa` |  | 23 | 15 |
| `movimientos en masa` | `movimiento en masa` | 49 | 26 |
| `remocion en masa` | `movimiento en masa` | 44 | 21 |
| `deslizamiento*` | `movimiento en masa` | 37 | 24 |
| `plan municipal de gestion del riesgo` |  | 38 | 38 |
| `plan municipal para la gestion del riesgo` |  | 7 | 7 |
| `planes municipales de gestion del riesgo` |  | 0 | 0 |
| `estudio basico de gestion del riesgo` |  | 0 | 0 |
| `estudios basicos de gestion del riesgo` |  | 8 | 6 |
| `estudio detallado de gestion del riesgo` |  | 3 | 1 |
| `estudios detallados de gestion del riesgo` |  | 1 | 0 |

#### `water_supply` Acueducto y saneamiento

| Término | Sinónimo de | Procesos | Único |
|---|---|---:|---:|
| `acueducto*` |  | 2,410 | 1,306 |
| `alcantarillado*` |  | 2,002 | 1,087 |
| `agua potable` |  | 3,084 | 2,161 |
| `ptap` |  | 513 | 34 |
| `planta de tratamiento de agua potable` | `ptap` | 379 | 0 |
| `plantas de tratamiento de agua potable` | `ptap` | 233 | 0 |
| `ptar` |  | 677 | 171 |
| `planta de tratamiento de aguas residuales` | `ptar` | 326 | 118 |
| `plantas de tratamiento de aguas residuales` | `ptar` | 105 | 30 |

### Columnas del Excel (hoja `Procesos`), en orden

| # | Encabezado | Campo | Tipo |
|---:|---|---|---|
| 1 | Marca | (usuario) | lista: Me interesa, En revisión, Descartado, Presentado |
| 2 | Prioridad | (usuario) | lista: Alta, Media, Baja |
| 3 | Notas | (usuario) | texto libre |
| 4 | Vigencia | `deadline_status` | label |
| 5 | Cierre | `deadline_at` | datetime |
| 6 | Tipo de registro | `record_type` | label |
| 7 | Hidrología e hidráulica | `matched_searches` = `hydrology` | search |
| 8 | Inundaciones y movimientos en masa | `matched_searches` = `flood_risk` | search |
| 9 | Acueducto y saneamiento | `matched_searches` = `water_supply` | search |
| 10 | Entidad | `entity` | text |
| 11 | Título | `title` | text |
| 12 | Cuantía (COP) | `base_price` | number |
| 13 | Departamento | `department` | text |
| 14 | Ciudad | `city` | text |
| 15 | Modalidad | `modality` | text |
| 16 | Tipo de contrato | `contract_type` | text |
| 17 | Publicación | `published_at` | datetime |
| 18 | Última publicación | `last_published_at` | datetime |
| 19 | Fase | `phase` | text |
| 20 | Estado | `status` | text |
| 21 | Referencia | `reference` | text |
| 22 | Enlace | `url` | link |
| 23 | Documento enlazado | `document_name` | text |
| 24 | Descripción | `description` | text |
| 25 | Códigos UNSPSC | `unspsc_codes` | list |
| 26 | Adjudicatario | `awarded_supplier` | text |
| 27 | Valor adjudicado (COP) | `awarded_value` | number |
| 28 | NIT entidad | `entity_tax_id` | text |
| 29 | Identificador | `process_id` | text |

El CSV tiene las mismas columnas sin las tres del usuario, y una columna `URL` después de `Enlace`.

### Recursos

- Duración del pipeline: 214.6 s
- Memoria máxima (proceso Python): 1054.8 MB
- processes.json: 12.79 MB (12,788,879 bytes)
- processes.json comprimido (gzip): 2.07 MB (2,070,953 bytes)
- processes.csv: 8.52 MB (8,518,007 bytes)
- processes.xlsx: 2.42 MB (2,416,231 bytes)
- config.json: 0.01 MB (7,536 bytes)
- Consulta de enlaces de respaldo: 32.4 s

### Muestra al azar (semilla 20261222, hasta 10 por búsqueda)

#### `hydrology`

| Referencia | Título | Término | Estado |
|---|---|---|---|
| C.D 743 DE 2025 | C.D 743 DE 2025 | cuenca* | closed |
| CVC SABS 755 2026 | LIMPIEZA Y DESCOLMATACION MUNICIPIO DE CALIMA | hidraulic* | closed |
| SAMC-MTA-CAM-003-2026 | PRESTAR EL SERVICIO DE MANTENIMIENTO PREVENTIVO Y CORRECTIVO A MONTO AGOTABLE DE PTAP; PTAR; SISTEMAS HIDRÁULICOS; EQUIPOS DE BOMBEO Y COMPONENTES ASOCIADOS DEL CENTRO AGROINDUSTRIAL DEL META (Manifes | hidraulic* | closed |
| MCSASI004-2025 | SERVICIO DE MANTENIMIENTO PREVENTIVO Y CORRECTIVO CON SUMINISTRO DE REPUESTOS Y MANO DE OBRA PARA EL PARQUE AUTOMOTOR DEL MUNICIPIO DE CAMPOALEGRE HUILA (INCLUYENDO MAQUINARIA PESADA; BUSES Y VEHÍCULO | hidraulic* | closed |
| FGN-026-COTIZACIONES MANTENIMIENTO EQUIPOS DE VOL | MANTENIMIENTO PREVENTIVO; COMPROBACIÓN INTERMEDIA O CALIBRACIÓN DE EQUIPOS DE VOLUMEN; HUMEDAD; TEMPERATURA; SONIDO; PH; POTENCIAL DE HIDRÓGENO; CONDUCTIVIDAD; CAUDAL; TURBIDEZ Y PRESIÓN | caudal* | closed |
| SASI-006-2025 | SUMINISTRO DE TUBERÍAS Y ACCESORIOS HIDRÁULICOS Y SANITARIOS PARA  LA OPTIMIZACIÓN DE LOS SISTEMAS DE ACUEDUCTO; SANEAMIENTO BÁSICO Y  DRENAJE DEL MUNICIPIO DE GUACA; SANTANDER; TANTO EN SU ZONA URBAN | hidraulic* | closed |
| RFI-110-2025 | PRESTACIÓN DE SERVICIOS DE CONSULTORIA PARA LA ELABORACIÓN DEL  DIAGNÓSTICO Y LA FORMULACIÓN DE LOS PLANES DE MANEJO DE LAS  MICROCUENCAS DEL MUNCIPIO DE COTA; EN CONCORDANCIA CON EL PLAN DE  ORDENACI | cuenca* | closed |
| IP-2025-76 | Suministro e Instalación de Sistemas de tratamiento individuales de aguas residuales domesticas en la cuenca del rio Guamuez en el corregimiento del Encano | cuenca* | closed |
| CARDER CD CI 854-2026 ESTUFAS Y STARD | CONTRATO Y/O CONVENIO INTERADMINISTRATIVO | cuenca* | closed |
| CI-018-2025 | CONTRATO INTERADMINISTRATIVO POR ADMINISTRACIÓN DELEGADA PARA RECUPERAR LA CAPACIDAD HIDRÁULICA DE LAS QUEBRADAS LA IRACA Y LA TOLDA; IMPLEMENTANDO ACCIONES PARA LA MITIGACIÓN DEL RIESGO Y PROTECCIÓN | hidraulic* | closed |

#### `flood_risk`

| Referencia | Título | Término | Estado |
|---|---|---|---|
| SAMC-112-CENACTOLEMAIDA-2025 | CONTRATAR EL SERVICIO DE MANTENIMIENTO DE PISTAS-MAQUETA DE BALANCEO Y CAIDAS; MAQUETA  DESLIZAMIENTO Y CAIDAS DE LA ESCUELA DE PARACAIDISMO MILITAR - ESPAM ; PARA LA VIGENCIA 2025 (Manifestación de i | deslizamiento* (sinónimo de movimiento en masa) | closed |
| MC-043-2026 | ADQUISICIÓN DE MATERIALES DESTINADOS A LA EJECUCIÓN DE OBRAS DE CONTENCIÓN; PROTECCIÓN DE MÁRGENES HÍDRICAS Y ESTABILIZACIÓN DE TALUDES; COMO MEDIDA DE MITIGACIÓN DEL RIESGO ASOCIADO A FENÓMENOS HIDRO | mitigacion del riesgo | closed |
| MC-CSR-CBC- 009-2026 | Contratar el mantenimiento preventivo y correctivo de los sistemas de saneamiento básico del Centro Biotecnológico del Caribe (CBC); incluyendo trampas de grasa; cajillas de inspección; pozos sépticos | dragado* | closed |
| MC-SGRD-006-2025 | CONSULTORÍA PRIMERA FASE  ACTUALIZACION PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES DE YUMBO | plan municipal de gestion del riesgo | closed |
| FLO-CONT-SAMC-007-2026 | PRESTACIÓN DE SERVICIOS DE APOYO LOGÍSTICO PARA EL DESARROLLO DE LA OFERTA INSTITUCIONAL REQUERIDA POR LA SECRETARÍA DE EDUCACIÓN; SECRETARÍA GENERAL; SECRETARÍA DE SALUD; SECRETARÍA DEL INTERIOR; SEG | mitigacion del riesgo | closed |
| OE 74 DE 2025 | INTERVENTORIA INTEGRAL PARA LA ELABORACIÓN DE ESTUDIOS DE DETALLE POR MOVIMIENTOS EN MASA EN EL ÁREA DE INFLUENCIA EN LA INSTITUCIÓN EDUCATIVA LAS ESTANCIAS DEL DISTRITO ESPECIAL DE CIENCIA; TECNOLOGÍ | movimientos en masa (sinónimo de movimiento en masa) | closed |
| MC-012-2026 | SUMINISTRO DE MATERIALES PARA LA EJECUCION DE OBRAS ORIENTADAS AL CONTROL Y LA REDUCCION DEL RIESGO POR AVENIDAS TORRENCIALES Y/O INUNDACIONES DEL MUNICIPIO DE CUMARAL META | inundacion*, avenidas torrenciales (sinónimo de avenida torrencial) | closed |
| COTIZACION-CORMAG-01-2026 | MANTENIMIENTO MEDIANTE DRAGADO DEL CANAL NAVEGABLE EN EL RÍO GRANDE DE LA MAGDALENA EN EL SECTOR DEL CANAL DE ACCESO AL PUERTO DE BARRANQUILLA PARA EL AÑO 2027 | dragado* | closed |
| LP-004-2026. | CONSTRUCCIÓN DE OBRAS DE MITIGACIÓN DEL RIESGO PARA EL CONTROL DE LA EROSIÓN EN ZONAS PRIORIZADAS DEL MUNICIPIO DE BUCARAMANGA; DEFINIDAS POR LA CDMB; COMO APOYO AL CUMPLIMIENTO DE ÓRDENES; ACCIONES J | mitigacion del riesgo | closed |
| 027-2025MIC | ESTUDIOS DE MITIGACIÓN DEL RIESGO PARA MANTENIMIENTO Y MEJORAMIENTO DEL COMPLEJO DEPORTIVO DEL MUNICIPIO DE BELALCAZAR CALDAS | mitigacion del riesgo | closed |

#### `water_supply`

| Referencia | Título | Término | Estado |
|---|---|---|---|
| PN MEBOG MIC 009 2025 | PRESTACIÓN DEL SERVICIO DE LAVADO DE TANQUES DE ALMACENAMIENTO DE AGUA POTABLE; LIMPIEZA DE POZOS SÉPTICOS; CONTROL DE PLAGAS; FUMIGACIÓN Y DESINFECCIÓN DE ARCHIVOS DOCUMENTALES; PARA LA POLICÍA METRO | agua potable | closed |
| IP010-2026 | CONSTRUCCIÓN DE REDES DE ALCANTARILLADO  SANITARIO Y OBRAS PARA EL MANEJO Y EVACUACIÓN  DE AGUAS SUPERFICIALES EN VARIOS SECTORES DE  MANAGRÚ; CABECERA MUNICIPAL DE EL CANTÓN DEL  SAN PABLO - CHOCÓ | alcantarillado* | closed |
| MC 008-056-2026 | ADQUISICIÓN DE KIT DE PRUEBAS DE AGUA POTABLE | agua potable | closed |
| DNI-MC-12-2025 | Prestación de servicios de toma de muestra de agua para la realización de análisis físico químico conforme con los parámetros normativos para agua potable y residual | agua potable | closed |
| SAMC 012 DE 2026 | SUSTITUCIÓN TRAMO DE ALCANTARILLADO Y OBRAS COMPLEMENTARIAS EN EL CORREGIMIENTO DE TIERRADENTRO - MUNICIPAL DE LIBANO TOLIMA | alcantarillado* | closed |
| CI004-2026 | Administracion de recursos para diseños de plan de optimizacion AA Sevilla | acueducto*, alcantarillado* | closed |
| CMI-017-2025 | ADMINISTRACIÓN DELEGADA DE RECURSOS PARA LA CONSTRUCCION DEL PLAN MAESTRO DE ALCANTARILLADO ETAPA II EN EL CORREGIMIENTO EL PRODIGIO DEL MUNICIPIO DE SAN LUIS; ANTIOQUIA | alcantarillado* | closed |
| SP-NDS-0014-2025 | MANTENIMIENTO POR LOTES FUMIGACIÓN - LAVADO DE TANQUES -TRAMPAS DE GRASAS | agua potable | closed |
| MB-SAMC-003-2026 | MEJORAMIENTO DE LOS SISTEMAS DE POTABILIZACIÓN Y DISTRIBUCIÓN; DE LOS ACUEDUCTOS DE LAS VEREDAS DE DIVAQUIA CENTRO Y BUNTIA MUNICIPIO DE BETÉITIVA (Manifestación de interés (Menor Cuantía)) (Presentac | acueducto* | closed |
| MC-SCR-0037-2025 | MC-SCR-0037-2025 | agua potable, ptap, planta de tratamiento de agua potable (sinónimo de ptap) | closed |

## Comparación con `run-output/baseline-v0.3`

Misma descarga y mismo `--now`; solo cambia la configuración de búsquedas.

| Búsqueda | Total antes | Total después | open antes | open después | no_deadline antes | no_deadline después | Entran | Salen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `hydrology` Hidrología e hidráulica | 1,385 | 1,385 | 12 | 12 | 4 | 4 | 0 | 0 |
| `flood_risk` Inundaciones y movimientos en masa | 553 | 585 | 3 | 3 | 0 | 0 | 52 | 20 |
| `water_supply` Acueducto y saneamiento | 6,983 | 6,983 | 40 | 40 | 11 | 11 | 0 | 0 |

### `hydrology`: 0 entran, 0 salen

Entran (hasta 15 al azar, semilla 20261222; término de la configuración nueva):

| Referencia | Entidad | Título | Término |
|---|---|---|---|
| (ninguno) | | | |

Salen (hasta 15 al azar; término de la configuración anterior y motivo):

| Referencia | Entidad | Título | Término anterior | Motivo |
|---|---|---|---|---|
| (ninguno) | | | | |

### `flood_risk`: 52 entran, 20 salen

Entran (hasta 15 al azar, semilla 20261222; término de la configuración nueva):

| Referencia | Entidad | Título | Término |
|---|---|---|---|
| CM-001-2025 | MUNICIPIO DE QUIMBAYA | CM-001-2025 | estudios basicos de gestion del riesgo |
| MIN - FRL - SGDS - 047 - 2026 | MUNICIPIO DE FORTUL | ACTUALIZACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES; EN EL MUNICIPIO DE FORTUL; DEPARTAMENTO DE ARAUCA. | plan municipal de gestion del riesgo |
| MA-MC-011-2026 | ALCALDIA MUNICIPIO DE ANOLAIMA | CONSULTORÍA PARA LA ACTUALIZACIÓN; SOCIALIZACIÓN Y VALIDACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES (PMGRD) Y DE LA ESTRATEGIA MUNICIPAL DE RESPUESTA A EMERGENCIAS (EMRE) DEL MUNICIPIO | plan municipal de gestion del riesgo |
| CMA-SGR-002-2025 | ALCALDIA MUNICIPAL DE VALLEDUPAR | REVISION; AJUSTE Y ACTUALIZACION DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRE DE VALLEDUPAR | plan municipal de gestion del riesgo |
| MM-CAS-MC-036-2026 | ALCALDIA MUNICIPIO DE MANI 1 | REALIZAR LA ACTUALIZACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES - PMGRD; DEL MUNICIPIO DE MANÍ CASANARE; DANDO ESTRICTO CUMPLIMIENTO A LA LEY 1523 DE 2012 | plan municipal de gestion del riesgo |
| SC-164-2026 - PLAN MUNICIPAL (PMGRD) | ALCALDÍA MUNICIPAL DE EL ESPINAL | CONTRATAR LA CONSULTORÍA PARA LA; ACTUALIZACIÓN Y ARMONIZACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES (PMGRD) Y LA ELABORACION DE LA ESTRATEGIA MUNICIPAL DE RESPUESTA A EMERGENCIAS (EMR | plan municipal de gestion del riesgo |
| MINIMA CUANTIA 149-2025 | MUNICIPIO DE ANAPOIMA/ | SERVICIO DE MANTENIMIENTO; RECARGA Y SUMINISTRO DE EXTINTORES PARA EL MUNICIPIO DE ANAPOIMA Y DE LOS DEMÁS QUE ESTÉN BAJO SU RESPONSABILIDAD; EN EJECUCIÓN DEL PLAN MUNICIPAL PARA LA GESTIÓN DEL RIESGO | plan municipal para la gestion del riesgo |
| MINIMA CUANTIA 030-2025 | MUNICIPIO DE ANAPOIMA/ | SUMINISTRO DE MERCADOS PARA GARANTIZAR LA ENTREGA DE AYUDAS ALIMENTARIAS AL 100% DE LAS FAMILIAS AFECTADAS O EN CONDICIÓN DE DESASTRES EN EJECUCIÓN DEL PLAN MUNICIPAL PARA LA GESTIÓN DEL RIESGO  A PRE | plan municipal para la gestion del riesgo |
| MC-010-2026 | MUNICIPIO DE FUQUENE | DISEÑO Y FORMULACIÓN DE LA ESTRATEGIA MUNICIPAL DE RESPUESTA A EMERGENCIAS (EMRE) Y EL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES (PMGRD) PARA EL MUNICIPIO DE FÚQUENE; CUNDINAMARCA. | plan municipal de gestion del riesgo |
| 040-CMNC-2025 | MUNICIPIO DE SUCRE | CONTRATAR EL DISEÑO; DESARROLLO Y PUESTA EN FUNCIONAMIENTO DE UN PORTAL WEB | plan municipal de gestion del riesgo |
| CM-AMT-0032026 | MUNICIPIO DE TUNJA/ | SIT - 062 REVISIÓN; AJUSTE Y ACTUALIZACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES Y ELABORACIÓN DE LA ESTRATEGIA MUNICIPAL DE RESPUESTA A EMERGENCIAS DEL MUNICIPIO DE TUNJA; BOYACÁ (Pre | plan municipal de gestion del riesgo |
| MUNVILLETAMC-024-2026 | ALCALDIA MUNICIPAL DE VILLETA | CONTRATAR EL SUMINISTRO DE ELEMENTOS; BIENES O PRODUCTOS REQUERIDOS PARA DAR RESPUESTA EFECTIVA Y OPORTUNA A LA COMUNIDAD VILLETANA COMO DESARROLLO DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO ANTE SITUAC | plan municipal de gestion del riesgo |
| MC-013-2026 | MUNICIPIO DE FUQUENE | DISEÑO Y FORMULACIÓN DE LA ESTRATEGIA MUNICIPAL DE RESPUESTA A EMERGENCIAS (EMRE) Y EL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES (PMGRD) PARA EL MUNICIPIO DE FÚQUENE; CUNDINAMARCA. | plan municipal de gestion del riesgo |
| CMC-054-2026 | ALCALDIA MUNICIPAL DE PUERTO SALGAR | ELABORACIÓN DEL ESTUDIO DE INCENDIOS FORESTALES Y COMPLEMENTO DE LOS ESTUDIOS BÁSICOS DE GESTIÓN DEL RIESGO | estudios basicos de gestion del riesgo |
| INVITACIÓN PUBLICA 030/2025 | MUNICIPIO DE PEQUE | PRESTACIÓN DE SERVICIOS DE APOYO LOGÍSTICO PARA LA DIVULGACIÓN DE LA ACTUALIZACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES PMGRD EN LAS PRINCIPALES ZONAS AFECTAS POR EVENTOS ADVERSOS EN | plan municipal de gestion del riesgo |

Salen (hasta 15 al azar; término de la configuración anterior y motivo):

| Referencia | Entidad | Título | Término anterior | Motivo |
|---|---|---|---|---|
| MM-CAS-MC-042-2025 | ALCALDIA MUNICIPIO DE MANI 1 | SUMINISTRAR LOS MATERIALES DE FERRETERÍA PARA LA EJECUCIÓN DE ACCIONES PREVENTIVAS Y CORRECTIVAS ENCAMINADAS A LA MITIGACIÓN DEL RIESGO LOCATIVO EN LOS EDIFICIOS ADMINISTRATIVOS DE LA ENTIDAD TERRITOR | mitigacion del riesgo | exclude: ferreteria* |
| SP-MC-49-2026 | MUNICIPIO DE AGUADAS | SUMINISTRO DE MATERIALES DE FERRETERÍA; QUE SERÁN UTILIZADOS PARA EL MANEJO DE LAS EMERGENCIAS Y LA MITIGACIÓN DEL RIESGO DE DESASTRES EN LA ZONA URBANA Y RURAL DEL MUNICIPIO DE AGUADAS; CALDAS | mitigacion del riesgo | exclude: ferreteria* |
| PBR-26-CMC-019 | MUNICIPIO DE PUERTO BERRIO | PRESTACIÓN DEL SERVICIO DE PODA; TALA CONTROLADA; MANEJO Y DISPOSICIÓN FINAL DEL MATERIAL VEGETAL RESULTANTE DE ÁRBOLES | mitigacion del riesgo | exclude: poda* |
| CMC-2026-011 | MUNICIPIO EL DONCELLO | ADQUIRIR ELEMENTOS DE FERRETERIA Y KIT DE MERCADO PARA ATENDER FAMILIA DAMNIFICADA Y VIVIENDA AFECTADA POR AVENIDA TORRENCIAL REGISTRADA EN EL MUNICIPIO DE EL DONCELLO CAQUETÁ | avenida torrencial | exclude: ferreteria* |
| CI-257-2025 | MUNICIPIO DE BUGALAGRANDE | GERENCIA DE RECURSOS PARA PODA DE ARBOLES EN AREAS URBANAS Y RURALES PARA LA MITIGACION DEL RIESGO EN EL MUNICIPIO DE BUGALAGRANDE; VALLE DEL CAUCA | mitigacion del riesgo | exclude: poda* |
| SMC 039 DE 2025 | ALCALDIA MUNICIPAL DE PUERTO BOYACA - BOYACA | SMC 039 DE 2025 | mitigacion del riesgo | exclude: ferreteria* |
| SASI 031 DE 2025 | ALCALDIA MUNICIPAL DE PUERTO BOYACA - BOYACA | SUMINISTRO DE ELEMENTOS DE FERRETERIA PARA LA PREVENCION; MITIGACION DEL RIESGO Y ATENCION DE EMERGENCIAS EN EL MUNICIPIO DE PUERTO BOYACÁ VIGENCIA 2025 | mitigacion del riesgo | exclude: ferreteria* |
| MC-015-2026 | MUNICIPIO DE SAN PEDRO DE LOS MILAGROS | PRESTACIÓN DE SERVICIOS PARA LA EJECUCIÓN DE ACCIONES DE REDUCCIÓN DEL RIESGO EN EL MUNICIPIO DE SAN PEDRO DE LOS MILAGROS MEDIANTE LA PODA Y TALA CONTROLADA DE ÁRBOLES EN CONDICIÓN DE RIESGO; EL MANE | inundacion*, avenidas torrenciales (sinónimo de avenida torrencial) | exclude: poda* |
| SP-MC-57-2026 | MUNICIPIO DE AGUADAS | SUMINISTRO DE MATERIALES DE FERRETERÍA; QUE SERÁN UTILIZADOS PARA EL MANEJO DE LAS EMERGENCIAS Y LA MITIGACIÓN DEL RIESGO DE DESASTRES EN LA ZONA URBANA Y RURAL DEL MUNICIPIO DE AGUADAS; CALDAS | mitigacion del riesgo | exclude: ferreteria* |
| SP-MC-60-2025 | MUNICIPIO DE AGUADAS | SUMINISTRO DE MATERIALES DE FERRETERIA; QUE SERAN UTILIZADOS PARA EL MANEJO DE LAS EMERGENCIAS Y LA MITIGACION DEL RIESGO DE DESASTRES EN LA ZONA URBANA Y RURAL DEL MUNICIPIO DE AGUADAS; CALDAS | mitigacion del riesgo | exclude: ferreteria* |
| SP-MC-07-2026 | MUNICIPIO DE AGUADAS | SUMINISTRO DE MATERIALES DE FERRETERÍA; QUE SERÁN UTILIZADOS PARA EL MANEJO DE LAS EMERGENCIAS Y LA MITIGACIÓN DEL RIESGO DE DESASTRES EN LA ZONA URBANA Y RURAL DEL MUNICIPIO DE AGUADAS; CALDAS | mitigacion del riesgo | exclude: ferreteria* |
| SMC 091 DE 2026 | ALCALDIA MUNICIPAL DE PUERTO BOYACA - BOYACA | SUMINISTRO DE ELEMENTOS DE FERRETERIA PARA LA PREVENCION; MITIGACION DEL RIESGO Y ATENCION DE EMERGENCIAS EN EL MUNICIPIO DE PUERTO BOYACÁ | mitigacion del riesgo | exclude: ferreteria* |
| SP-MC-03-2026 | MUNICIPIO DE AGUADAS | SUMINISTRO DE MATERIALES DE FERRETERÍA; QUE SERÁN UTILIZADOS PARA EL MANEJO DE LAS EMERGENCIAS Y LA MITIGACIÓN DEL RIESGO DE DESASTRES EN LA ZONA URBANA Y RURAL DEL MUNICIPIO DE AGUADAS; CALDAS | mitigacion del riesgo | exclude: ferreteria* |
| SA-081-2026 | MUNICIPIO DE BUGALAGRANDE | PODA DE ÁRBOLES PARA LA MITIGACIÓN DEL RIESGO | mitigacion del riesgo | exclude: poda* |
| MC-INV-035-2026 | ALCALDIA MUNICIPAL DE ARATOCA | SUMINISTRO A MONTO AGOTABLE DE MATERIALES DE CONSTRUCCIÓN Y ELEMENTOS DE FERRETERÍA PARA APOYAR A LAS FAMILIAS DAMNIFICADAS POR LA INUNDACIÓN DEL RÍO CHICAMOCHA EN EL SECTOR LA VEGA DEL MUNICIPIO DE A | inundacion* | exclude: ferreteria* |

### `water_supply`: 0 entran, 0 salen

Entran (hasta 15 al azar, semilla 20261222; término de la configuración nueva):

| Referencia | Entidad | Título | Término |
|---|---|---|---|
| (ninguno) | | | |

Salen (hasta 15 al azar; término de la configuración anterior y motivo):

| Referencia | Entidad | Título | Término anterior | Motivo |
|---|---|---|---|---|
| (ninguno) | | | | |
