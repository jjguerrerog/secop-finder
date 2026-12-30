# Reporte de la tarea 6: versión 0.6, Mis búsquedas, Compartir y Buscar en todo el SECOP

Fecha: 2026-12-30 · SPEC versión 0.6 · Página pública: **<https://jjguerrerog.github.io/secop-finder/>**

## Resumen

- Las tres partes están hechas y publicadas: exclusión por comas, Mis búsquedas con Compartir, y Buscar en todo el SECOP.
- Pruebas: 211 de Python y 45 de JavaScript pasaron; ninguna falló.
- La consulta en vivo tarda entre 5 y 20 segundos. Ninguna de las tres pedidas pasa de 30.
- En la comparación real, **ningún proceso de la base faltó en vivo**.
- En la página pública se hizo una sola carga, a 1280 px: abrió con 10.449 procesos y la consulta en vivo de "hidrología" trajo 217 en 5,9 s.

## Tiempos de la API

Desde el 2025-01-01, sin contratación directa ni régimen especial, una vez cada una:

| Consulta | Tiempo | Partes consultadas | Filas |
|---|---|---|---|
| Una palabra ("hidrología") | 6,2 s | 8 de 8 | 306 |
| `flood_risk` | 20,2 s | 12 de 16 | más de 1.000 |
| `water_supply` | 4,7 s | 2 de 8 | más de 1.000 |

La primera forma que se probó, con todas las variantes en una sola consulta, tardaba 17,5 s para una palabra y más de 90 s para `flood_risk`. Se redujo así:
- Un patrón corto descarta primero casi todas las filas y después se comparan las variantes con tilde y con "ñ".
- La consulta se divide en periodos, del más reciente al más antiguo, y para al pasar de 1.000 filas.

## Consulta en vivo y base

Publicados desde el 2026-11-01, contra la base local del 2026-12-22 a las 23:39:

| Búsqueda | En la base | En vivo | Faltan en vivo | Solo en vivo |
|---|---|---|---|---|
| `hydrology` | 153 | 158 | 0 | 5 |
| `flood_risk` | 58 | 60 | 0 | 2 |
| `water_supply` | 604 | 639 | 0 | 35 |

Los que están solo en vivo se publicaron entre el 16 y el 22 de diciembre. La explicación más probable es que la fuente los cargó después de generarse la base local; no se revisaron uno por uno. No se comparó contra la base publicada hoy, para no descargarla.

La comparación usa solo la fecha de publicación. La base también trae procesos publicados antes de esa fecha, o sin ella, si su cierre es futuro; la consulta en vivo no.

## Qué se probó y dónde

| Comprobación | Página pública | Solo en local |
|---|---|---|
| Abre con los datos, primer resultado a la vista y consola sin errores | sí, 1280 px, en 12,9 s | sí, 360 y 1280 px |
| La consulta en vivo responde | sí, 1280 px: 217 procesos (la base tenía 14) | sí, 360 y 1280 px |
| Crear, editar, duplicar, borrar, exportar y recargar | no | sí, 360 y 1280 px |
| Almacenamiento lleno, bloqueado o dañado | no | sí, 360 y 1280 px |
| Enlaces: ida y vuelta, dañado, largo, de otra versión, con `<script>` | no | sí, 360 y 1280 px |
| Consulta en vivo: cancelar, API caída, error, cero filas, más de 1.000 | no | sí, con API simulada |
| Volver a la base restaura los filtros | no | sí, 360 y 1280 px |
| Excel filtrado de resultados en vivo | no | sí, 360 y 1280 px |
| 38 filtros con el mismo conteo que Python, documentos y descargas | no | sí, 360 y 1280 px |

La prueba local usó Edge y los datos del 2026-12-22.

**Primer resultado sin bajar**, con los datos al día: el título empieza a 512 px en 360×740 y a 491 px en 1280×720, igual que en la tarea 5. Si los datos tienen más de 48 horas, el aviso ocupa espacio y en celular el título empieza a 698 px y termina a 811 px: no se ve completo.

## Capturas

| | 360 px | 1280 px |
|---|---|---|
| Formulario | [ver](img/task-06-form-360.png) | [ver](img/task-06-form-1280.png) |
| Búsqueda propia en uso | [ver](img/task-06-own-360.png) | [ver](img/task-06-own-1280.png) |
| Resultados en vivo | [ver](img/task-06-live-360.png) | [ver](img/task-06-live-1280.png) |

## Ejecuciones

| Ejecución | Qué es | Resultado |
|---|---|---|
| [52841351297](https://github.com/jjguerrerog/secop-finder/actions/runs/52841351297) | Parte A | correcta |
| [52845280874](https://github.com/jjguerrerog/secop-finder/actions/runs/52845280874) | Partes A, B y C | correcta |

Las acciones de GitHub quedaron en versiones con Node.js 24: `checkout@v7`, `configure-pages@v6`, `setup-micromamba@v3`, `upload-pages-artifact@v5`, `deploy-pages@v5` y `upload-artifact@v7`. La última solo la usa `pipeline-run.yml`, que se cambió pero no se ejecutó.

## Diferencias con el SPEC y decisiones

- **Variantes de una palabra (sección 6).** Además de las pedidas, se envían la "ñ" junto con una tilde ("señalización") y la "ü" en "gue" y "gui" ("desagüe"). Sin ellas, esas palabras no se encontraban.
- **Frases en vivo.** Se envían sus palabras de cuatro letras o más y la frase exacta se comprueba en el navegador. Por eso el límite de 1.000 filas puede llenarse con filas que después se descartan: en `water_supply`, 909 filas dieron 639 procesos.
- **Límites de los enlaces.** Las 50 palabras se cuentan en total, sumando todas las listas, y también valen en el formulario. Así todo lo que se guarda se puede compartir.
- **YAML.** Se exporta un archivo completo, que carga con `load_config`. Para `searches.yml` se pegan solo los bloques que indica el archivo.
- **"Compartir" desde resultados en vivo** abre la base con esos filtros, no la consulta en vivo. La ventana lo dice.
- **Archivos nuevos** que no están en la sección 8: `site/my-searches.js` y `site/live-search.js`.

## Correo de los commits

GitHub rechazó el primer push porque la cuenta tiene activa la protección de correo privado. Los commits de esta tarea usan la dirección `noreply` de GitHub. La configuración de git del computador no cambió, así que un commit hecho a mano será rechazado igual. Los commits anteriores a esta tarea ya muestran el correo en el repositorio público.

## Lo que no se probó

- Un celular real y otros navegadores (Firefox, Safari).
- En la página pública: Mis búsquedas, Compartir, descargas y 360 px.
- La casilla de contratación directa y régimen especial, en el navegador. La consulta real que arma sí se probó: 0 filas sin ella y 15 con ella.
- El Excel de resultados en vivo abierto en Excel o Google Sheets; se leyó con openpyxl.
- `pipeline-run.yml` con las acciones nuevas.
