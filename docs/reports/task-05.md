# Reporte de la tarea 5: ajustes de la versión 0.5 y publicación

Fecha: 2026-12-23 · SPEC versión 0.5 · Página pública: **<https://jjguerrerog.github.io/secop-finder/>**

## Resumen

- La página está publicada con el código de `main` (`7b20dfc`) y carga los datos: 10.712 procesos.
- Pruebas: 201 de Python y 13 de JavaScript pasaron; ninguna falló.
- `flood_risk` pasa de 585 a 571 procesos: salen 14 y no entra ninguno. `hydrology` y `water_supply` no cambian.
- Una falla provocada antes de publicar no reemplazó lo publicado.
- **La prueba automática de la página pública no terminó**, por la conexión lenta. En la página pública solo se comprobó que carga los datos en computador. Filtros, "Ver documentos" y descargas se probaron solo en local.
- **La actualización programada no está comprobada.** La del 2026-12-23 no aparecía cinco horas después de su hora.

De dónde sale cada dato: **[chat]** lo comprobó el chat el 2026-12-23; **[sesión]** lo midió la sesión del 2026-12-22, que se cortó por falta de internet; **[cierre]** se comprobó al escribir este reporte, sin navegador ni descargas.

## Qué se probó y dónde

| Comprobación | Página pública | Solo en local |
|---|---|---|
| Carga con los datos, 1280 px | sí, por captura [chat] | sí [sesión] |
| Carga con los datos, 360 px | no: se agotó el tiempo de la prueba | sí [sesión] |
| Consola sin errores al cargar | no | sí, 360 y 1280 px [sesión] |
| Conteos de los filtros iguales a Python | no | sí, 37 filtros en cada ancho [sesión] |
| "Ver documentos" consulta la API | no | sí [sesión] |
| Descargas: Excel, CSV y Excel filtrado | no | sí [sesión] |
| Una falla no reemplaza lo publicado | sí [chat] | |

La prueba local usó Edge 159 y los datos de la ejecución 51243280245. Se hizo antes del último cambio de `site/app.js` (`7b20dfc`, tiempo de espera de los datos) y no se repitió completa después.

## Publicación (parte B)

### Ejecuciones

| Ejecución | Qué es | Resultado |
|---|---|---|
| [51243280245](https://github.com/jjguerrerog/secop-finder/actions/runs/51243280245) | Prueba con la parte A, sin publicar | correcta |
| [51245431482](https://github.com/jjguerrerog/secop-finder/actions/runs/51245431482) | Primera publicación | correcta |
| [51248900592](https://github.com/jjguerrerog/secop-finder/actions/runs/51248900592) | Publicación actual | correcta |
| [51250075445](https://github.com/jjguerrerog/secop-finder/actions/runs/51250075445) | Falla provocada | falló, como se esperaba |

### Una falla no reemplaza lo publicado [chat]

Se usó una rama temporal, `prueba-falla-publicacion`, con un paso adicional que borraba `processes.csv` después del pipeline. La ejecución falló en "Comprobaciones antes de publicar", el trabajo `deploy` no corrió y siguió publicada la versión de las 23:39. La rama ya se eliminó, en GitHub y en el computador.

Los demás casos (primera publicación con 404, otro error de red, menos del 80 % de las filas, exactamente el 80 % y cada archivo faltante) están en `tests/test_publish_check.py`, sin red.

### Qué se publica

`refresh.yml` sube como artefacto de Pages solo la carpeta `site/`. Esto se confirmó leyendo el workflow [cierre], no revisando el contenido del artefacto.

### Conexiones lentas

- En la página pública, con unos 20 KB/s, `processes.json` tardó más de 30 s y la carga se cancelaba [sesión]. El archivo pesa 12,8 MB y llega comprimido, en unos 2,1 MB.
- Se corrigió en `7b20dfc`: los datos tienen ahora hasta 5 minutos, con un aviso a los 8 s. "Ver documentos" conserva el límite de 30 s.
- A esa velocidad, solo ese archivo tarda cerca de 1 min 45 s (cálculo, no medición).
- La transferencia total de la primera y la segunda visita, y la carga con red de celular simulada, **no quedaron medidas**.

## Datos publicados

Generados el 2026-12-22 a las 23:39:42, hora de Colombia. Filas esperadas y recibidas: 339.955. Procesos en la salida: 10.712 [chat].

| | En la salida | Vigentes (conjunto A) |
|---|---:|---:|
| **Total** | **10.712** | **2.122** |
| Estado `open` | 754 | 754 |
| Estado `no_deadline` | 1.368 | 1.368 |
| Estado `closed` | 8.590 | 0 |
| `record_type` = `tender` | 7.732 | 663 |
| `record_type` = `information_request` | 1.601 | 91 |
| `record_type` = `undetermined` | 1.379 | 1.368 |
| `url_type` = `process` | 9.259 | 688 |
| `url_type` = `other_phase` | 8 | 7 |
| `url_type` = `contract` | 36 | 24 |
| `url_type` = `document` | 484 | 482 |
| `url_type` = `none` | 925 | 921 |

El tipo de registro y la columna de vigentes salen de `status.json`, en `site/data/` [cierre].

En la ejecución 51243280245 no quedó ninguna cuantía en 0; hay 1.636 procesos con `base_price` vacío [sesión].

## Búsquedas, antes (v0.4) y después (v0.5)

Misma descarga y mismo `--now` en las dos corridas [sesión].

| Búsqueda | Antes | Después | Entran | Salen |
|---|---:|---:|---:|---:|
| `hydrology` | 1.385 | 1.385 | 0 | 0 |
| `flood_risk` | 585 | 571 | 0 | 14 |
| `water_supply` | 6.983 | 6.983 | 0 | 0 |

Los 14 que salen de `flood_risk`:

| Referencia | Entidad | Asunto | Motivo |
|---|---|---|---|
| MINIMA CUANTIA 189-2026 | Anapoima | Extintores | término retirado |
| MINIMA CUANTIA 149-2025 | Anapoima | Extintores | término retirado |
| COTIZACION - RECARGA DE EXTINTORES 2026 | Anapoima | Extintores | término retirado |
| COTIZACION - RECARGA EXTINTORES 2025 | Anapoima | Extintores | término retirado |
| MINIMA CUANTIA 131-2026 | Anapoima | Mercados para familias afectadas | término retirado |
| MINIMA CUANTIA 030-2025 | Anapoima | Mercados para familias afectadas | término retirado |
| MU-RE-003-2026 | Úmbita | Servicio de bomberos | término retirado |
| MC-SUM-022-2026 | Valdivia | Materiales para emergencias por ola invernal | "marco del plan…" |
| MC-SUM-049-2025 | Valdivia | Materiales para emergencias por ola invernal | "marco del plan…" |
| MR-IMC-035-2026 | Ráquira | El título solo trae la referencia | "marco del plan…" |
| MUNVILLETAMC-034-2026 | Villeta | Suministro de elementos para emergencias | "desarrollo del plan…" |
| MUNVILLETAMC-024-2026 | Villeta | Suministro de elementos para emergencias | "desarrollo del plan…" |
| MC 20 DE 2025 | Villeta | Suministro de elementos para emergencias | "desarrollo del plan…" |
| CMC 0011-2025 | Olaya | "vivienda" | "desarrollo del plan…" |

- "Término retirado": `plan municipal para la gestion del riesgo`.
- Los otros motivos son las frases ignoradas nuevas: `marco del plan municipal de gestion del riesgo` y `desarrollo del plan municipal de gestion del riesgo`.

## Pruebas

| Grupo | Pasaron | Fallaron |
|---|---:|---:|
| Python (`pytest`), copia limpia de `7b20dfc` [chat] | 201 | 0 |
| JavaScript (`node --test`), copia limpia de `7b20dfc` [chat] | 13 | 0 |
| Navegador, local (`scripts/browser_check.py`) [sesión] | completa | 0 |
| Navegador, página pública [sesión] | no terminó | se agotaron los 30 s al abrirla a 360 px |

## Página (A2 y A3), en local [sesión]

| | 360×740 | 1280×720 |
|---|---:|---:|
| Inicio del título del primer resultado | 512 px | 491 px |
| Final de ese título | 603 px | 537 px |
| Título dentro de la pantalla al abrir | sí | sí |
| Inicio de "Ver documentos" | 859 px | 657 px |
| "Ver documentos" dentro de la pantalla al abrir | **no** | sí |

- **Botones:** "Ver documentos" y "Ver proceso" miden 48 px de alto, con letra de 16 px y ancho mínimo de 200 px. "Ver documentos" usa el color de acento en borde y texto, con ícono. En celular van uno debajo del otro, a todo el ancho.
- **Filtros:** los 37 probados dan lo mismo que Python en los dos anchos; 10 usan "Excluir palabras".
- **Excluir "construccion":** oculta 1.440 procesos en total y 103 de los 1.385 de `hydrology`, igual que la referencia de la tarea. Da lo mismo con tilde, sin tilde, en mayúsculas y con tilde combinada.
- **"Limpiar filtros"** también borra la exclusión.
- **Descargas:** el Excel y el CSV completos son idénticos a los generados. El Excel filtrado (1.282 procesos) no tiene diferencias de celdas, escribe la exclusión en `Información` y usa la fecha de Colombia en el nombre.
- **Datos viejos:** el aviso no aparece con 47 horas y sí con 49.
- **"Ver documentos":** la API respondió. Si no responde, la página lo dice y sigue filtrando.
- **"Actualizar mi Excel":** ya no se menciona en la página, `config/`, `src/` ni el README [cierre].

## Capturas

Página pública, 1280 px:

![Página pública a 1280 px, con 10.712 procesos](img/task-05-public-load-1280.png)

Local, 360 px, al abrir:

![Página local a 360 px, al abrir](img/task-05-local-load-360.png)

Local, 360 px, con el panel "Filtros" abierto y una exclusión:

![Página local a 360 px, con filtros](img/task-05-local-filters-360.png)

## Diferencias con el SPEC y hallazgos

- El mismo texto en la búsqueda y en la exclusión no siempre deja cero resultados. Con "acueducto" quedan 23 procesos: la palabra solo está en la entidad o la referencia, y la exclusión no mira esos campos (SPEC, sección 6).
- Sin comillas, "movimientos en masa" se excluye palabra por palabra, incluida "en". Para excluir la frase hay que usar comillas.
- Las comprobaciones de publicación están en `src/secop/publish_check.py`, un módulo que la sección 8 del SPEC no menciona.
- GitHub avisa que tres acciones del workflow (`checkout`, `configure-pages` y `setup-micromamba`) usan Node.js 20, que está en retiro. Hoy funcionan, forzadas a Node.js 24.

## Lo que no se pudo probar

El dueño probará los cuatro primeros puntos.

1. **Filtros, "Ver documentos" y descargas en la página pública**, incluido el Excel filtrado.
2. **Un celular real.** Todo lo de 360 px es una ventana de Edge en el computador.
3. **La actualización programada.** Debía correr el 2026-12-23 a las 09:17 UTC (4:17 a. m. en Colombia). A las 14:24 UTC no aparecía [chat] y a las 14:29 UTC tampoco [cierre]. No se sabe si se atrasó o si GitHub la descartó. Para revisarla: pestaña Actions, "Actualización diaria y publicación en Pages", ejecuciones con el evento `schedule`.
4. **La página pública a 360 px** y si la consola queda sin errores.
5. **La transferencia de la primera y la segunda visita**, y la carga con red de celular simulada. Se puede medir con `scripts/browser_check.py --network` desde una conexión mejor.
