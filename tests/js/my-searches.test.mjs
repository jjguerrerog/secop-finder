// site/my-searches.js: lists, validation, browser storage and shared links.
// Run: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const M = require("../../site/matching.js");
const S = require("../../site/my-searches.js");

const REPO_SYNONYMS = [["movimiento en masa", "deslizamiento*"], ["ptap", "planta de tratamiento"]];
const definition = (extra) => ({
  name: "Puentes", include: ["puente*"], exclude: [], ignore_phrases: [], synonyms: [], unspsc_prefixes: [], use_synonyms: true, ...extra,
});
const errorsOf = (raw) => S.validateDefinition(raw, REPO_SYNONYMS).errors;

/** localStorage with the failures a browser can have. */
class FakeStorage {
  constructor() { this.data = new Map(); this.fail = null; }
  getItem(key) { if (this.fail === "blocked") throw new Error("denied"); return this.data.has(key) ? this.data.get(key) : null; }
  setItem(key, value) {
    if (this.fail === "blocked") throw new Error("denied");
    if (this.fail === "full") { const e = new Error("full"); e.name = "QuotaExceededError"; throw e; }
    this.data.set(key, String(value));
  }
}

test("lists split by commas; quotes keep commas; editing round trip", () => {
  assert.deepEqual(S.splitList("puente*, estudio de suelos ,, PUENTE*,\n vía"), ["puente*", "estudio de suelos", "vía"]);
  assert.deepEqual(S.splitList('"placa, cuneta", tubo 2", “uno, dos”, «tres»'), ["placa, cuneta", 'tubo 2"', "uno, dos", "tres"]);
  assert.deepEqual(S.splitList('"sin cerrar, otra'), ['"sin cerrar', "otra"]);
  assert.deepEqual(S.splitList(" , ,"), []);
  for (const terms of [["a, b", 'c"d', '"e"', 'f "g", h', "ñandú: #1"], ["“x", "y"]]) {
    assert.deepEqual(S.splitList(S.joinList(terms)), terms);
  }
  const groups = [["puente*", "viaducto*"], ["a, b", "c"]];
  assert.deepEqual(S.splitGroups(S.joinGroups(groups)), groups);
});

test("a valid definition is cleaned and compiles with repository and own synonyms", () => {
  const { definition: d, errors } = S.validateDefinition(
    { name: "  Taludes\n", include: ["deslizamientos", "Deslizamientos"], synonyms: [["puente*", "viaducto*"]] }, REPO_SYNONYMS);
  assert.deepEqual(errors, []);
  assert.equal(d.name, "Taludes");
  assert.deepEqual(d.include, ["deslizamientos"]);
  const search = S.compile(definition({ include: ["puente", "deslizamientos"], synonyms: [["puente*", "viaducto*"]] }), REPO_SYNONYMS, "x");
  const ids = (title) => M.matchProcess([search], title, "", []).flatMap((m) => m.labels);
  assert.deepEqual(ids("Viaductos del sur"), ["viaducto* (sinónimo de puente)"]);
  assert.deepEqual(ids("Movimiento en masa"), ["movimiento en masa (sinónimo de deslizamientos)"]);
});

test("invalid definitions say which field is wrong", () => {
  const field = (raw) => errorsOf(raw).map((e) => e.field);
  assert.deepEqual(field(definition({ name: "  " })), ["name"]);
  assert.deepEqual(field(definition({ include: [] })), ["include"]);
  assert.deepEqual(field(definition({ include: ["--"] })), ["include"]);
  assert.deepEqual(field(definition({ include: ["pu*nte"] })), ["include"]);
  assert.deepEqual(field(definition({ exclude: ["a".repeat(101)] })), ["exclude"]);
  assert.deepEqual(field(definition({ exclude: [3] })), ["exclude"]);
  assert.deepEqual(field(definition({ synonyms: [["puente"]] })), ["synonyms"]);
  assert.deepEqual(field(definition({ synonyms: "x" })), ["synonyms"]);
  assert.deepEqual(field(definition({ use_synonyms: "no" })), ["synonyms"]);
  assert.deepEqual(field(definition({ include: Array.from({ length: 51 }, (_, i) => "w" + i) })), ["include"]);
  assert.deepEqual(field(definition({ include: Array.from({ length: 50 }, (_, i) => "w" + i) })), []);
  for (const raw of [null, [], "x", 4]) assert.equal(errorsOf(raw).length, 1);
});

test("a word in two synonym groups is reported by name and not accepted", () => {
  const own = S.validateDefinition(definition({ synonyms: [["deslizamientos", "derrumbe*"]] }), REPO_SYNONYMS);
  assert.equal(own.definition, null);
  assert.equal(own.errors[0].field, "synonyms");
  assert.match(own.errors[0].message, /«deslizamientos» queda en dos grupos/);
  const twoOwn = errorsOf(definition({ synonyms: [["puente", "viaducto"], ["puente", "pontón"]] }));
  assert.match(twoOwn[0].message, /«puente»/);
  // Only the included word joins the two groups.
  const included = [["puente*", "viaducto"], ["puentes col*", "pontón"]];
  assert.match(errorsOf(definition({ include: ["puentes colgantes"], synonyms: included }))[0].message, /puentes col/);
});

test("names: copies get a free number, ignoring case and accents", () => {
  assert.equal(S.uniqueName("Vías", []), "Vías");
  assert.equal(S.uniqueName("Vías", ["VIAS"]), "Vías (2)");
  assert.equal(S.uniqueName("Vías (2)", ["vias", "vias (2)"]), "Vías (3)");
  assert.ok(S.uniqueName("x".repeat(100), ["x".repeat(100)]).length <= 100);
});

test("store: create, edit, duplicate, delete, and keep after reopening", () => {
  const storage = new FakeStorage();
  const store = S.createStore(storage, REPO_SYNONYMS);
  assert.equal(store.problem, null);
  const first = store.save(definition());
  assert.ok(first.saved);
  store.save(definition({ name: "Puentes y viaductos", include: ["puente*", "viaducto*"] }), first.id);
  const copy = store.save(S.copyOf(store.get(first.id), store.list().map((s) => s.name)));
  assert.deepEqual(S.createStore(storage, REPO_SYNONYMS).list().map((s) => s.name), ["Puentes y viaductos", "Puentes y viaductos (2)"]);
  store.remove(first.id);
  const reopened = S.createStore(storage, REPO_SYNONYMS);
  assert.deepEqual(reopened.list().map((s) => s.id), [copy.id]);
  assert.equal(JSON.parse(storage.data.get(S.STORAGE_KEY)).version, S.STORAGE_VERSION);
});

test("store: two tabs do not erase each other's searches", () => {
  const storage = new FakeStorage();
  const a = S.createStore(storage, []);
  const b = S.createStore(storage, []);
  a.save(definition({ name: "A" }));
  b.save(definition({ name: "B" }));
  assert.deepEqual(S.createStore(storage, []).list().map((s) => s.name), ["A", "B"]);
});

test("store: blocked, missing or full storage works in memory and says so", () => {
  const blocked = new FakeStorage();
  blocked.fail = "blocked";
  for (const storage of [blocked, null]) {
    const store = S.createStore(storage, []);
    assert.equal(store.problem, "blocked");
    const saved = store.save(definition());
    assert.equal(saved.saved, false);
    assert.equal(store.get(saved.id).name, "Puentes");
  }
  const full = new FakeStorage();
  const store = S.createStore(full, []);
  store.save(definition({ name: "Antes" }));
  full.fail = "full";
  assert.equal(store.save(definition()).saved, false);
  assert.equal(store.problem, "full");
  assert.deepEqual(store.list().map((s) => s.name), ["Antes", "Puentes"]);
  assert.deepEqual(S.createStore(full, []).list().map((s) => s.name), ["Antes"]);
});

test("store: damaged data does not break the page, keeps what is valid and a copy", () => {
  for (const text of ["{oops", "[]", "null", '{"version":"1","searches":[]}', '{"version":1}']) {
    const storage = new FakeStorage();
    storage.data.set(S.STORAGE_KEY, text);
    const store = S.createStore(storage, []);
    assert.equal(store.problem, "damaged", text);
    assert.deepEqual(store.list(), []);
    assert.ok(store.save(definition()).saved);
    assert.equal(storage.data.get(S.BACKUP_KEY), text);
  }
  const storage = new FakeStorage();
  storage.data.set(S.STORAGE_KEY, JSON.stringify({ version: 1, searches: [{ id: "my-1", ...definition() }, { id: "my-2", name: 5 }, 7] }));
  const store = S.createStore(storage, []);
  assert.equal(store.problem, "damaged");
  assert.deepEqual(store.list().map((s) => s.id), ["my-1"]);
});

test("store: a newer format is not read nor overwritten", () => {
  const storage = new FakeStorage();
  const text = JSON.stringify({ version: 99, searches: [{ x: 1 }] });
  storage.data.set(S.STORAGE_KEY, text);
  const store = S.createStore(storage, []);
  assert.equal(store.problem, "newer");
  assert.equal(store.save(definition()).saved, false);
  assert.equal(storage.data.get(S.STORAGE_KEY), text);
});

test("store: a search that now conflicts with the repository synonyms is kept", () => {
  const storage = new FakeStorage();
  S.createStore(storage, []).save(definition({ synonyms: [["ptap", "planta"]] }));
  const store = S.createStore(storage, REPO_SYNONYMS);
  assert.equal(store.problem, null);
  assert.equal(store.list().length, 1);
  assert.throws(() => S.compile(store.list()[0], REPO_SYNONYMS, "x"));
});

const FILTERS = {
  text: 'señalización "vía férrea" 🚧', exclude: "construcción de vías, interventoría", useSynonyms: false, savedSearch: "roads",
  deadlineStatus: ["open"], recordType: ["tender"], department: "Bogotá D.C.", modality: "Mínima cuantía", linkType: "Otra fase",
  priceMin: 0, priceMax: 2.5e9, deadlineFrom: "2026-12-30", deadlineTo: "", publishedFrom: "", publishedTo: "2026-12-31",
};

test("link: filters round trip", () => {
  const { hash } = S.encodeLink(FILTERS, null);
  assert.match(hash, /^#s=1\.[A-Za-z0-9_-]+$/);
  const { deadlineTo, publishedFrom, ...expected } = FILTERS;
  assert.deepEqual(S.decodeLink(hash, []), { filters: expected, definition: null });
  assert.deepEqual(S.decodeLink(S.encodeLink({ deadlineStatus: [] }, null).hash, []).filters, { deadlineStatus: [] });
});

test("link: own search round trip with accents, quotes, emoji and markup", () => {
  const own = definition({
    name: '<script>alert("ñ")</script> 🌊 «Vías»', include: ['tubo 2"', "a, b", "señal*", "🚧 vía"], exclude: ["x: #1"],
    ignore_phrases: ["puente grúa"], synonyms: [["puente*", "viaducto*"]], use_synonyms: false,
  });
  const link = S.decodeLink(S.encodeLink({ ...FILTERS, savedSearch: "my-1" }, own).hash, REPO_SYNONYMS);
  assert.deepEqual(link.definition, own);
  assert.equal(link.filters.savedSearch, undefined);
});

const withPayload = (payload, version = 1) =>
  `#s=${version}.` + Buffer.from(typeof payload === "string" ? payload : JSON.stringify(payload)).toString("base64url");

test("link: damaged, too long, other version or wrong types give an error, never a throw", () => {
  const good = S.encodeLink({ text: "vía" }, definition()).hash;
  for (const hash of ["#s=", "#s=x", "#s=1.", "#s=1.%%%", good.slice(0, -5), good + "*", withPayload("nope"), withPayload("null"),
    withPayload({}), withPayload({ f: [] }), withPayload({ f: { text: 5 } }), withPayload({ f: { priceMin: "1" } }), withPayload({ f: { priceMin: -1 } }),
    withPayload({ f: { deadlineFrom: "ayer" } }), withPayload({ f: { deadlineStatus: "open" } }), withPayload({ f: { recordType: ["<b>"] } }),
    withPayload({ f: { useSynonyms: 1 } }), withPayload({ f: {}, q: null }), withPayload({ f: {}, q: { name: "x", include: "y" } }),
    withPayload({ f: {}, q: definition({ include: Array.from({ length: 51 }, (_, i) => "w" + i) }) }),
    withPayload({ f: {}, q: definition({ include: ["a".repeat(101)] }) }), "#s=1." + Buffer.from([0xff, 0xfe]).toString("base64url")]) {
    assert.deepEqual(S.decodeLink(hash, []), { error: "damaged" }, hash.slice(0, 60));
  }
  assert.deepEqual(S.decodeLink("#s=1." + "A".repeat(S.MAX_LINK_LENGTH), []), { error: "too_long" });
  assert.deepEqual(S.decodeLink(withPayload({ f: {} }, 2), []), { error: "version" });
  assert.deepEqual(S.decodeLink(S.encodeLink({}, definition({ synonyms: [["ptap", "x1"]] })).hash, REPO_SYNONYMS), { error: "synonyms" });
  assert.equal(S.decodeLink("#results", []), null);
  assert.equal(S.decodeLink("", []), null);
  assert.deepEqual(S.encodeLink({ text: "a".repeat(1001) }, null), { error: "too_long" });
  assert.deepEqual(S.encodeLink({}, definition({ include: Array.from({ length: 50 }, (_, i) => "𒀀".repeat(48) + i) })), { error: "too_long" });
});

test("link: unknown keys and prototype names are dropped", () => {
  const link = S.decodeLink(withPayload('{"f":{"text":"a","__proto__":{"x":1},"other":2},"q":{"name":"n","include":["a"],"id":"roads","evil":1}}'), []);
  assert.deepEqual(link.filters, { text: "a" });
  assert.deepEqual(Object.keys(link.definition).sort(), Object.keys(definition()).sort());
});
