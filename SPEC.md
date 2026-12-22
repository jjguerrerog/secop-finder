# SPEC: Buscador de procesos del SECOP II

Versión 0.2 · 2026-12-22 · Primera versión (prueba) · Para construir con Claude Code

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

### 3.1 Volumen medido el 2026-12-21

| Consulta | Resultado |
|---|---|
| Modalidades competitivas desde 2025-01-01 | 338.674 filas, 268.215 procesos únicos |
| Publicados con cierre futuro, todos los temas | 598 filas, 569 procesos únicos |
| Publicados desde 2026-12-01 sin fecha de cierre | 1.412 filas |

"Competitivas" = todas menos `Contratación régimen especial` y `Contratación directa`. Las variantes `(con ofertas)` sí se incluyen.

### 3.2 Particularidades comprobadas

1. `:updated_at` es igual en todas las filas. No sirve para actualizar de forma incremental.
2. `estado_de_apertura_del_proceso` no es confiable: marca "Abierto" procesos ya cerrados. No usarlo.
3. Un mismo proceso aparece varias veces, una por fase, con distinto `id_del_proceso` y `urlproceso`, pero igual `id_del_portafolio`.
4. Hay registros en borrador, cancelados o en aprobación que tienen fecha de cierre futura.
5. Muchos registros publicados no traen `fecha_de_recepcion_de`.
6. El texto mezcla tildes y mayúsculas de forma irregular ("HIDROLÓGICA", "HIDRAULICO", "PRESTACIoN").
7. `$q` busca palabras exactas y devolvió 0 resultados donde `like` encontró 3. No usarlo.
8. Hay valores de relleno: "No Definido", "No definido", "No Defenido", "No Adjudicado", "No Aplica".
9. La carga del 21 de diciembre llegaba hasta publicaciones del 16 de diciembre.
10. `urlproceso` llega como objeto `{"url": "..."}` y a veces apunta a la página de inicio de sesión.
11. `fecha_de_publicacion_del`, `fecha_de_ultima_publicaci` y `fecha_de_recepcion_de` ya vienen en hora de Colombia, sin indicarlo; coinciden con el portal. **No convertirlas.** Los campos `fecha_de_publicacion` y `fecha_de_publicacion_fase*` vienen 5 horas atrasados; no usarlos.
12. Una fase anterior puede seguir como "Publicado" cuando la más reciente ya está en "Evaluación" (ejemplo: `CAR-CM-012-2026`). Por eso se deduplica antes de calcular el estado.
13. Hay procesos vigentes publicados antes de 2025.

## 4. Búsquedas guardadas (sin nada quemado en el código)

Archivo `config/searches.yml`. Agregar un tema = agregar un bloque.

```yaml
defaults:
  published_since: 2025-01-01
  excluded_modalities:
    - Contratación régimen especial
    - Contratación directa

searches:
  - id: hydrology
    name: Hidrología e hidráulica
    include: ["hidrolog*", "hidraulic*", "cuenca*", "caudal*", "batimetr*"]
    exclude: ["hidrocarburo*", "electro hidraulic*", "gato hidraulic*"]
    unspsc_prefixes: []

  - id: flood_risk
    name: Inundaciones y gestión del riesgo
    include: ["inundacion*", "gestion del riesgo", "control de crecientes"]
    exclude: ["seguros"]
    unspsc_prefixes: []

  - id: water_supply
    name: Acueducto y saneamiento
    include: ["acueducto*", "alcantarillado*", "agua potable", "ptap", "ptar"]
    exclude: []
    unspsc_prefixes: []
```

Los términos son un punto de partida; el dueño los ajusta.

**Reglas de coincidencia**
- Se busca en `nombre_del_procedimiento` y `descripci_n_del_procedimiento`.
- Texto y términos se normalizan igual: minúsculas, sin tildes, espacios colapsados.
- `*` al final significa prefijo de palabra. Sin `*`, coincide la palabra o frase completa.
- Un proceso entra si cumple algún `include` o algún `unspsc_prefixes`, y ningún `exclude`.
- `unspsc_prefixes` compara contra `codigo_principal_de_categoria` y `categorias_adicionales`, sin el prefijo `V1.`.
- Un proceso puede pertenecer a varias búsquedas (`matched_searches`).
- La misma lógica existe en Python y en JavaScript. Ambas se prueban con un solo archivo de casos: `tests/fixtures/matching_cases.json`.

## 5. Contenido de la base de datos

**Descarga:** modalidades competitivas que cumplan `fecha_de_publicacion_del >= published_since` **o** `fecha_de_recepcion_de` futura. Se piden solo las columnas necesarias.
- Páginas con orden estable (`$order=:id`), para no repetir ni saltar filas.
- Antes de paginar se consulta `count(*)` con el mismo filtro. Si las filas recibidas difieren en más de 0,5%, el pipeline falla.

**Orden del proceso:** descargar → limpiar → deduplicar → calcular estado → aplicar búsquedas → armar los conjuntos A y B.

Unión de dos conjuntos:
- **A.** Todos los procesos vigentes, de cualquier tema. Así la página sirve para otras personas.
- **B.** Todos los procesos desde `published_since` que coincidan con alguna búsqueda guardada.

**Deduplicación:** una fila por `id_del_portafolio`; se conserva la de `fecha_de_ultima_publicaci` más reciente. Si falta el identificador, se usa `id_del_proceso`.

**Estado calculado (`deadline_status`)**, en hora de Colombia (`America/Bogota`):

| Valor | Condición |
|---|---|
| `open` | Estado "Publicado" y fecha de cierre futura |
| `no_deadline` | Estado "Publicado" y sin fecha de cierre |
| `closed` | Todo lo demás |

La página recalcula `open`/`closed` al abrirse, porque los datos pueden tener horas o días. En el conjunto A entran `open` y también `no_deadline` publicados en los últimos 30 días.

**Columnas**

| Campo | Origen |
|---|---|
| `process_id` | `id_del_portafolio` |
| `reference` | `referencia_del_proceso`, sin el sufijo de fase |
| `entity`, `entity_tax_id` | `entidad`, `nit_entidad` |
| `department`, `city` | `departamento_entidad`, `ciudad_entidad` |
| `title`, `description` | `nombre_del_procedimiento`, `descripci_n_del_procedimiento` |
| `modality`, `contract_type` | `modalidad_de_contratacion`, `tipo_de_contrato` |
| `phase`, `status` | `fase`, `estado_del_procedimiento` |
| `base_price` | `precio_base` (COP) |
| `published_at`, `last_published_at` | `fecha_de_publicacion_del`, `fecha_de_ultima_publicaci` |
| `deadline_at`, `deadline_status` | `fecha_de_recepcion_de`, calculado |
| `unspsc_codes` | códigos principal y adicionales |
| `awarded_supplier`, `awarded_value` | `nombre_del_proveedor`, `valor_total_adjudicacion` |
| `matched_searches` | calculado |
| `url` | `urlproceso.url`; vacío si es la página de inicio de sesión |

Los valores de relleno (3.2, punto 8) se convierten en vacío.

## 6. Página

En español, usable en celular. HTML, CSS y JavaScript sin framework ni paso de compilación.

**Filtros:** búsqueda guardada, texto libre, vigencia, departamento, modalidad, rango de cuantía, rango de cierre y de publicación.
**Orden inicial:** vigentes, con el cierre más próximo primero.
**Siempre visible:** fecha de la última actualización, publicación más reciente incluida y número de resultados.

**Mis búsquedas**
- Cualquiera puede crear, editar y borrar búsquedas en la página, con las mismas reglas de la sección 4. Se guardan en `localStorage`.
- "Compartir" genera un enlace con la búsqueda y los filtros en la URL.
- Se pueden exportar como YAML para pegarlas en `searches.yml`.

**Buscar en todo el SECOP**
- Consulta la API en vivo desde el navegador, con límite de 1.000 resultados y aviso si hay más.
- Envía las variantes con y sin tilde de cada término y luego aplica la coincidencia local.
- Si la API falla, muestra un mensaje claro y la base local sigue funcionando.

**Enlace al portal:** botón "Buscar lo más reciente en el portal", que abre la búsqueda pública del SECOP II, con una nota sobre el rezago de los datos.

**Seguridad:** los textos vienen de terceros. Insertarlos con `textContent`, nunca con `innerHTML`. Solo enlazar a dominios `secop.gov.co`.

## 7. Descarga y marcas en Excel

**Descargar**, visible sin registro:
- **Base completa:** `processes.xlsx` y `processes.csv` (UTF-8 con BOM), generados cada noche.
- **Resultados filtrados:** `.xlsx` generado en el navegador.

**Formato del Excel**
- Encabezados en español, primera fila fija, autofiltro, fechas y valores con tipo real, enlace al proceso.
- Tres columnas para el usuario: `Marca` (lista desplegable: Me interesa, En revisión, Descartado, Presentado), `Prioridad` (Alta, Media, Baja) y `Notas`.
- Hoja `Información` con fuente, licencia, fecha de actualización y filtros aplicados.
- Todo texto de la fuente se escribe como texto, nunca como fórmula. En CSV, anteponer `'` a los textos que empiecen con `=`, `+`, `-` o `@`.
- Debe abrir en Excel y en Google Sheets con filtros y listas funcionando.

**Actualizar mi Excel**
- El usuario carga su archivo anterior y recibe uno nuevo con los datos del día y sus marcas, prioridades y notas intactas. Se cruza por `process_id`.
- Las filas marcadas que ya no estén en la base se conservan.
- Todo ocurre en el navegador. El archivo no se sube a ningún servidor.

## 8. Estructura del repositorio

```
config/searches.yml
src/secop/client.py        # consultas, paginación, reintentos
src/secop/transform.py     # limpieza, deduplicación, estado calculado
src/secop/matching.py      # reglas de la sección 4
src/secop/export.py        # json, csv, xlsx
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
2. **Pipeline en Python** con pruebas y datos de ejemplo guardados. Incluye una corrida completa, manual, en GitHub Actions que mida filas, duración, memoria y tamaño. Salida: `processes.json` y `status.json`.
3. **Exportación** a CSV y Excel.
4. **Página** con filtros y descarga.
5. **Mis búsquedas, consulta en vivo y "Actualizar mi Excel".**
6. **Automatización diaria** y publicación en Pages.

## 10. Criterios de aceptación

- [ ] Agregar una búsqueda en `searches.yml` cambia los resultados sin tocar código. No hay términos temáticos en `src/` ni en `site/*.js`.
- [ ] "hidrologia", "HIDROLOGÍA" e "Hidrología" dan el mismo resultado.
- [ ] Python y JavaScript pasan los mismos casos de coincidencia.
- [ ] `CMA-007-2026`, que aparece en dos fases (`CO1.BDOS.11279010`), queda en una sola fila, con la fase "Presentación de oferta".
- [ ] `CAR-CM-012-2026` queda en una sola fila, con el estado de su fase más reciente.
- [ ] Las fechas de publicación y de cierre coinciden con las del portal, sin corrimiento de 5 horas.
- [ ] Ningún proceso cancelado, en borrador o con cierre pasado aparece como vigente.
- [ ] Los procesos sin fecha de cierre se ven aparte y no desaparecen.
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

- Que GitHub Actions soporte la descarga completa, no solo una fila (tarea 2).
- Tamaño real de la base y duración del pipeline.
- GitHub desactiva las tareas programadas de repositorios públicos tras 60 días sin actividad. Documentar en el README cómo reactivarla.
