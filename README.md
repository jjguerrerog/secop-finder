# secop-finder

Buscador de procesos de contratación del SECOP II: una página web estática para buscar, filtrar y descargar en Excel procesos publicados en datos.gov.co.

**Página pública: <https://jjguerrerog.github.io/secop-finder/>**

> **Aviso:** esta página no es oficial ni está afiliada a Colombia Compra Eficiente ni a la Agencia Nacional de Contratación Pública. Los datos pueden tener días de atraso respecto al portal del SECOP II: confirme siempre en el portal antes de presentar una oferta.

La especificación completa está en [SPEC.md](SPEC.md).

## Fuente de datos

Agencia Nacional de Contratación Pública, Colombia Compra Eficiente, a través de [datos.gov.co](https://www.datos.gov.co/). Licencia CC BY-SA 4.0.

## Abrir la página en el computador

La página pública no necesita nada instalado. Para abrirla desde el computador, con datos propios:

1. Ponga los cinco archivos de datos en `site/data/` (`processes.json`, `processes.xlsx`, `processes.csv`, `config.json` y `status.json`). Se generan con el pipeline o se descargan del artefacto `pipeline-output` de una ejecución del workflow "Corrida completa del pipeline (manual)".
2. En Windows, haga doble clic en `start_page.bat`. Abre <http://127.0.0.1:8000/> en el navegador. Deje abierta la ventana negra mientras use la página; ciérrela para detenerla.

`start_page.bat` usa el Python del entorno `secop` en `D:\micromamba\envs\secop`. Sin el archivo `.bat`, desde la carpeta del repositorio:

```bat
micromamba run -r D:\micromamba -n secop python -m http.server 8000 --directory site
```

La página no funciona abriendo `index.html` con doble clic, porque el navegador no deja leer los datos desde un archivo local.

## Mis búsquedas, Compartir y Buscar en todo el SECOP

- **Crear búsqueda** guarda búsquedas propias en el navegador de cada persona; no cambian las del repositorio ni se envían a ningún servidor. Se pueden editar, duplicar, borrar y exportar como YAML.
- **Compartir** genera un enlace con los filtros y, si es una búsqueda propia, con su definición. Quien lo abre decide si la guarda.
- **Buscar en todo el SECOP** consulta en vivo la API de datos.gov.co, con máximo 1.000 filas. La base diaria trae los procesos vigentes y el histórico de las búsquedas guardadas; esta consulta sirve para lo demás.

Para agregar una búsqueda exportada a las de la página, pegue sus bloques en `config/searches.yml`, como indica el mismo archivo.

## Actualización diaria

El workflow `refresh.yml` ("Actualización diaria y publicación en Pages") corre una vez al día. GitHub atrasa las ejecuciones programadas, a veces varias horas, así que no hay una hora fija. En orden: pruebas, descarga y pipeline completo, comprobaciones y publicación de la carpeta `site/` en GitHub Pages. Los datos no se guardan en git.

### Ejecutarla a mano

En GitHub: pestaña **Actions** → "Actualización diaria y publicación en Pages" → **Run workflow** → rama `main` → **Run workflow**. Tarda unos 6 minutos. Con la línea de comandos de GitHub:

```bat
gh workflow run refresh.yml --ref main
```

### Qué pasa si falla

No publica nada y la página sigue con la versión anterior si:

- fallan las pruebas o la descarga;
- falta alguno de los cinco archivos o está vacío;
- llegan menos del 80% de las filas que tiene la versión publicada (la cifra se lee del `status.json` publicado);
- no se puede leer el `status.json` publicado, salvo que no exista todavía (primera publicación).

GitHub avisa por correo al dueño del repositorio cuando falla una ejecución programada. La página muestra la fecha de sus datos y advierte si tienen más de 48 horas. Para reintentar, ejecute el workflow a mano. Si la fuente no responde, espere unas horas; si falla siempre en el mismo paso, revise el registro de la ejecución en Actions.

### Si se desactiva después de 60 días sin actividad

GitHub desactiva las tareas programadas de los repositorios públicos cuando pasan 60 días sin cambios en el repositorio, y avisa por correo. Para reactivarla: pestaña **Actions** → "Actualización diaria y publicación en Pages" → botón **Enable workflow**. Con la línea de comandos:

```bat
gh workflow enable refresh.yml
```

Después, ejecútela una vez a mano para no esperar al día siguiente. Cualquier commit en el repositorio también reinicia el plazo de 60 días.

## Cambiar las palabras de búsqueda

Las búsquedas guardadas están en `config/searches.yml` (SPEC sección 4). No hay términos en el código.

1. En GitHub, abra `config/searches.yml` y presione el lápiz (Edit), o edítelo en el computador.
2. Cambie las palabras de `include`, `exclude` o `ignore_phrases` de una búsqueda, o agregue un bloque nuevo con su `id`, `name` e `include`. Un `*` al final vale como comienzo de palabra: `hidrolog*` encuentra "hidrología" e "hidrológico". No importan tildes ni mayúsculas.
3. Guarde el cambio en la rama `main` (commit). Las pruebas no dependen de estas palabras.
4. Para verlo publicado sin esperar a la siguiente actualización diaria, ejecute la actualización a mano (ver arriba). Para probar antes sin publicar, ejecute el workflow "Corrida completa del pipeline (manual)": compara los resultados con `config/baselines/searches-v0.4.yml` y deja el reporte en el resumen de la ejecución.

Si el archivo tiene un error (por ejemplo, una palabra en dos grupos de sinónimos), las pruebas o el pipeline fallan y la página sigue con la versión anterior.

## Pruebas

```bat
micromamba run -r D:\micromamba -n secop python -m pytest
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
```

La prueba en navegador real (`scripts/browser_check.py`) usa Microsoft Edge con Playwright; Playwright se instala aparte con `pip install playwright==1.49.1`, solo en el computador donde se corre. Con la página local necesita los cinco archivos en `site/data/`:

```bat
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python scripts/browser_check.py --output %TEMP%\resultados-navegador.json
```

`scripts/browser_check_searches.py` y `scripts/browser_check_live.py` prueban igual, con `--width 360` o `--width 1280`, las búsquedas propias, los enlaces y la consulta en vivo con una API simulada. `node scripts/compare_live.mjs --since AAAA-MM-DD` compara la consulta en vivo real con la base de `site/data/`.

Para la página pública, descargue antes sus cinco archivos de datos a una carpeta y agregue `--url https://jjguerrerog.github.io/secop-finder/ --data-dir <carpeta> --network --prefix task-05-public`.

## Bibliotecas incluidas

- ExcelJS 4.4.0 (licencia MIT), en `site/vendor/exceljs-4.4.0/`. La página la carga solo al descargar el Excel de los resultados filtrados.

## Mantenimiento

- **Archivos de cada año.** Los documentos de los procesos están en un conjunto de datos por año. En 2027 habrá que buscar en datos.gov.co el conjunto "Archivos" de 2027 y agregar su identificador al comienzo de `defaults.document_datasets` en `config/searches.yml`.
