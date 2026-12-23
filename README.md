# secop-finder

Buscador de procesos de contratación del SECOP II: una página web estática para buscar, filtrar y descargar en Excel procesos publicados en datos.gov.co.

Estado: en construcción. La especificación completa está en [SPEC.md](SPEC.md).

## Fuente de datos

Agencia Nacional de Contratación Pública, Colombia Compra Eficiente, a través de [datos.gov.co](https://www.datos.gov.co/). Licencia CC BY-SA 4.0.

## Abrir la página en el computador

La página necesita los cinco archivos de datos en `site/data/` (`processes.json`, `processes.xlsx`, `processes.csv`, `config.json` y `status.json`). Se generan con el pipeline o se descargan del artefacto `pipeline-output` de la última ejecución del workflow manual.

En Windows, desde la carpeta del repositorio:

```bat
micromamba run -r D:\micromamba -n secop python -m http.server 8000 --directory site
```

Luego abra <http://localhost:8000/>. Para detener el servidor, presione Ctrl+C. La página no funciona abriendo `index.html` con doble clic, porque el navegador no deja leer los datos desde un archivo local.

## Pruebas

```bat
micromamba run -r D:\micromamba -n secop python -m pytest
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
```

La prueba en navegador real (`scripts/browser_check.py`) usa Microsoft Edge con Playwright; Playwright se instala aparte con `pip install playwright==1.49.1`, solo en el computador donde se corre. Necesita los cinco archivos en `site/data/`:

```bat
set PYTHONPATH=src
micromamba run -r D:\micromamba -n secop python scripts/browser_check.py --output %TEMP%\resultados-navegador.json
```

## Bibliotecas incluidas

- ExcelJS 4.4.0 (licencia MIT), en `site/vendor/exceljs-4.4.0/`. La página la carga solo al descargar el Excel de los resultados filtrados.

## Mantenimiento

- **Archivos de cada año.** Los documentos de los procesos están en un conjunto de datos por año. En 2027 habrá que buscar en datos.gov.co el conjunto "Archivos" de 2027 y agregar su identificador al comienzo de `defaults.document_datasets` en `config/searches.yml`.
