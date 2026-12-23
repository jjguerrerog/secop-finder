# Tarea 5: ajustes de la versión 0.5 y publicación

La tarea 4 quedó aprobada. Esta es la única tarea por hacer ahora. No sigas con la tarea 6.

Tiene dos partes. Haz la A completa, con sus pruebas, antes de empezar la B.

## 0. Antes de empezar

1. Lee `HANDOFF.md`: puede que esta tarea ya esté empezada. Continúa desde donde quedó.
2. Lee `SPEC.md` completo y confirma que dice "Versión 0.5". Cambiaron las secciones 4, 5, 6, 8, 9, 10 y 12. Las tareas 5 y 6 se intercambiaron: ahora se publica primero.
3. Si aún no está hecho, haz commit solo de `SPEC.md`, de este archivo y de `start_page.bat`. Ese último lo creó el chat y el dueño ya lo probó: no lo reescribas.
4. Antes de cambiar `config/searches.yml`, guarda una copia exacta en `config/baselines/searches-v0.4.yml`.

No modifiques `SPEC.md`. Si algo no coincide con los datos reales o no se puede cumplir, explica la diferencia en el reporte.

# Parte A. Ajustes

## A1. Datos

- Reemplaza `config/searches.yml` por el bloque de la sección 4 del SPEC.
- `base_price` y `awarded_value` iguales a 0 se guardan vacíos. En el Excel y el CSV, la celda queda vacía. En la página, un proceso sin cuantía no cumple un filtro de cuantía.

Referencia, medida sobre la corrida de la tarea 4: `flood_risk` pasa de 585 a 571; `hydrology` y `water_supply` no cambian.

## A2. Excluir palabras (SPEC, sección 6)

- Un campo "Excluir palabras" junto al texto libre, no dentro de "Más filtros". En celular va dentro del panel "Filtros".
- La lógica va en `site/matching.js` y en Python, con casos compartidos en `tests/fixtures/free_text_cases.json`. Cubre:
  - con tilde, sin tilde, en mayúsculas y con la tilde escrita como carácter combinado: mismo resultado
  - dos palabras: basta con una
  - prefijo y frase entre comillas
  - la palabra solo está en la entidad o en la referencia: no se oculta
  - la misma palabra en el texto libre y en la exclusión: gana la exclusión
  - una palabra que pertenece a un grupo de sinónimos: solo se excluye la palabra escrita
- La página dice cuántos procesos ocultó la exclusión, contados con los demás filtros aplicados.
- "Limpiar filtros" también la borra. El Excel filtrado la respeta y la escribe en `Información`.

Referencia, sobre la corrida de la tarea 4: "construccion" aparece en título o descripción en 1.440 de 10.729 procesos; en 103 de los 1.385 de `hydrology`.

## A3. Página

- **Los resultados primero:** reorganiza la página según la sección 6. Es el cambio más importante de esta parte: el dueño abrió la página y no encontró "Ver documentos", porque no vio que había resultados más abajo.
  - Medido hoy, el primer resultado empieza a 852 px en computador y a 1.364 px en celular. "Ver documentos" queda a 1.143 px y a 1.807 px.
  - Comprueba con una prueba en navegador que, al abrir, el título del primer resultado queda dentro de la pantalla a 1280×720 y a 360×740.
  - No se puede perder ningún filtro ni ninguna descarga.
- **"Ver documentos" más grande** (lo pidió el dueño): el mismo tamaño de letra, alto y ancho mínimo que "Ver proceso", y al menos 44 px de alto. Debe verse como una acción principal y no como un botón secundario gris: usa el color de acento en borde y texto, con un ícono de documento. En celular, los dos botones ocupan todo el ancho, uno debajo del otro. Incluye este botón en las capturas del reporte.
- "No informada" cuando no hay cuantía.
- Aviso de datos con más de 48 horas.
- El nombre del Excel filtrado usa la fecha de Colombia. Hoy usa la UTC, y de noche sale con la del día siguiente.
- La hoja `Información` menciona "Actualizar mi Excel", que todavía no existe. Quita esa mención en `config/columns.json` hasta la tarea 6.
- Revisa que ningún otro texto de la página, del Excel o del README anuncie funciones que aún no están.

# Parte B. Publicación

## B1. `refresh.yml`

Según la sección 8 del SPEC, con las acciones oficiales de Pages (`upload-pages-artifact` y `deploy-pages`) y solo los permisos necesarios.

- Escribe las comprobaciones previas a publicar en Python, con pruebas sin red, no en el YAML. Cubre: primera publicación (404), otro error de red, menos del 80% de las filas, exactamente el 80% y un archivo faltante.
- Conserva `pipeline-run.yml` para corridas de prueba que no publican.
- Elimina `connection-test.yml`, que ya cumplió su función.

## B2. Activar Pages

Si Pages no está activado, o no usa "GitHub Actions" como fuente, **detente y pídele al dueño que lo active**: en el repositorio, Settings → Pages → Source → GitHub Actions. No cambies otra configuración del repositorio.

## B3. Publicar y comprobar

1. Ejecuta `refresh.yml` a mano.
2. En la página pública, en un navegador real, a 360 px y a 1280 px:
   - carga sin errores en la consola, y los conteos de los filtros coinciden con Python
   - "Ver documentos" consulta la API desde el dominio público
   - funcionan las dos descargas de la base completa y la del Excel filtrado
3. Mide cuánto se transfiere en la primera visita y en la segunda, y si los datos llegan comprimidos. Mide también la carga con una red de celular simulada.
4. Comprueba que una falla no reemplaza lo publicado: hazlo en una rama o con un dato de prueba, sin dañar la página pública. Explica cómo lo hiciste.
5. Confirma que en lo publicado solo está `site/`.

## B4. README

- Dirección de la página pública y cómo abrirla en el computador con `start_page.bat`.
- Cómo cambiar palabras en `searches.yml` y publicar el cambio.
- Cómo ejecutar la actualización a mano, qué pasa si falla y cómo reactivarla después de 60 días sin actividad.
- Aviso: no es una página oficial.

# Entrega

## Reporte final

En `docs/reports/task-05.md` y, resumido, en la conversación:

- **dirección de la página pública**
- pruebas que pasaron y que fallaron, en Python y en JavaScript
- procesos en la salida, por estado, tipo de registro y `url_type`
- `flood_risk`: antes y después, con todos los que salen
- resultados de A3 y B3, con capturas a 360 px y a 1280 px
- enlaces de las ejecuciones
- diferencias entre el SPEC y los datos reales, y todo lo que no se pudo probar

La primera ejecución programada ocurre al día siguiente. Dilo en el reporte: no la des por comprobada.

Deja los cinco archivos de datos en `site/data/`, en el computador del dueño, sin subirlos a git. Al terminar, detente.

## Handoff

Mantén `HANDOFF.md` con el formato y las reglas de `docs/tasks/task-02.md`, sección 5. Actualízalo al terminar la parte A, al terminar la parte B y después del reporte. Registra que el usuario aprobó la tarea 4 el 2026-12-22.
