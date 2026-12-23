/*
 * Excel de los resultados filtrados, hecho en el navegador con ExcelJS
 * (SPEC sección 7). Es el espejo de build_xlsx en src/secop/export.py:
 * mismas columnas (columns.json, publicado en data/config.json), listas
 * desplegables, formatos, primera fila fija, autofiltro y hoja "Información".
 *
 * ExcelJS no se carga con la página: app.js lo pide solo al descargar.
 * Funciona en el navegador (window.SecopExcel) y en Node (module.exports).
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.SecopExcel = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const EXCEL_MAX_URL_LENGTH = 2079;
  const EXCEL_MAX_HYPERLINKS = 65530;
  const HEADER_FILL = "FFDDE6EE";
  const USER_FILL = "FFFFF8DC";
  const LINK_COLOR = "FF0563C1";
  const SEARCH_COLUMN_TYPE = "search";
  const ALLOWED_DOMAIN = "secop.gov.co";
  const LOGIN_PATH = "/sts/users/login";

  /** La misma validación que extract_url en Python. */
  function safeSecopUrl(value) {
    if (!value || typeof value !== "string") return null;
    let parsed;
    try {
      parsed = new URL(value.trim());
    } catch (error) {
      return null;
    }
    const host = parsed.hostname.toLowerCase();
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    if (host !== ALLOWED_DOMAIN && !host.endsWith("." + ALLOWED_DOMAIN)) return null;
    if (parsed.pathname.toLowerCase().startsWith(LOGIN_PATH)) return null;
    return value.trim();
  }

  /**
   * Columnas de datos con el marcador "searches" reemplazado por una columna
   * por búsqueda (mismo orden que searches.yml), como ColumnsSpec.bind_searches.
   */
  function expandColumns(columnsSpec, searches) {
    const expanded = [];
    for (const column of columnsSpec.columns) {
      if (column.type !== "searches") {
        expanded.push(column);
        continue;
      }
      for (const search of searches) {
        expanded.push({
          field: column.field,
          header: search.name,
          type: SEARCH_COLUMN_TYPE,
          width: column.width || 14,
          search_id: search.id,
        });
      }
    }
    return expanded;
  }

  /** Fecha "2026-12-16T17:46:03-05:00" como Date cuyos campos UTC son la hora de Colombia. */
  function excelDate(value) {
    if (!value) return null;
    const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})/.exec(value);
    if (!match) return null;
    return new Date(Date.UTC(+match[1], +match[2] - 1, +match[3], +match[4], +match[5], +match[6]));
  }

  function linkLabel(process, spec) {
    const urlType = process.url ? process.url_type || "process" : "none";
    const label = spec.labels.url_type[urlType];
    return label === undefined ? urlType : label;
  }

  /** Valor de una celda antes del formato, como cell_value en Python. */
  function cellValue(process, column, spec) {
    const value = process[column.field];
    switch (column.type) {
      case "label": {
        if (value === null || value === undefined) return null;
        const label = spec.labels[column.field][value];
        return label === undefined ? value : label;
      }
      case "list":
        return value && value.length ? value.map(String).join(spec.list_separator) : null;
      case SEARCH_COLUMN_TYPE:
        return (value || []).indexOf(column.search_id) >= 0 ? spec.labels.search_match : null;
      case "link":
        return linkLabel(process, spec);
      case "datetime":
        return excelDate(value);
      case "number":
        return typeof value === "number" && isFinite(value) ? value : null;
      default:
        return value === null || value === undefined ? null : String(value);
    }
  }

  function headerStyle() {
    return {
      font: { bold: true },
      fill: { type: "pattern", pattern: "solid", fgColor: { argb: HEADER_FILL } },
      border: { top: { style: "thin" }, left: { style: "thin" }, bottom: { style: "thin" }, right: { style: "thin" } },
      alignment: { wrapText: true, vertical: "top" },
    };
  }

  /**
   * Arma el libro.
   * options: {processes, config (data/config.json), info: {generatedAt,
   *   sourceLastModified, latestPublishedAt, filters (texto o null)}}
   */
  function buildWorkbook(ExcelJS, options) {
    const config = options.config;
    const spec = config.columns;
    const searches = config.searches.map(function (s) { return { id: s.id, name: s.name }; });
    const columns = expandColumns(spec, searches);
    const processes = options.processes;
    const workbook = new ExcelJS.Workbook();
    const sheet = workbook.addWorksheet(spec.sheets.data, { views: [{ state: "frozen", ySplit: 1 }] });

    const userCount = spec.user_columns.length;
    const headers = spec.user_columns.map(function (c) { return c.header; })
      .concat(columns.map(function (c) { return c.header; }));
    sheet.columns = spec.user_columns.map(function (c) {
      return { width: c.width || 12, style: { fill: { type: "pattern", pattern: "solid", fgColor: { argb: USER_FILL } } } };
    }).concat(columns.map(function (c) { return { width: c.width || 14 }; }));

    const headerRow = sheet.getRow(1);
    headers.forEach(function (header, index) {
      const cell = headerRow.getCell(index + 1);
      cell.value = header;
      cell.style = headerStyle();
    });

    const dateFormat = spec.formats.datetime_excel;
    const numberFormat = spec.formats.number_excel;
    let hyperlinks = 0;
    processes.forEach(function (process, rowOffset) {
      const row = sheet.getRow(rowOffset + 2);
      columns.forEach(function (column, index) {
        const value = cellValue(process, column, spec);
        const cell = row.getCell(userCount + index + 1);
        if (column.type === "link") {
          const url = safeSecopUrl(process[column.field]);
          if (url && url.length <= EXCEL_MAX_URL_LENGTH && hyperlinks < EXCEL_MAX_HYPERLINKS) {
            cell.value = { text: value, hyperlink: url };
            cell.font = { color: { argb: LINK_COLOR }, underline: true };
            hyperlinks += 1;
          } else {
            cell.value = value;
          }
          return;
        }
        if (value === null) return;
        cell.value = value;
        if (value instanceof Date) cell.numFmt = dateFormat;
        else if (typeof value === "number") cell.numFmt = numberFormat;
      });
    });

    const lastRow = Math.max(processes.length, 1) + 1;
    spec.user_columns.forEach(function (column, index) {
      if (!column.options || !column.options.length) return;
      const letter = columnLetter(index + 1);
      sheet.dataValidations.add(letter + "2:" + letter + lastRow, {
        type: "list",
        allowBlank: true,
        showErrorMessage: true,
        formulae: ['"' + column.options.join(",") + '"'],
      });
    });
    sheet.autoFilter = { from: { row: 1, column: 1 }, to: { row: processes.length + 1, column: headers.length } };

    writeInfoSheet(workbook, config, options.info, processes.length);
    return workbook;
  }

  function columnLetter(number) {
    let letters = "";
    while (number > 0) {
      const rest = (number - 1) % 26;
      letters = String.fromCharCode(65 + rest) + letters;
      number = Math.floor((number - 1) / 26);
    }
    return letters;
  }

  function writeInfoSheet(workbook, config, info, rowCount) {
    const spec = config.columns;
    const texts = spec.info;
    const source = config.source;
    const sheet = workbook.addWorksheet(spec.sheets.info);
    sheet.columns = [{ width: 34 }, { width: 100 }];
    const title = sheet.getCell("A1");
    title.value = texts.title;
    title.font = { bold: true, size: 14 };
    const filters = info.filters || texts.full_base_filter.replace("{published_since}", config.published_since);
    const searches = config.searches.map(function (s) { return s.name; }).join(spec.list_separator);
    const rows = [
      [texts.source_label, source.name],
      [texts.source_url_label, { url: source.dataset_url, text: source.dataset_url }],
      [texts.license_label, { url: source.license_url, text: source.license }],
      [texts.updated_label, excelDate(info.generatedAt)],
      [texts.source_updated_label, info.sourceLastModified || null],
      [texts.latest_published_label, excelDate(info.latestPublishedAt)],
      [texts.rows_label, rowCount],
      [texts.filters_label, filters],
      [texts.searches_label, searches],
      [texts.validity_note_label, texts.validity_note],
      [texts.user_columns_note_label, texts.user_columns_note],
    ];
    rows.forEach(function (pair, offset) {
      const rowNumber = offset + 3;
      const label = sheet.getCell(rowNumber, 1);
      label.value = pair[0];
      label.font = { bold: true };
      label.alignment = { vertical: "top" };
      const value = pair[1];
      if (value === null || value === undefined) return;
      const cell = sheet.getCell(rowNumber, 2);
      if (value instanceof Date) {
        cell.value = value;
        cell.numFmt = spec.formats.datetime_excel;
        cell.alignment = { horizontal: "left", vertical: "top" };
      } else if (typeof value === "object") {
        cell.value = { text: value.text, hyperlink: value.url };
        cell.font = { color: { argb: LINK_COLOR }, underline: true };
        cell.alignment = { vertical: "top" };
      } else {
        cell.value = value;
        cell.alignment = { wrapText: true, vertical: "top" };
      }
    });
  }

  return {
    safeSecopUrl: safeSecopUrl,
    expandColumns: expandColumns,
    excelDate: excelDate,
    cellValue: cellValue,
    buildWorkbook: buildWorkbook,
  };
});
