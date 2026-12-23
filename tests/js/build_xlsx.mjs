// Builds the browser Excel (site/excel.js + ExcelJS) from a data folder, so
// pytest can compare it with the nightly processes.xlsx (tests/test_browser_excel.py).
// Usage: node tests/js/build_xlsx.mjs <data dir> <output.xlsx> [filters text]
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const ExcelJS = require("../../site/vendor/exceljs-4.4.0/exceljs.min.js");
const SecopExcel = require("../../site/excel.js");

const [dataDir, output, filters] = process.argv.slice(2);
const read = (name) => JSON.parse(readFileSync(path.join(dataDir, name), "utf-8"));
const config = read("config.json");
const payload = read("processes.json");
const status = read("status.json");
const workbook = SecopExcel.buildWorkbook(ExcelJS, {
  processes: payload.processes,
  config,
  info: {
    generatedAt: payload.generated_at,
    sourceLastModified: payload.source.source_last_modified,
    latestPublishedAt: status.latest_published_at,
    filters: filters || null,
  },
});
// Same path as the browser: writeBuffer, then save the bytes.
writeFileSync(output, Buffer.from(await workbook.xlsx.writeBuffer()));
console.log(`wrote ${output} with ${payload.processes.length} rows`);
