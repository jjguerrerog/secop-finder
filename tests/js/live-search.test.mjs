// site/live-search.js: queries, cleaning (shared cases with pytest) and download.
// Run: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const M = require("../../site/matching.js");
const L = require("../../site/live-search.js");
const fixture = (name) => JSON.parse(readFileSync(new URL(`../fixtures/${name}`, import.meta.url), "utf-8"));

const SYNONYMS = [["puente*", "viaducto*"]];
const search = (raw) => M.makeSearch({ id: "s", name: "S", ...raw }, SYNONYMS);
const base = { search: null, freeText: null, since: "2026-11-01", today: "2026-12-30", excludedModalities: ["Mod'A", "Mod B"] };
const queriesOf = (options) => L.buildQueries({ ...base, ...options }).map((urls) => urls.map((u) => new URL(u).searchParams.get("$query")));
/** The exact condition of each query: after the last "|>". */
const exact = (query) => query.split("|>").at(-1);
/** Which texts the LIKE patterns of a query would let through, on column t or a. */
function passes(query, text) {
  const upper = text.toUpperCase();
  const like = (pattern) => new RegExp(pattern.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/%/g, "[^]*").replace(/_/g, "[^]"), "u").test(upper);
  return query.split("|>").slice(1).every((stage) => {
    const where = stage.split(" where ")[1].split(" order by ")[0];
    const js = where.replace(/[ta] like '((?:[^']|'')*)'/g, (_, p) => String(like(p.replace(/''/g, "'")))).replace(/ or /g, "||").replace(/ and /g, "&&");
    assert.match(js, /^[truefals|&() ]+$/);
    return Function(`return ${js}`)();
  });
}

test("word variants: plain, one per accented vowel, ñ for n, both, and ü", () => {
  assert.deepEqual(L.wordVariants("via"), ["VIA", "VÍA", "VIÁ"]);
  assert.deepEqual(L.wordVariants("diseno").slice(0, 5), ["DISENO", "DÍSENO", "DISÉNO", "DISENÓ", "DISEÑO"]);
  assert.ok(L.wordVariants("senalizacion").includes("SEÑALIZACIÓN"));
  assert.ok(L.wordVariants("desague").includes("DESAGÜE"));
  assert.deepEqual(L.wordVariants("k12"), ["K12"]);
});

test("query: accents, ñ, prefix, phrase and synonyms reach the API", () => {
  const [[query]] = queriesOf({ search: search({ include: ["señalizacion", "estudio de suelos", "puente"] }) });
  for (const text of ["Señalización vial", "SENALIZACION", "Estudio de suelos", "ESTÚDIO  DE SUELOS", "Puentes", "el viaducto"]) {
    assert.ok(passes(query, text), text);
  }
  for (const text of ["Estudio de mercado", "suelos", "carretera"]) assert.ok(!passes(query, text), text);
  assert.match(query, /limit 1001$/);
  assert.match(query, /order by fecha_de_publicacion_del desc/);
});

test("query: free text words are all required and look in entity and reference", () => {
  const freeText = M.parseFreeText('puente "río seco" cma-007', SYNONYMS, true);
  const [[query]] = queriesOf({ freeText });
  assert.match(query, /coalesce\(entidad, ''\).*coalesce\(referencia_del_proceso, ''\)/);
  assert.ok(passes(query, "Viaducto Río Seco Alcaldía CMA-007-2026"));
  assert.ok(!passes(query, "Viaducto Alcaldía CMA-007-2026"));
});

test("query: quotes are escaped and user text cannot leave its string", () => {
  assert.equal(L.soqlString("O'Neil''"), "'O''Neil'''''");
  const freeText = M.parseFreeText("x') or 1=1 -- ' puente% a_b", [], true);
  const [[query]] = queriesOf({ freeText });
  assert.ok(query.includes("not in ('Mod''A', 'Mod B')"));
  const patterns = [...exact(query).matchAll(/like '((?:[^']|'')*)'/g)].map((m) => m[1]);
  assert.ok(patterns.length && patterns.every((p) => /^%[0-9A-ZÁÉÍÓÚÜÑ]+%$/.test(p)), patterns.join());
  assert.ok(!/1=1|--/.test(query));
  assert.ok(!queriesOf({ freeText, excludedModalities: [] })[0][0].includes("not in"));
});

test("query: UNSPSC prefixes of a copied search are included", () => {
  const [[query]] = queriesOf({ search: search({ include: [], unspsc_prefixes: ["8110"] }) });
  assert.match(query, /codigo_principal_de_categoria like 'V1\.8110%'/);
});

test("periods cover every date once, newest first", () => {
  for (const [since, today] of [["2025-01-01", "2026-12-30"], ["2026-12-30", "2026-12-30"], ["2015-06-15", "2027-01-02"], ["2026-12-01", "2027-02-28"]]) {
    const list = L.periods(since, today);
    assert.equal(list[0].before, null);
    assert.equal(list.at(-1).from, since);
    for (let i = 1; i < list.length; i++) assert.equal(list[i].before, list[i - 1].from);
    assert.ok(list.every((p) => p.before === null || p.from < p.before));
  }
  assert.equal(L.periods("2025-01-01", "2026-12-30").length, 8);
});

test("a long query is split; every address fits and together they cover all terms", () => {
  const include = Array.from({ length: 24 }, (_, i) => `mejoramiento${String.fromCharCode(97 + i)} infraestructura educativa`);
  const urls = L.buildQueries({ ...base, search: search({ include }) });
  assert.ok(urls.length === 1 && urls[0].length > 1);
  assert.ok(urls[0].every((u) => u.length <= L.MAX_URL_LENGTH));
  const queries = urls[0].map((u) => new URL(u).searchParams.get("$query"));
  for (const term of include) assert.ok(queries.some((q) => passes(q, term)), term);
  assert.throws(() => L.buildQueries({ ...base, search: search({ include: Array.from({ length: 50 }, (_, i) => `${i}${"anona".repeat(18)}`) }) }), /demasiado larga/);
});

test("nothing to search or no date is an error", () => {
  assert.throws(() => L.buildQueries(base), /palabra/);
  assert.throws(() => L.buildQueries({ ...base, freeText: M.parseFreeText("- ;", [], true) }), /palabra/);
  assert.throws(() => L.buildQueries({ ...base, since: "", search: search({ include: ["a"] }) }), /fecha/);
});

// --- Cleaning -----------------------------------------------------------------

const cases = fixture("live_cases.json");
const rowsById = new Map(Object.values(fixture("secop_rows.json").groups).flat().map((r) => [r.id_del_proceso, r]));
const processRows = (rows) => L.processRows(rows, {
  now: cases.now, recordTypes: cases.record_types, knownPhases: cases.known_phases,
  searches: cases.searches.map((s) => M.makeSearch(s, cases.synonyms)),
});

test("shared live cases (same as pytest)", () => {
  const failures = [];
  for (const c of cases.cases) {
    const got = processRows(c.rows.map((r) => ({ ...rowsById.get(r.id), ...r.set })));
    const partial = got.map((g, i) => Object.fromEntries(Object.keys(c.expected[i] || {}).map((k) => [k, g[k]])));
    try {
      assert.deepEqual(partial, c.expected);
    } catch {
      failures.push({ name: c.name, partial });
    }
  }
  assert.deepEqual(failures, []);
});

test("every fixture row gives the same record as Python, with the same fields", () => {
  const got = processRows([...rowsById.values()]);
  assert.deepEqual(got, cases.all_rows_expected);
  assert.deepEqual(Object.keys(got[0]).sort(), Object.keys(cases.all_rows_expected[0]).sort());
});

test("exclusions and ignored phrases apply to live rows", () => {
  const own = search({ include: ["puente*"], exclude: ["peatonal"], ignore_phrases: ["puente grua"] });
  const titles = ["Puente vehicular", "Puente peatonal", "Puente grúa", "Puente grúa y puente vial"];
  const row = [...rowsById.values()][0];
  const got = processRows(titles.map((t, i) => ({ ...row, id_del_portafolio: "P" + i, nombre_del_procedimiento: t, descripci_n_del_procedimiento: "" })));
  const kept = got.filter((p) => M.matchSearch(own, [p.title, p.description].map(M.normalizeText), [])).map((p) => p.title);
  assert.deepEqual(kept, ["Puente vehicular", "Puente grúa y puente vial"]);
});

// --- Download -------------------------------------------------------------------

const rows = (count, start, date) => Array.from({ length: count }, (_, i) => ({ id_del_proceso: "R" + (start + i), fecha_de_publicacion_del: date }));
const ok = (body) => ({ ok: true, status: 200, json: async () => body });
const run = (queries, fetch, extra = {}) =>
  L.fetchAll(queries, { fetch, signal: new AbortController().signal, retryWaitMs: 1, ...extra });

test("rows of all queries are joined, without repeats, newest first", async () => {
  const answers = { a: rows(2, 0, "2026-12-01"), b: rows(2, 1, "2026-12-01"), c: rows(1, 9, "2026-10-01") };
  const progress = [];
  const result = await run([["a", "b"], ["c"]], async (url) => ok(answers[url]), { onProgress: (d, t) => progress.push([d, t]) });
  assert.deepEqual(result.rows.map((r) => r.id_del_proceso), ["R0", "R1", "R2", "R9"]);
  assert.equal(result.truncated, false);
  assert.deepEqual(progress, [[1, 3], [2, 3], [3, 3]]);
});

test("more than 1,000 rows: the newest 1,000 and a warning; exactly 1,000: none", async () => {
  const more = await run([["a"], ["b"]], async (u) => ok(u === "a" ? rows(700, 0, "2026-12-01") : rows(700, 1000, "2026-09-01")));
  assert.equal(more.rows.length, 1000);
  assert.equal(more.truncated, true);
  assert.equal(more.rows.filter((r) => r.fecha_de_publicacion_del === "2026-12-01").length, 700);
  assert.equal((await run([["a"]], async () => ok(rows(1000, 0, "2026-12-01")))).truncated, false);
});

test("older periods are not asked once the recent ones pass 1,000 rows", async () => {
  const asked = [];
  const result = await run(Array.from({ length: 8 }, (_, i) => [i]), async (i) => { asked.push(i); return ok(rows(600, i * 1000, `2026-${String(12 - i).padStart(2, "0")}-01`)); });
  assert.ok(asked.length < 8, String(asked));
  assert.equal(result.rows.at(-1).fecha_de_publicacion_del, "2026-11-01");
  // A slow recent period: older rows alone never close the search.
  const slow = await run([["slow"], ["b"], ["c"]], async (u) => {
    if (u === "slow") await new Promise((r) => setTimeout(r, 30));
    return ok(rows(u === "slow" ? 300 : 800, u.charCodeAt(0) * 1000, u === "slow" ? "2026-12-01" : u === "b" ? "2026-09-01" : "2026-06-01"));
  });
  assert.equal(slow.rows.filter((r) => r.fecha_de_publicacion_del === "2026-12-01").length, 300);
});

test("zero rows is a valid empty answer", async () => {
  assert.deepEqual(await run([["a"]], async () => ok([])), { rows: [], truncated: false });
});

test("errors: 429 and 5xx are tried again once; others are not; all give a clear message", async () => {
  let calls = 0;
  const flaky = async () => (++calls === 1 ? { ok: false, status: 503 } : ok(rows(1, 0, "2026-12-01")));
  assert.equal((await run([["a"]], flaky)).rows.length, 1);
  calls = 0;
  await assert.rejects(run([["a"]], async () => { calls++; return { ok: false, status: 500 }; }), /error 500/);
  assert.equal(calls, 2);
  calls = 0;
  await assert.rejects(run([["a"]], async () => { calls++; return { ok: false, status: 400 }; }), /error 400/);
  assert.equal(calls, 1);
  await assert.rejects(run([["a"]], async () => { throw new TypeError("Failed to fetch"); }), /no hubo conexión/);
  await assert.rejects(run([["a"]], async () => ok({ error: true })), /formato esperado/);
  await assert.rejects(run([["a"]], async () => ({ ok: true, json: async () => JSON.parse("[{") })), /incompleta/);
  await assert.rejects(run([["a"], ["b"]], async (u) => (u === "a" ? ok([]) : { ok: false, status: 404 })), /error 404/);
});

const hang = (_, { signal }) => new Promise((_, reject) => signal.addEventListener("abort", () => reject(new DOMException("x", "AbortError"))));

test("cancel and timeout stop the request", async () => {
  const controller = new AbortController();
  const pending = L.fetchAll([["a"], ["b"]], { fetch: hang, signal: controller.signal });
  setTimeout(() => controller.abort(), 10);
  await assert.rejects(pending, { name: "AbortError" });
  await assert.rejects(run([["a"]], hang, { timeoutMs: 10 }), /tardó demasiado/);
});
