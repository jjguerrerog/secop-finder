// site/matching.js against the same case files as the Python tests.
// Run: node --test tests/js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const M = require("../../site/matching.js");
const fixture = (name) =>
  JSON.parse(readFileSync(new URL(`../fixtures/${name}`, import.meta.url), "utf-8"));
const cases = fixture("matching_cases.json");

function searchesFromCases(data) {
  const searches = {};
  for (const raw of data.searches) searches[raw.id] = M.makeSearch(raw, data.synonyms);
  return searches;
}

test("normalization cases", () => {
  for (const c of cases.normalization) assert.equal(M.normalizeText(c.input), c.expected, c.input);
});

test("masking cases", () => {
  for (const c of cases.masking) {
    const patterns = c.phrases.map((p) => M.overlapping(p));
    assert.equal(M.maskText(M.normalizeText(c.text), patterns), c.expected, c.name);
  }
});

test("shared matching cases (same as pytest)", () => {
  const searches = searchesFromCases(cases);
  const failures = [];
  for (const c of cases.cases) {
    const selected = (c.searches || cases.default_searches).map((id) => searches[id]);
    const got = {};
    for (const m of M.matchProcess(selected, c.title, c.description, c.unspsc_codes)) got[m.search_id] = m.labels;
    try {
      assert.deepEqual(got, c.expected);
    } catch {
      failures.push({ name: c.name, got, expected: c.expected });
    }
  }
  assert.deepEqual(failures, []);
});

test("reordered ignore phrases give the same result on every case", () => {
  const s = searchesFromCases(cases);
  for (const c of cases.cases) {
    const a = M.matchProcess([s.masked], c.title, c.description, c.unspsc_codes);
    const b = M.matchProcess([s.masked_reordered], c.title, c.description, c.unspsc_codes);
    assert.deepEqual(a.map((m) => m.labels), b.map((m) => m.labels), c.name);
  }
});

test("accent and case variants give the same result", () => {
  const search = M.makeSearch({ id: "h", name: "H", include: ["hidrolog*"] }, []);
  for (const v of ["hidrologia", "HIDROLOGÍA", "Hidrología"]) {
    assert.deepEqual(M.matchProcess([search], `Estudio de ${v}`, null, []).map((m) => m.search_id), ["h"]);
  }
});

test("term in group rules", () => {
  const group = ["movimiento en masa", "deslizamiento*"];
  assert.ok(M.termInGroup("Movimiento en MASA", group));
  assert.ok(M.termInGroup("deslizamientos", group));
  assert.ok(M.termInGroup("deslizamientos*", group));
  assert.ok(!M.termInGroup("desliz*", group));
  assert.ok(!M.termInGroup("movimientos en masa", group));
});

test("synonyms expand once without chaining", () => {
  const groups = [["a1", "a2"], ["b1", "b2"]];
  assert.deepEqual(M.expandSynonyms(["a2"], groups), [["a1", "a2"]]);
  assert.deepEqual(M.expandSynonyms(["a1", "a2"], groups), []);
});

test("a term in two synonym groups is an error", () => {
  assert.throws(() =>
    M.makeSearch({ id: "s", name: "S", include: ["deslizamientos"] }, [["deslizamiento*", "talud*"], ["deslizamientos", "derrumbe*"]]),
  );
});

test("mask separator is not a word character nor a space", () => {
  assert.ok(!/[0-9a-z\s]/.test(M.MASK_SEPARATOR));
  assert.equal(M.normalizeText(M.MASK_SEPARATOR), M.MASK_SEPARATOR);
});

test("shared free text cases (same as pytest)", () => {
  const data = fixture("free_text_cases.json");
  const fields = data.processes.map((p) => ({
    id: p.id,
    fields: ["title", "description", "entity", "reference"].map((k) => M.normalizeText(p[k])),
  }));
  const failures = [];
  for (const c of data.cases) {
    const query = M.parseFreeText(c.query, data.synonyms, c.use_synonyms !== false);
    const got = fields.filter((p) => M.matchFreeText(query, p.fields)).map((p) => p.id);
    const added = Object.fromEntries(query.tokens.map((t) => [t.text, t.added]));
    try {
      assert.deepEqual(got, c.expected);
      assert.deepEqual(added, c.added);
    } catch {
      failures.push({ name: c.name, got, added });
    }
  }
  assert.deepEqual(failures, []);
});

test("shared exclude cases (same as pytest)", () => {
  const data = fixture("free_text_cases.json");
  assert.ok(data.exclude_cases.length >= 10);
  const failures = [];
  for (const c of data.exclude_cases) {
    const query = M.parseFreeText(c.query || "", data.synonyms, c.use_synonyms !== false);
    const excluded = M.parseExcludeText(c.exclude);
    const got = data.processes
      .filter((p) => {
        const fields = ["title", "description", "entity", "reference"].map((k) => M.normalizeText(p[k]));
        return M.matchFreeText(query, fields) && !M.matchExclude(excluded, fields.slice(0, 2));
      })
      .map((p) => p.id);
    try {
      assert.deepEqual(got, c.expected);
    } catch {
      failures.push({ name: c.name, got });
    }
  }
  assert.deepEqual(failures, []);
});

test("exclude variants give the same tokens", () => {
  const variants = ["construccion", "construcción", "CONSTRUCCIÓN", "construcción"];
  const keys = new Set(variants.map((v) => JSON.stringify(M.parseExcludeText(v).tokens.map((t) => [t.text, t.pattern.source]))));
  assert.equal(keys.size, 1);
});

test("file names and document priority follow links.py", () => {
  assert.equal(M.normalizeFileName("02_Estudios-Previos.FINAL.pdf"), "02 estudios previos final pdf");
  assert.equal(M.normalizeFileName("INVITACIÓN_PÚBLICA"), "invitacion publica");
  const patterns = M.compilePriority(["pliego", "estudio previo"]);
  assert.equal(M.documentRank("PLIEGO DE CONDICIONES.pdf", patterns), 0);
  assert.equal(M.documentRank("PROYECTO DE PLIEGOS.pdf", patterns), -1);
  assert.equal(M.documentRank("ESTUDIOS PREVIOS.pdf", patterns), -1);
  assert.equal(M.documentRank("Estudio_previo.docx", patterns), 1);
  assert.equal(M.documentRank("PROYECTO DE PLIEGOS.pdf", M.compilePriority(["pliego*"])), 0);
});
