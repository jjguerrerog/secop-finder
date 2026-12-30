// Real check of "Buscar en todo el SECOP" (task 6): time of each query and
// comparison with the base in site/data for the saved searches.
// Calls the public API; each query brings at most 1,001 rows.
//
//   node scripts/compare_live.mjs --since 2026-11-01 [--text "palabra"] [--only id,id]
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const M = require("../site/matching.js");
const L = require("../site/live-search.js");
const args = process.argv.slice(2);
const option = (name) => { const i = args.indexOf("--" + name); return i < 0 ? null : args[i + 1]; };
const read = (name) => JSON.parse(readFileSync(new URL(`../site/data/${name}`, import.meta.url), "utf-8"));
const config = read("config.json");
const base = read("processes.json");
const since = option("since") || config.published_since;
const only = option("only");
const now = new Date(Date.now() - 5 * 3600 * 1000).toISOString().slice(0, 19);
const compiled = config.searches.map((s) => M.makeSearch(s, config.synonyms));
const jobs = option("text")
  ? [{ name: `texto: ${option("text")}`, search: null, freeText: M.parseFreeText(option("text"), config.synonyms, true) }]
  : compiled.filter((s) => !only || only.split(",").includes(s.id)).map((s) => ({ name: s.id, search: s, freeText: null }));

for (const job of jobs) {
  const queries = L.buildQueries({ ...job, since, today: now.slice(0, 10), excludedModalities: config.excluded_modalities });
  const started = Date.now();
  const result = await L.fetchAll(queries, { fetch, signal: new AbortController().signal });
  const seconds = (Date.now() - started) / 1000;
  const live = L.processRows(result.rows, {
    now, recordTypes: config.record_types, searches: compiled, knownPhases: [...new Set(base.processes.map((p) => p.phase).filter(Boolean))],
  });
  const matches = (p) => (job.search ? p.matched_searches.includes(job.search.id)
    : M.matchFreeText(job.freeText, [p.title, p.description, p.entity, p.reference].map(M.normalizeText)));
  const report = { name: job.name, since, queries: queries.flat().length, seconds, rows: result.rows.length, truncated: result.truncated, live: live.filter(matches).length };
  if (job.search) {
    // If the query was cut at 1,000 rows, compare only the dates it covers.
    const oldest = result.truncated ? result.rows.at(-1).fecha_de_publicacion_del.slice(0, 19) : since;
    const expected = base.processes.filter((p) => matches(p) && p.published_at && p.published_at >= since && p.published_at.slice(0, 19) > oldest);
    const ids = new Set(live.filter(matches).map((p) => p.process_id));
    const missing = expected.filter((p) => !ids.has(p.process_id));
    const baseIds = new Set(base.processes.map((p) => p.process_id));
    report.base_generated_at = base.generated_at;
    report.compared_after = oldest;
    report.base = expected.length;
    report.missing_in_live = missing.map((p) => `${p.process_id} ${p.published_at} ${p.modality}`);
    const added = live.filter((p) => matches(p) && !baseIds.has(p.process_id));
    report.only_in_live = added.length;
    report.only_in_live_dates = added.map((p) => p.published_at.slice(0, 10)).sort().filter((_, i, all) => i === 0 || i === all.length - 1);
  }
  console.log(JSON.stringify(report, null, 1));
}
