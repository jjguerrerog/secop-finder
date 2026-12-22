# Reporte de la tarea 3: ajustes de la versión 0.3 y exportación a CSV y Excel

Fecha: 2026-12-22 · SPEC versión 0.3 · Ejecución: <https://github.com/jjguerrerog/secop-finder/actions/runs/51155765916>

## Resumen

- Pruebas: 128 pasaron y 0 fallaron, en el computador del dueño y en Actions.
- Corrida completa en Actions con la configuración nueva. Generó `processes.json`, `processes.csv`, `processes.xlsx` y `status.json`; los cuatro quedaron en `site/data/` del computador del dueño, sin subirlos a git.
- Comparación contra `config/baselines/searches-v0.2.yml`, con la misma descarga y la misma hora de corrida (`--now 2026-12-22T15:00:02`). La corrida v0.2 no descargó nada: leyó la caché de páginas de la primera, y el workflow lo verifica. Las dos corridas usan el código nuevo, así que la diferencia viene solo de los términos.
- Falta revisar a mano: que el Excel abra en Excel y en Google Sheets con filtros y listas (lo hace el dueño).

## Números de la corrida

| Medida | Resultado |
|---|---:|
| Filas esperadas (`count(*)`) | 339.958 |
| Filas recibidas | 339.958 |
| Procesos únicos | 269.306 |
| Procesos en la salida | 10.821 |
| `open` / `no_deadline` / `closed` en la salida | 884 / 1.368 / 8.569 |
| Vigentes (conjunto A) | 2.252 |
| Conjunto B (búsquedas desde 2025-01-01) | 8.636 |

| | En la salida | Vigentes |
|---|---:|---:|
| `record_type` = `tender` (Convocatoria) | 7.813 | 761 |
| `record_type` = `information_request` (Solicitud de información) | 1.629 | 123 |
| `record_type` = `undetermined` (Sin determinar) | 1.379 | 1.368 |
| Sin modalidad informada | 1.379 | 1.368 |
| Sin enlace público | 1.461 | 1.442 |

Los vigentes sin enlace son 1.368 `no_deadline` sin modalidad y 74 `open` con modalidad pero sin fase (SPEC 3.2, puntos 17 y 18).

**Por búsqueda, antes (v0.2) y después (v0.3)**, procesos publicados desde 2025-01-01:

| Búsqueda | Total antes | Total después | `open` antes | `open` después | `no_deadline` antes | `no_deadline` después | Entran | Salen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `hydrology` | 1.568 | 1.385 | 13 | 12 | 6 | 4 | 0 | 183 |
| `flood_risk` | 1.288 | 553 | 4 | 3 | 6 | 0 | 355 | 1.090 |
| `water_supply` | 6.835 | 6.983 | 41 | 41 | 11 | 11 | 148 | 0 |

- `hydrology`: los 183 que salen son por `ignore_phrases`; los `include` no cambiaron y el `exclude` quedó más corto. Las frases con más efecto: `redes hidraulic*` (100), `red hidraulic*` (31) y `concreto hidraulic*` (16).
- `flood_risk`: los 1.090 que salen dependían de "gestion del riesgo", que ya no está; los demás términos y el `exclude` no cambiaron. Los 355 que entran vienen de los términos nuevos (`avenida torrencial`, `jarillon*`, `dragado*`, `mitigacion del riesgo`, `movimiento en masa`) y de sus sinónimos.
- `water_supply`: los 148 que entran vienen de los sinónimos de "ptar".

Detalle por término, por frase, y 15 al azar de cada grupo: más abajo, en el reporte generado.

## Recursos y archivos

| Medida | Resultado |
|---|---:|
| Duración del pipeline (corrida nueva, con descarga) | 233,3 s; 3 min 54 s de reloj |
| Memoria máxima | 1.010 MB (medida por Python); 1.034.484 KB (`/usr/bin/time`) |
| `processes.json` | 12,35 MB (2,06 MB comprimido) |
| `processes.csv` | 8,66 MB |
| `processes.xlsx` | 2,41 MB |
| `status.json` | 8,9 KB |

La descarga tardó 3 min 14 s, más que en la tarea 2: la corrida completa de entonces duró 2 min 40 s. El resto del proceso tomó unos 34 s.

## Archivos descargables

Las columnas y el orden están en `config/columns.json`; la tabla está en el reporte generado, sección "Columnas del Excel".

Comprobado con openpyxl sobre los archivos reales:

- Las mismas 10.821 filas, con los mismos identificadores y en el mismo orden, en JSON, CSV y Excel.
- Ninguna celda con fórmula.
- 9.360 hipervínculos en `Enlace`, uno por cada URL del JSON. Las demás celdas dicen "Sin enlace público".
- Listas desplegables en `A2:A10822` (Marca) y `B2:B10822` (Prioridad).
- Primera fila fija, autofiltro `A1:Z10822` y hoja `Información`.
- En el CSV, solo una celda llevó `'` (empezaba con `-`).

Las pruebas cubren además fechas con tipo real y sin corrimiento, NIT y referencias como texto con ceros, y un título que empieza por `=`.

## Diferencias entre el SPEC y los datos reales

1. **Volumen (SPEC 3.1).** Las cifras cambiaron respecto a la corrida del SPEC: 339.958 filas en lugar de 338.756, 10.821 procesos en la salida en lugar de 11.222, y 884 `open` en lugar de 555. Hay datos más nuevos (la fuente se modificó el 22 de diciembre a las 07:44 GMT) y términos nuevos.
2. **Sufijo de fase cortado (SPEC 3.2, puntos 13 y 14).** 318 títulos de la salida terminan en un sufijo de fase incompleto, por ejemplo "… (Fase de Selección (Presentación de". La fuente corta el título a 200 caracteres. El paréntesis queda sin cerrar y su contenido no es una fase completa, así que, según SPEC §5, no se quita. En las referencias no hay ninguno.
3. **Título igual a la referencia.** 556 procesos de la salida traen la referencia como título (por ejemplo "P-MC-MALG-028-2026"). La búsqueda solo ve la descripción.
4. **`record_type` = `undetermined`.** En la salida solo hay procesos sin modalidad. No hay ningún "Subasta de prueba", y "No Definido" ahora es "Sin modalidad informada".
5. **Estado "Abierto" (SPEC 3.2, punto 15).** Hay 320 en la salida; todos se tratan como `closed`.
6. **Vigente más antiguo.** Se publicó el 2025-01-30. Sigue sin haber vigentes publicados antes de 2025.

## Hallazgos sobre los términos (para que el dueño decida)

- Los sinónimos de "ptap" no agregan ningún proceso, porque contienen "agua potable", que ya está en `include`. "Único" es 0 en los dos.
- `control de crecientes` no coincide con ningún proceso.
- Seis frases de `hydrology` no sacan ningún proceso por sí solas: `instalacion`, `excavadoras`, `cilindro`, `cilindros` y `aceite hidraulic*`, y `cuenca sedimentaria`.
- `mitigacion del riesgo` trae falsos positivos en la muestra: poda de árboles, ferretería, un programa de calidad de vida.
- Quitar "gestion del riesgo" saca también procesos que parecen de interés. Ejemplos de la muestra: actualización de un plan municipal de gestión del riesgo, y prevención y atención de emergencias.
- `concreto hidraulic*` saca algunos procesos que parecen de interés, por ejemplo un canal en concreto hidráulico sobre una quebrada (Neiva).
- Los sinónimos de "ptar" traen algunos procesos dudosos, como "plantas eléctricas" y "cuarto de máquinas". En ellos la coincidencia está en la descripción.

## Lo que no se pudo probar

- Abrir el Excel en Excel y en Google Sheets (lo hace el dueño).
- La versión JavaScript de la coincidencia y el Excel del navegador (tareas 4 y 5). El archivo de casos ya trae los casos nuevos para esas pruebas.
- Que las listas desplegables y los hipervínculos funcionen en Google Sheets. openpyxl solo confirma que están en el archivo.

---

# Reporte generado por `secop.cli report`

Copia de `run-output/report.md` del artefacto `pipeline-output`.

## Resultado del pipeline

- Generado: 2026-12-22T15:00:02-05:00 · Fuente modificada: Tue, 22 Dec 2026 07:44:38 GMT
- Filas esperadas (count): 339,958
- Filas recibidas: 339,958
- Procesos únicos: 269,306 (sin fecha de publicación: 85; filas sin identificador: 0)
- Procesos en la salida: 10,821 (conjunto A vigentes: 2,252; conjunto B búsquedas desde 2025-01-01: 8,636)
- Publicación más reciente incluida: 2026-12-20T20:14:06-05:00

### Estado calculado

| Estado | Todos los procesos únicos | En la salida |
|---|---:|---:|
| `open` | 884 | 884 |
| `no_deadline` | 1,369 | 1,368 |
| `closed` | 267,053 | 8,569 |

### Tipo de registro, modalidad y enlace

«Vigentes» = conjunto A (`open`, y `no_deadline` de los últimos 30 días).

| | En la salida | Vigentes |
|---|---:|---:|
| `record_type` = `tender` | 7,813 | 761 |
| `record_type` = `information_request` | 1,629 | 123 |
| `record_type` = `undetermined` | 1,379 | 1,368 |
| Sin modalidad informada | 1,379 | 1,368 |
| Sin enlace público | 1,461 | 1,442 |

### Búsquedas guardadas (procesos desde published_since)

| Búsqueda | Total | open | no_deadline |
|---|---:|---:|---:|
| `hydrology` Hidrología e hidráulica | 1,385 | 12 | 4 |
| `flood_risk` Inundaciones y movimientos en masa | 553 | 3 | 0 |
| `water_supply` Acueducto y saneamiento | 6,983 | 41 | 11 |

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
| `inundacion*` |  | 178 | 114 |
| `control de crecientes` |  | 0 | 0 |
| `avenida torrencial` |  | 15 | 5 |
| `avenidas torrenciales` | `avenida torrencial` | 33 | 2 |
| `avalancha*` | `avenida torrencial` | 1 | 1 |
| `creciente subita` | `avenida torrencial` | 1 | 0 |
| `crecientes subitas` | `avenida torrencial` | 4 | 2 |
| `jarillon*` |  | 16 | 16 |
| `dragado*` |  | 34 | 34 |
| `mitigacion del riesgo` |  | 238 | 207 |
| `movimiento en masa` |  | 23 | 15 |
| `movimientos en masa` | `movimiento en masa` | 49 | 26 |
| `remocion en masa` | `movimiento en masa` | 44 | 22 |
| `deslizamiento*` | `movimiento en masa` | 37 | 24 |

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
| 7 | Entidad | `entity` | text |
| 8 | Título | `title` | text |
| 9 | Cuantía (COP) | `base_price` | number |
| 10 | Departamento | `department` | text |
| 11 | Ciudad | `city` | text |
| 12 | Modalidad | `modality` | text |
| 13 | Tipo de contrato | `contract_type` | text |
| 14 | Búsquedas guardadas | `matched_searches` | searches |
| 15 | Publicación | `published_at` | datetime |
| 16 | Última publicación | `last_published_at` | datetime |
| 17 | Fase | `phase` | text |
| 18 | Estado | `status` | text |
| 19 | Referencia | `reference` | text |
| 20 | Enlace | `url` | link |
| 21 | Descripción | `description` | text |
| 22 | Códigos UNSPSC | `unspsc_codes` | list |
| 23 | Adjudicatario | `awarded_supplier` | text |
| 24 | Valor adjudicado (COP) | `awarded_value` | number |
| 25 | NIT entidad | `entity_tax_id` | text |
| 26 | Identificador | `process_id` | text |

El CSV tiene las mismas columnas sin las tres del usuario, y una columna `URL` después de `Enlace`.

### Recursos

- Duración del pipeline: 233.3 s
- Memoria máxima (proceso Python): 1010.2 MB
- processes.json: 12.35 MB (12,352,721 bytes)
- processes.json comprimido (gzip): 2.06 MB (2,055,861 bytes)
- processes.csv: 8.66 MB (8,656,994 bytes)
- processes.xlsx: 2.41 MB (2,408,378 bytes)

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
| CMA588-2025 | CONCURSOS DE MERITOS ELABORACIÓN DE LOS ESTUDIOS Y DISEÑOS DE OBRAS DE BIOINGENIERIA PARA LA MITIGACIÓN DEL RIESGO POR CONTAMINACIÓN DEL RIO ALGODONAL; SECTOR LAGUNA DE OXIDACIÓN - PTAR; VEREDA EL MOL | mitigacion del riesgo | closed |
| FDLUSA-SIP-032-2026 | SOLICITUD COTIZACION MITIGACION DE RIESGOS | remocion en masa (sinónimo de movimiento en masa) | closed |
| LP008-2026 | DRAGADO TUMACO | dragado* | closed |
| SA-MC 005-2025 | CONSTRUCCION DE RED DE DRENAJE PLUVIAL PARA LA MITIGACION DE INUNDACIONES EN LA INSTITUCION EDUCATIVA BENJAMIN HERRERA; MUNICIPIO DE ARJONA - BOLIVAR. (Manifestación de interés (Menor Cuantía)) (Prese | inundacion* | closed |
| FDLUSA-CMA-001-2026 | REALIZAR ESTUDIOS Y DISEÑOS POR MOVIMIENTOS EN MASA EN EL SECTOR PASO LARGO PARA LA DETERMINACIÓN DE SOLUCIONES DE REDUCCIÓN DE RIESGO EN EL POLÍGONO CARRERA 3A ESTE ENTRE CALLE 162 Y CALLE 162A; CALL | movimientos en masa (sinónimo de movimiento en masa) | closed |
| CVC CMA 002 2025 | REALIZAR LOS ESTUDIOS; CARACTERIZACIÓN Y DISEÑO DE OBRAS DE MITIGACIÓN DE RIESGO POR DESLIZAMIENTO Y AVENIDAS TORRENCIALES DENTRO DEL ÁREA DEL ECOPARQUE CERRO DE LA BANDERA EN LA CIUDAD DE SANTIAGO DE | avenidas torrenciales (sinónimo de avenida torrencial), deslizamiento* (sinónimo de movimiento en masa) | closed |
| SMC-011-2026 | CONSTRUCCIÓN DE ALCANTARILLA VÍA VEREDA SANTA PAULA COMO MEDIDA DE MITIGACIÓN DEL RIESGO Y DESASTRES EN EL MUNICIPIO DE SAN MARTÍN; CESAR | mitigacion del riesgo | closed |
| FDRS-SIP-029-2026 | DQUIRIR; MEDIANTE EL ACUERDO MARCO DE PRECIOS CCE-197-AMP-2021; LOS ELEMENTOS PARA LA ATENCIÓN; PREVENCIÓN Y MITIGACIÓN DEL RIESGO Y DE EMERGENCIAS DEFINIDOS EN EL ANEXO TÉCNICO E INCLUIDOS EN SU CATÁ | mitigacion del riesgo | closed |
| CM-003-2026 | INTERVENTORIA INTEGRAL TECNICA; ADMINISTRATIVA; FINANCIERA; CONTABLE; JURIDICA Y AMBIENTAL PARA LA CONSTRUCCION DE LAS OBRAS PARA LA MITIGACIÓN DEL RIESGO EN EL BARRIO SANTA LUISA DE MARILLAC (Present | mitigacion del riesgo | closed |
| CMA-010-2025 | REALIZAR EL ESTUDIO DETALLADO DE AMENAZAS; VULNERABILIDAD Y RIESGO POR INUNDACIONES; AVENIDAS TORRENCIALES; EN EL CORREGIMIENTO SAN JUAN DE ASIS VIEJO EN EL MUNICIPIO DE PUERTO LIBERTADOR Y REALIZAR E | inundacion*, avenidas torrenciales (sinónimo de avenida torrencial) | closed |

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

## Comparación con `run-output/baseline-v0.2`

Misma descarga y mismo `--now`; solo cambia la configuración de búsquedas.

| Búsqueda | Total antes | Total después | open antes | open después | no_deadline antes | no_deadline después | Entran | Salen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `hydrology` Hidrología e hidráulica | 1,568 | 1,385 | 13 | 12 | 6 | 4 | 0 | 183 |
| `flood_risk` Inundaciones y movimientos en masa | 1,288 | 553 | 4 | 3 | 6 | 0 | 355 | 1,090 |
| `water_supply` Acueducto y saneamiento | 6,835 | 6,983 | 41 | 41 | 11 | 11 | 148 | 0 |

### `hydrology`: 0 entran, 183 salen

Entran (hasta 15 al azar, semilla 20261222; término de la configuración nueva):

| Referencia | Entidad | Título | Término |
|---|---|---|---|
| (ninguno) | | | |

Salen (hasta 15 al azar; término de la configuración anterior y motivo):

| Referencia | Entidad | Título | Término anterior | Motivo |
|---|---|---|---|---|
| FDLSC-SIP-029-2025 | ALCALDIA LOCAL DE SAN CRISTOBAL | DESINFECCIÓN Y LIMPIEZA DE TANQUES | hidraulic* | tapado por «redes hidraulic*» |
| MC-MTA-CISM-017-2026 | SENA REGIONAL META Grupo de Apoyo Administrativo Mixto | MANTENIMIENTO DE REDES HIDRAULICAS | hidraulic* | tapado por «redes hidraulic*» |
| SIP-GJR-CAA-0015-2026 | SENA REGIONAL GUAJIRA Grupo Mixto de Apoyo Administrativo | DIAGNOSTICO TÉCNICO REDES HIDRÁULICAS | hidraulic* | tapado por «redes hidraulic*» |
| EM-192-2025 | SUBRED INTEGRADA DE SERVICIOS DE SALUD NORTE E.S.E. (OFICIAL) | PRESTAR EL SERVICIO DE MANTENIMIENTO PREVENTIVO Y CORRECTIVO DE TANQUES DE ALMACENAMIENTO DE AGUA POTABLE EL CUAL INCLUYE IMPERMEABILIZACIÓN; SISTEMAS DE DRENAJE; REDES HIDRÁULICAS; SISTEMAS DE RECOLE | hidraulic* | tapado por «redes hidraulic*» |
| RFI-099-2026 | ALCALDÍA MUNICIPAL COTA | MANTENIMIENTO PREVENTIVO; PREDICTIVO Y CORRECTIVO; CALIBRACIÓN; REPARACIÓN; PRUEBAS DE FUNCIONAMIENTO Y PUESTA EN MARCHA DE LAS BOMBAS HIDRÁULICAS DEL MUNICIPIO DE COTA CUNDINAMARCA | hidraulic* | tapado por «bombas hidraulic*» |
| SI-MTA-CISM-038-2025 | SENA REGIONAL META Grupo de Apoyo Administrativo Mixto | MANTENIMIENTO DE LAS REDES HIDRÁULICAS; SANITARIAS Y DE AGUAS | hidraulic* | tapado por «redes hidraulic*» |
| MNSISAMOP0026-2025 | MUNICIPIO DE NEIVA | OBRAS DE INFRAESTRUCTURA PARA RESTITUCIÓN CANAL EN CONCRETO HIDRAULICO SOBRE QUEBRADA LA TOMA PARA LA PROTECCIÓN DE ESTRIBOS DEL PUENTE UBICADO EN LA CARRERA 9 CON AVENIDA LA TOMA DEL MUNICIPIO DE NEI | hidraulic* | tapado por «concreto hidraulic*» |
| 25001059 H3 | AEROCIVIL | 53400C0499 REALIZAR MANTENIMIENTO RUTINARIO A INSTALACIONES HIDRAULICAS; SANITARIAS Y SISTEMAS DE TRATAMIENTO DE AGUA POTABLE ESTACIONES AERONAUTICAS REGIONAL OCCIDENTE | hidraulic* | tapado por «instalaciones hidraulic*» |
| ML-LIC-001 DE 2026 | MUNICIPIO DE LABRANZAGRANDE | REALIZAR SUMINISTRO DE EXCAVADORA HIDRÁULICA SOBRE ORUGA PARA FORTALECER EL BANCO DE MAQUINARIA DEL MUNICIPIO DE LABRANZAGRANDE | hidraulic* | tapado por «excavadora hidraulic*» |
| CONVOCATORIA PUBLICA 002-2025 INTERVENTORIA OBRA | HOSPITAL GONZALO CONTRERAS E.S.E | INTERVENTORIA OBRA | hidraulic* | tapado por «redes hidraulic*» |
| SIP-010-BASPC11-2025 | BATALLÓN DE APOYO Y SERVICIOS PARA EL COMBATE N°11 | SOLICITUD DE COTIZACION PARA EL MANTENIMIENTO DE LAS PLANTAS DE TRATAMIENTO DE AGUA POTABLE Y RESIDUAL; LAS REDES HIDRAULICAS DE LAS UNIDADES CENTRALIZADAS POR EL BASPC11 | hidraulic* | tapado por «redes hidraulic*» |
| P-MC-MALG-028-2026 | MUNICIPIO DE ALGARROBO | P-MC-MALG-028-2026 | hidraulic* | tapado por «bomba hidraulic*» |
| 25001059 -A- H3 | AEROCIVIL | 53400C0499 REALIZAR MANTENIMIENTO RUTINARIO A INSTALACIONES HIDRAULICAS; SANITARIAS Y SISTEMAS DE TRATAMIENTO DE AGUA POTABLE ESTACIONES AERONAUTICAS REGIONAL OCCIDENTE | hidraulic* | tapado por «instalaciones hidraulic*» |
| ANH-002-CM-2026 | AGENCIA NACIONAL DE HIDROCARBUROS** | Afloramientos | cuenca* | tapado por «cuencas sedimentarias» |
| CMADGIED-RE-04-2025 | INSTITUCION EDUCATIVA DISTRITAL MANUELA AYALA DE GAITAN | Contratar el mantenimiento preventivo y correctivo de las redes hidráulicas; sanitarias y obra civil de las instalaciones sedes A y B del colegio de acuerdo con el alcance del objeto | hidraulic* | tapado por «redes hidraulic*» |

### `flood_risk`: 355 entran, 1,090 salen

Entran (hasta 15 al azar, semilla 20261222; término de la configuración nueva):

| Referencia | Entidad | Título | Término |
|---|---|---|---|
| SIP 030-2025 | INSTITUTO NACIONAL PARA SORDOS | SIP 030-2025 | mitigacion del riesgo |
| CONT.INTERAD-004-2026 | Municipio de Montenegro-- | estudios la graciela y CBA | mitigacion del riesgo |
| FDLBOSA CM 007-2025 | FONDO DE DESARROLLO LOCAL DE BOSA | REALIZAR INTERVENTORÍA TÉCNICA; ADMINISTRATIVA; FINANCIERA; CONTABLE; LEGAL; AMBIENTAL Y SST; AL CONTRATO DE OBRA CUYO OBJETO ES:  EJECUTAR POR EL SISTEMA DE PRECIOS UNITARIOS FIJOS; SIN FORMULA DE RE | jarillon* |
| PATIOS-CM-SGR-09-2025 | MUNICIPIO DE LOS PATIOS | ESTUDIOS PUENTE LOS MICOS | mitigacion del riesgo |
| MC-035-2026 | MUNICIPIO DE MACHETA | CONSULTORÍA PARA LA ELABORACIÓN DE ESTUDIOS GEOTÉCNICOS; EVALUACIÓN DE ESTABILIDAD DEL TALUD; PATOLOGÍA Y DISEÑO ESTRUCTURAL PARA LA MITIGACIÓN DEL RIESGO EN EL SECTOR LAS CAMELIAS DEL MUNICIPIO DE MA | mitigacion del riesgo |
| PN ESJIM GUTAL SIP 047 2026 | ESCUELA DE SUBOFICIALES Y NIVEL EJECUTIVO  GONZALO JIMENEZ DE QUESADA | PRESTACIÓN DE SERVICIOS PARA LA REALIZACIÓN DE ACTIVIDADES DE IMPLEMENTACIÓN DEL SISTEMA DE ATENCIÓN INTEGRAL A LA FAMILIA POLICIAL SAFAP; PARA EL MEJORAMIENTO DE LA CALIDAD DE VIDA; MITIGACIÓN DEL | mitigacion del riesgo |
| PBR-26-CMC-019 | MUNICIPIO DE PUERTO BERRIO | PRESTACIÓN DEL SERVICIO DE PODA; TALA CONTROLADA; MANEJO Y DISPOSICIÓN FINAL DEL MATERIAL VEGETAL RESULTANTE DE ÁRBOLES | mitigacion del riesgo |
| MC-024-2025 | ALCALDIA MUNICIPIO DE LA VEGA CUNDINAMARCA | MURO MITIGACION DE RIESGOS | mitigacion del riesgo |
| SMC 037 DE 2026 | ALCALDIA MUNICIPAL DE PUERTO BOYACA - BOYACA | SUMINISTRO DE ELEMENTOS DE FERRETERIA PARA LA PREVENCION; MITIGACION DEL RIESGO Y ATENCION DE EMERGENCIAS EN EL MUNICIPIO DE PUERTO BOYACÁ VIGENCIA 2026 | mitigacion del riesgo |
| MIMC-033-2026 | ALCALDIA MUNICIPAL DE IZA | OBRAS DE CONSTRUCCION PARA LA PREVENCIÓN; REDUCCIÓN Y MITIGACION DEL RIESGO EN LAS ZONAS AFECTAS DEL BARRIO SAUZALIN DEL MUNICIPIO DE IZA DEPARTAMENTO DE BOYACA | mitigacion del riesgo |
| FDLSF-LP-012-2025 | FONDO DE DESARROLLO LOCAL DE SANTA FE | CONTRATAR LA CONSTRUCCIÓN DE LAS OBRAS DE REDUCCIÓN DEL RIESGO POR PROCESOS DE MOVIMIENTO EN MASA PARA EL BARRIO LOS LACHES; DE LA LOCALIDAD DE SANTA FE; BOGOTÁ D.C (Fase de Selección (Presentación de | movimiento en masa |
| LP-DEO-SMFF-030-2026 | INVIAS | DRAGADO DE MANTENIMIENTO DE LAS BOCAS DEL RÍO ATRATO; BOCA COQUITO; BOCA EL ROTO Y BOCA MATUNTUGO; EN EL GOLFO DE URABÁ; DEPARTAMENTO DE ANTIOQUIA | dragado* |
| MC-034-2026 | ALCALDIA MUNICIPIO DE LA VEGA CUNDINAMARCA | MURO CENTENARIO SECTOR POLIDEPORTIVO 2026 | mitigacion del riesgo |
| CONT-INT003-2026 | MUNICIPIO DE GOMEZ PLATA | CONSTRUCCION DE GAVIONES PARA MITIGACION DEL RIESGO Y ATENCION DE PUNTOS CRITICOS | mitigacion del riesgo |
| MC_CABP_0062_MANTENIMIENTO_PTAR_2025 | SERVICIO NACIONAL DE APRENDIZAJE SENA REGIONAL CORDOBA | MANTENIMIENTO DE PLANTA DE TRATAMIENTO DE AGUAS RESIDUALES | dragado* |

Salen (hasta 15 al azar; término de la configuración anterior y motivo):

| Referencia | Entidad | Título | Término anterior | Motivo |
|---|---|---|---|---|
| IDIGER-SA-SI-008-2025 | INSTITUTO DISTRITAL DE GESTIÓN DE RIESGOS Y CAMBIO CLIMÁTICO - IDIGER | Contratar el suministro de elementos de protección personal EPP; para los colaboradores del INSTITUTO DISTRITAL DE GESTIÓN DEL RIESGO Y CAMBIO CLIMATICO-IDIGER | gestion del riesgo | ningún término de la configuración nueva |
| CMA2025-116 | ALCALDIA MUNICIPIO DE ANORI | CONTRATAR LA REVISIÓN Y AJUSTE TÉCNICO DEL ESQUEMA DE ORDENAMIENTO TERRITORIAL (EOT) DEL MUNICIPIO DE ANORÍ; ANTIOQUIA; INCLUYENDO DIAGNÓSTICO TERRITORIAL; INCORPORACIÓN DE DETERMINANTES AMBIENTALES; | gestion del riesgo | ningún término de la configuración nueva |
| 4145.010.32.1.0517-2025 | SANTIAGO DE CALI DISTRITO ESPECIAL - SECRETARIA DISTRITAL DE SALUD DE CALI | PLAN DE DATOS | gestion del riesgo | ningún término de la configuración nueva |
| AI-SAMC-2431-2026 | ALCALDIA  MUNICIPIO DE IBAGUE* | ALQUILER | gestion del riesgo | ningún término de la configuración nueva |
| MC-054-2026 | MUNICIPIO DE MARQUETALIA | SUMINISTRO A MONTO AGOTABLE DE MATERIALES DE FERRETERÍA PARA LA MITIGACIÓN DE GESTIÓN DEL RIESGO EN EL MUNICIPIO DE MARQUETALIA. | gestion del riesgo | ningún término de la configuración nueva |
| RSC-INV-009-2026 | RED SALUD CASANARE E.S.E. * | PIC TRINIDAD 2026 | gestion del riesgo | ningún término de la configuración nueva |
| COTIZACION 002 | DEPARTAMENTO DE CUNDINAMARCA-UNIDAD ADMINISTRATIVA ESPECIAL PARA LA GESTION DEL RIESGO DE DESASTRES DE CUNDINAMARCA | COTIZACION REFRIGERIOS | gestion del riesgo | ningún término de la configuración nueva |
| PCMC-013-2026 | MUNICIPIO DE LA PAZ+ | DESARROLLO DE ADELANTAR ACCIONES DE PREVENCIÓN; MITIGACIÓN Y ATENCIÓN A LAS EMERGENCIAS DE GESTION DEL RIESGO DE DESASTRES PRESENTADAS EN EL MUNICIPIO DE LA PAZ CESAR. COMPONENTE 3: SUMINISTRO DE MAT | gestion del riesgo | ningún término de la configuración nueva |
| SMC 026 DE 2026 | MUNICIPIO DE DABEIBA | SUMINISTRO | gestion del riesgo | ningún término de la configuración nueva |
| FNGRD-SASI-007-2025 | FONDO NACIONAL DE GESTIÓN DEL RIESGO DE DESASTRES - FNGRD | PORTAL WEB INSTITUCIONAL | gestion del riesgo | ningún término de la configuración nueva |
| SS-SIP-26-025 | DEPARTAMENTO DE SANTANDER | SOLICITUD COTIZACION COMPUTADORES TUBERCULOSIS | gestion del riesgo | ningún término de la configuración nueva |
| MM-CAS-MC-036-2026 | ALCALDIA MUNICIPIO DE MANI 1 | REALIZAR LA ACTUALIZACIÓN DEL PLAN MUNICIPAL DE GESTIÓN DEL RIESGO DE DESASTRES - PMGRD; DEL MUNICIPIO DE MANÍ CASANARE; DANDO ESTRICTO CUMPLIMIENTO A LA LEY 1523 DE 2012 | gestion del riesgo | ningún término de la configuración nueva |
| MC-05101040-2026 | ALCALDIA DE CIUDAD BOLIVAR | PRESTACIÓN DE SERVICIOS PARA LA ATENCIÓN DE DESASTRES; GESTIÓN DEL RIESGO; ATENCIÓN DE EMERGENCIAS Y RESCATE DE FAUNA SILVESTRE | gestion del riesgo | ningún término de la configuración nueva |
| 223-GINREDCE-2026 | DIRECCION GENERAL MARITIMA - SUBDIRECCION ADMINISTRATIVA Y FINANCIERA - SUBAFIN | PRESTACIÓN DE LOS SERVICIOS DE MANTENIMIENTO; ACTUALIZACIÓN DE SOFTWARE; SOPORTE Y DESARROLLO DE MEJORAS DE LA SUITE VISIÓN EMPRESARIAL INTEGRADA POR LOS MÓDULOS DE: BALANCED SCORECARD - BSC; INDICADO | gestion del riesgo | ningún término de la configuración nueva |
| SS-SC-028-2025 | DEPARTAMENTO DE SANTANDER | SOLICITUD COTIZACION EQUIPOS PAI | gestion del riesgo | ningún término de la configuración nueva |

### `water_supply`: 148 entran, 0 salen

Entran (hasta 15 al azar, semilla 20261222; término de la configuración nueva):

| Referencia | Entidad | Título | Término |
|---|---|---|---|
| CONTRATO INTERADMINISTRATIVO-33-2025 | MUNICIPIO EL RETIRO | MANDATO SIN REPRESENTACIÓN PARA LA OPTIMIZACIÓN DE PLANTAS DE TRATAMIENTO DE AGUAS RESIDUALES Y MANTENIMIENTO DE LOS POZOS SEPTICOS INSTITUCIONALES EN EL MUNICIPIO DE EL RETIRO. | plantas de tratamiento de aguas residuales (sinónimo de ptar) |
| SOLICITUD COTIZACIÓN CUARTO MÁQUINAS | SENA REGIONAL PUTUMAYO Grupo de Apoyo Administrativo | SOLICITUD COTIZACIÓN CUARTO MÁQUINAS | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| COT-DIA-PTAR-SESQUILE-1 | CORPORACION AUTONOMA REGIONAL DE CUNDINAMARCA - CAR. | ENSAYOS DE GEOTECNIA | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| CVC CM 009 2026 | CVC | REALIZAR LA INTERVENTORIA INTEGRAL AL CONTRATO RESULTANTE DE LA LICITACIÓN PÚBLICA NO. 008 DE 2026 | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| CM010-2025 | GOBERNACION DE NARIÑO | CONCURSO DE MERITOS ABIERTO CON DOCUMENTOS TIPO | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| DEF-COT-04-2026. | DEFENSORÍA DEL PUEBLO | EQUIPOS DE BOMBEO | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| IMC-003-2026 | MUNICIPIO VALLE DEL GUAMUEZ | ESTUDIOS Y RENOVACIÓN DEL PERMISO DE VERTIMIENTOS DE LA PLANTA DE TRATAMIENTO DE AGUAS RESIDUALES | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| SOLICITUD DE PRECOTIZACIÓN No. 071 DE 2026 | SENA REGIONAL CASANARE Grupo Administrativo Mixto | CONTRATAR EL MANTENIMIENTO DE LAS PLANTAS DE TRATAMIENTO DE AGUAS RESIDUALES; POZO SÉPTICO; TRAMPAS DE GRASAS Y CAJAS DE INSPECCIÓN DE LAS DIFERENTES SEDES DEL SENA REGIONAL CASANARE | plantas de tratamiento de aguas residuales (sinónimo de ptar) |
| CM-01-2026 | EMPRESA DE ACUEDUCTO Y ALCANTARILLADO DE PEREIRA S.A.S. E.S.P. | INTERVENTORÍA TÉCNICA; AMBIENTAL; SOCIAL; ADMINISTRATIVA; LEGAL Y FINANCIERA AL CONTRATO DE CONSTRUCCIÓN DE LAS OBRAS; SUMINISTRO E INSTALACIÓN DE EQUIPOS; PUESTA EN MARCHA Y ASISTENCIA OPERATIVA DE L | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| MC-035-CENACBUC-2026 | CENTRAL ADMINISTRATIVA Y CONTABLE - CENAC - BUCARAMANGA | ADQUISICIÓN DE ELEMENTOS DE PROTECCIÓN PERSONAL PARA EL MANTENIMIENTO DE LAS PLANTAS DE TRATAMIENTO DE AGUAS RESIDUALES Y POTABLE VIGENCIA 2026 CON DESTINO A LAS UNIDADES CENTRALIZADAS POR LA CENACBUC | plantas de tratamiento de aguas residuales (sinónimo de ptar) |
| MC-352-GINREDCA-2026 | Grupo Intendencia Regional Caribe | SERVICIO DE MUESTREO Y ANÁLISIS DE LOS PARÁMETROS FISICOQUÍMICOS Y MICROBIOLÓGICOS AL AGUA RESIDUAL DOMESTICA TRATADA EN LA PLANTA DE TRATAMIENTO DE AGUAS RESIDUALES DOMESTICAS (PTARD) DEL COMPLEJO RE | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| SOLICITUD COTIZACION PLANTAS ELECTRICAS 2026 | SENA REGIONAL PUTUMAYO Grupo de Apoyo Administrativo | SOLICITUD COTIZACION PLANTAS ELECTRICAS | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| SACM-007-2026 | DISTRITO DE TURBO | CONTRATAR ENCARGO FIDUCIARIO PARA EL MANEJO; ADMINISTRACIÓN Y PAGO DE LOS RECURSOS PROVENIENTES DEL CONVENIO DE USO DE RECURSOS 0501 DE 2025 SUSCRITO ENTRE EL MINISTERIO VIVIENDA; CIUDAD Y TERRITORIO | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| AHLPOB03-025 | SOCIEDAD DE ACUEDUCTOS ALCANTARILLADOS Y ASEO AGUAS DEL HUILA SA ESP | AHLPOB03-025 | planta de tratamiento de aguas residuales (sinónimo de ptar) |
| C.D. 809 DE 2025 | CORPOBOYACA | AUNAR ESFUERZOS TECNICOS; ADMINISTRATIVOS; OPERATIVOS Y FINANCIEROS ENTRE LA CORPORACION AUTONOMA REGIONAL DE BOYACA- CORPOBOYACA Y EL MUNICIPIO DE SANTA SOFIA; PARA GARANTIZAR LOS RECURSOS NECESA... | planta de tratamiento de aguas residuales (sinónimo de ptar) |

Salen (hasta 15 al azar; término de la configuración anterior y motivo):

| Referencia | Entidad | Título | Término anterior | Motivo |
|---|---|---|---|---|
| (ninguno) | | | | |
