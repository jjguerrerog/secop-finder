# Tarea 7: Actualizar mi Excel

> **BORRADOR, sin aprobar.** Preparado por Code el 2026-12-30 a partir de `SPEC.md` 0.6, sección 7. No empezar hasta que el usuario confirme las decisiones de la sección 1 y quite este aviso.

La tarea 6 quedó aprobada. Esta es la única tarea por hacer ahora. No sigas con nada de la sección 11 del SPEC.

Tiene dos partes. Al terminar cada una: pruebas, commit, push y `HANDOFF.md`. Si la sesión se corta, la siguiente debe poder continuar desde ahí.

## Conexión del dueño

Siguen valiendo las reglas de `docs/tasks/task-06.md`, sección "Conexión del dueño".

## 0. Antes de empezar

1. Lee `HANDOFF.md`: puede que esta tarea ya esté empezada. Continúa desde donde quedó.
2. Lee `SPEC.md` completo y confirma que su versión es la que indique el usuario. Las reglas de esta tarea están en las secciones 6, 7 y 10.
3. Si aún no está hecho, haz commit solo de `SPEC.md` y de este archivo.

No modifiques `SPEC.md`. Si algo no coincide con los datos reales o no se puede cumplir, explica la diferencia en el reporte.

## 1. Decisiones por confirmar

El SPEC no las define. La columna "Propuesta" es lo que se hará si el usuario la acepta.

| N.º | Pregunta | Propuesta |
|---|---|---|
| D1 | ¿Qué cuenta como "Cambió"? | Un valor distinto en cualquier columna de datos, menos las de búsquedas guardadas, `Enlace` y `Documento enlazado`. Esas se actualizan, pero cambian por ajustes de `searches.yml` o por fallas de la fuente, no por el proceso. |
| D2 | ¿Dónde va "Novedad"? | Cuarta columna, después de `Notas`, y solo en los archivos actualizados. Si el archivo ya la trae, se reemplaza. |
| D3 | Una fila que ya no está en la base y solo tiene algo escrito en una columna propia del usuario, ¿se conserva? | Sí. Cuenta como escrita, igual que marca, prioridad o notas. |
| D4 | Los procesos que salieron de "Buscar en todo el SECOP" pueden no estar en la base. ¿Qué pasa con ellos? | Siguen las reglas normales: con algo escrito se conservan como "Ya no está en la base"; sin nada escrito, salen. Antes de generar, la página dice cuántas filas saldrán y deja elegir "Conservarlas también". |
| D5 | Con resultados en vivo en pantalla, ¿contra qué se actualiza? | Las filas del archivo, contra la base. Las nuevas, desde los resultados que se ven. La página lo dice. Un proceso del archivo que no esté en la base, pero sí en esos resultados, se actualiza con ellos. |
| D6 | Una fila conservada decía "Vigente" y su cierre ya pasó. | `Vigencia` pasa a "Cerrado". Los demás datos quedan como estaban. |
| D7 | ¿En qué orden quedan las filas? | En el que tenía el usuario. Las nuevas van al final, en el orden de la página. |
| D8 | ¿Qué pasa con las fórmulas en columnas propias? | Se conserva su último resultado, no la fórmula, porque las filas pueden moverse. La página lo advierte. |
| D9 | ¿Qué pasa con otras hojas que el usuario haya agregado? | No se conservan. La página las nombra antes de generar. |

# Parte A. Lógica

- Va en un módulo aparte, por ejemplo `site/update-excel.js`, sin acceso al DOM, para probarlo en Node.
- Usa ExcelJS 4.4.0, que ya está en el repositorio, y las funciones de `site/excel.js` para escribir. Amplía `buildWorkbook`; no hagas otra copia. No agregues bibliotecas.
- El Excel nocturno y el de resultados filtrados no pueden cambiar: `tests/test_browser_excel.py` debe seguir pasando sin tocar lo que espera.
- Los encabezados y etiquetas nuevos ("Novedad" y sus cuatro valores, y la nota de `Información`) van en `config/columns.json`. La nota actual dice que las columnas del usuario "llegan vacías"; en un archivo actualizado no es cierto.

**Lectura del archivo**
- Las columnas se reconocen por su encabezado, no por su posición: el usuario puede haberlas movido, ocultado u ordenado.
- Las filas ocultas por un filtro también se leen.
- Una columna que no esté en `columns.json` ni sea una búsqueda guardada es del usuario. Las búsquedas que tenía el archivo están en su hoja `Información`: si una ya no existe o cambió de nombre, no la tomes como columna del usuario.
- Si faltan `Marca`, `Prioridad` o `Notas`, el archivo se procesa y la página dice cuáles faltan.
- Una marca o prioridad fuera de la lista desplegable se conserva como está.
- Las celdas pueden traer texto con formato, enlaces, fechas, números, casillas o errores. Lo que escribió el usuario no se pierde ni se convierte en fórmula.
- `Identificador` se compara sin espacios sobrantes.

**Ninguna fila escrita se pierde sin aviso**
- Identificador repetido: se conservan todas las filas que tengan algo escrito, con los datos actualizados en cada una. De las que no tienen nada queda una, solo si no hay otra del mismo proceso.
- Fila sin identificador pero con algo escrito: se conserva al final, y la página dice cuántas hay.
- Fila vacía: se ignora.

**Comparación**
- Compara los valores ya convertidos a los de la celda, con `cellValue`, para no marcar cambios que son solo de formato.
- Las fechas se comparan al minuto, que es lo que muestra el Excel, y sin convertir la hora de Colombia.
- Vacío, `null` y texto en blanco son iguales. Un número guardado como texto es igual a su número.
- `Vigencia` se calcula al momento de actualizar, como en la página.

# Parte B. Página

- "Actualizar mi Excel" va dentro del menú "Descargar", y abre un diálogo. El primer resultado se debe seguir viendo sin bajar, a 1280×720 y a 360×740.
- Pasos del diálogo:
  1. Elegir el archivo. Dice que no se sube a ningún servidor y que el original no se modifica.
  2. Resumen antes de generar: filas leídas, con algo escrito, que cambiaron, que ya no están y que saldrán, y las columnas propias encontradas.
  3. Elegir entre "Solo los procesos de mi archivo" (por defecto) y "Agregar también los nuevos que cumplen los filtros activos". La segunda dice cuántos agregaría y con qué filtros. Sin filtros es la base entera: que lo advierta.
  4. Advertencias: colores y formatos, fórmulas y otras hojas.
  5. Descargar, con un nombre distinto al del original.
- Si los datos tienen más de 48 horas, el diálogo también lo dice.
- Mensajes claros, sin generar nada, para: archivo que no es `.xlsx` (CSV, `.xls`, `.ods`), dañado, con contraseña, sin la hoja `Procesos` o sin la columna `Identificador`.
- Si `Procesos` cambió de nombre, usa la única hoja que tenga la columna `Identificador`.
- Pon un límite de tamaño al archivo y dilo en el mensaje. Referencia: la base completa pesa 2,4 MB.
- La hoja `Información` registra la fecha de actualización, la opción elegida, los filtros si se agregaron nuevos y las cuentas por novedad.
- Lo que venga del archivo se muestra con `textContent`. Los enlaces de `Enlace` pasan por `safeSecopUrl`, también en las filas conservadas.
- El contenido del archivo no se guarda en `localStorage` ni sale en la consola.

# Pruebas

**En Node y Python**
- ida y vuelta: marcas, prioridades, notas y columnas propias quedan idénticas, con tildes, emojis, saltos de línea y textos que empiezan por `=`, `+`, `-` o `@`
- las cuatro novedades, y cada tipo de columna de D1: cuál marca "Cambió" y cuál no
- actualizar dos veces seguidas con los mismos datos: todo "Sin cambios", una sola columna "Novedad" y ninguna fila de más
- fila que ya no está: con marca, solo con nota, solo con columna propia y sin nada
- identificadores repetidos, vacíos y con espacios
- columnas movidas, ocultas, renombradas y borradas; filas ordenadas y filtradas
- una búsqueda guardada agregada, quitada y renombrada entre un archivo y otro
- con y sin agregar nuevos; un proceso que ya está en el archivo no se repite
- un archivo de resultados en vivo (D4 y D5)
- el resultado abre con `openpyxl`, con filtros y listas en todas las filas, y sin fórmulas
- los cinco archivos que no se pueden usar dan su mensaje

**En el navegador, contra el servidor local, a 360 y 1280 px**
- el flujo completo con un archivo marcado y con cada mensaje de error
- la base completa como archivo de entrada: mide tiempo y memoria. La página no puede parecer congelada; muestra el avance. En Node, solo leer la base local (10.712 procesos) tomó 2,5 s y escribirla 3,4 s, con unos 220 MB. En un celular será más.
- cero solicitudes de red con el contenido del archivo

**Archivos reales, los da el usuario**
- Uno guardado desde Excel y otro descargado de Google Sheets, a partir de un Excel de esta página, con marcas, notas y una columna propia **inventadas**.
- El repositorio es público: no hagas commit de ellos sin que el usuario lo autorice. Si no están, sigue con archivos hechos con `openpyxl` y dilo en el reporte.

# Entrega

## Publicación

Publica con `refresh.yml` al final, si el usuario lo autorizó en la conversación. En la página pública haz **una sola carga** para confirmar que abre y que el diálogo aparece.

Agrega al README cómo usar "Actualizar mi Excel" y qué no conserva.

## Reporte final

En `docs/reports/task-07.md` y, resumido, en la conversación:

- pruebas que pasaron y que fallaron, en Python y en JavaScript
- el criterio del SPEC, sección 10: marcas y notas antes y después, contadas. Debe ser el 100%
- tiempo y memoria con la base completa
- capturas a 360 px y a 1280 px: el resumen y el resultado. Máximo 4 en total
- qué se probó con archivos reales de Excel y de Google Sheets, y qué solo con archivos simulados
- qué se probó en la página pública y qué solo en local
- enlaces de las ejecuciones
- diferencias con el SPEC y todo lo que no se pudo probar

Al terminar, detente.

## Handoff

Mantén `HANDOFF.md` con el formato y las reglas de `docs/tasks/task-02.md`, sección 5. Actualízalo al terminar cada parte y después del reporte.
