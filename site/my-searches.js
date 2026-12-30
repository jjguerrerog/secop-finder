/*
 * Mis búsquedas y enlaces de "Compartir" (SPEC sección 6).
 *
 * Lógica sin acceso al DOM: listas del formulario, validación, guardado en el
 * navegador, exportación a YAML y enlaces. La coincidencia es la de
 * matching.js; aquí no se repite. No contiene términos de ningún tema.
 *
 * Funciona en el navegador (window.SecopMySearches) y en Node (module.exports).
 */
(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./matching.js"));
  } else {
    root.SecopMySearches = factory(root.SecopMatching);
  }
})(typeof self !== "undefined" ? self : this, function (M) {
  "use strict";

  const STORAGE_KEY = "secop-finder.my-searches";
  // Copia de lo que no se pudo leer, para no perderlo al volver a guardar.
  const BACKUP_KEY = STORAGE_KEY + ".backup";
  const STORAGE_VERSION = 1;
  const LINK_PREFIX = "#s=";
  const LINK_VERSION = 1;
  const MAX_LINK_LENGTH = 12000;
  // Límites de SPEC sección 6 para un enlace. El formulario usa los mismos,
  // así todo lo que se guarda se puede compartir.
  const MAX_WORDS = 50;
  const MAX_WORD_LENGTH = 100;
  const MAX_NAME_LENGTH = 100;
  const MAX_TEXT_LENGTH = 1000;
  const ID_PREFIX = "my-";
  const LIST_FIELDS = ["include", "exclude", "ignore_phrases"];
  const FIELD_LABELS = {
    include: "Palabras por incluir",
    exclude: "Palabras por excluir",
    ignore_phrases: "Frases por ignorar",
    synonyms: "Sinónimos propios",
  };
  const OPENING_QUOTES = { '"': '"', "“": "”", "«": "»" };
  const CONTROL_CHARACTERS = /[\u0000-\u001f\u007f-\u009f\u2028\u2029\ufeff]+/g;
  const LONE_SURROGATES = /[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/g;
  const ISO_DATE = /^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;

  function cleanText(value) {
    return String(value).replace(LONE_SURROGATES, "").replace(CONTROL_CHARACTERS, " ").trim();
  }

  function isObject(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  /** Clave para comparar términos: normalizado y con su `*`; "" si no tiene letras ni números. */
  function termKey(term) {
    let parts;
    try {
      parts = M.splitTerm(term);
    } catch (error) {
      return "";
    }
    return /[0-9a-z]/.test(parts.body) ? parts.body + (parts.isPrefix ? "*" : "") : "";
  }

  function nameKey(name) {
    return M.normalizeText(name);
  }

  // --- Listas del formulario ------------------------------------------------

  /**
   * Divide una lista separada por comas. Una parte entre comillas puede tener
   * comas; dentro de ella, dos comillas seguidas valen por una. Sin repetir.
   */
  function splitList(text) {
    const raw = String(text || "").replace(/[\r\n]+/g, ",");
    const parts = [];
    let position = 0;
    while (position < raw.length) {
      const rest = raw.slice(position);
      const lead = rest.length - rest.trimStart().length;
      const close = OPENING_QUOTES[rest[lead]];
      let quoted = null;
      if (close) {
        const pattern = new RegExp("^((?:[^" + close + "]|" + close + close + ")*)" + close + "\\s*(?:,|$)");
        quoted = pattern.exec(rest.slice(lead + 1));
      }
      if (quoted) {
        parts.push(quoted[1].split(close + close).join(close));
        position += lead + 1 + quoted[0].length;
      } else {
        const comma = rest.indexOf(",");
        parts.push(comma < 0 ? rest : rest.slice(0, comma));
        position += comma < 0 ? rest.length : comma + 1;
      }
    }
    return uniqueTerms(parts);
  }

  function uniqueTerms(values) {
    const seen = new Set();
    const result = [];
    for (const value of values) {
      const term = cleanText(value);
      if (!term) continue;
      const key = termKey(term) || term;
      if (seen.has(key)) continue;
      seen.add(key);
      result.push(term);
    }
    return result;
  }

  /** Lo contrario de splitList, para editar. */
  function joinList(terms) {
    return (terms || []).map(function (term) {
      return term.includes(",") || OPENING_QUOTES[term[0]] ? '"' + term.replace(/"/g, '""') + '"' : term;
    }).join(", ");
  }

  /** Un grupo de sinónimos por renglón. */
  function splitGroups(text) {
    return String(text || "").split(/[\r\n]+/).map(splitList).filter(function (group) { return group.length; });
  }

  function joinGroups(groups) {
    return (groups || []).map(joinList).join("\n");
  }

  // --- Validación -----------------------------------------------------------

  /** Términos que pertenecen a dos o más grupos: [{term, groups: [[...], ...]}]. */
  function synonymConflicts(groups, terms) {
    const conflicts = [];
    const seen = new Set();
    for (const term of groups.flat().concat(terms || [])) {
      const key = M.splitTerm(term).body;
      if (seen.has(key)) continue;
      seen.add(key);
      const owners = groups.filter(function (group) { return M.termInGroup(term, group); });
      if (owners.length > 1) conflicts.push({ term: term, groups: owners });
    }
    return conflicts;
  }

  function listProblem(values, field) {
    const label = FIELD_LABELS[field];
    if (!Array.isArray(values) || values.some(function (v) { return typeof v !== "string"; })) {
      return label + ": debe ser una lista de textos.";
    }
    for (const value of values) {
      if (value.length > MAX_WORD_LENGTH) {
        return label + ": «" + value.slice(0, 30) + "…» tiene más de " + MAX_WORD_LENGTH + " caracteres.";
      }
      if (!termKey(value)) return label + ": «" + value + "» no tiene letras ni números.";
      if (value.replace(/\*+$/, "").includes("*")) return label + ": en «" + value + "» el * solo vale al final.";
    }
    return null;
  }

  /**
   * Revisa una definición que viene del formulario, del navegador o de un
   * enlace. Devuelve {definition, errors: [{field, message}]}; con errores,
   * definition es null. `repoSynonyms`: los grupos de searches.yml.
   */
  function validateDefinition(raw, repoSynonyms) {
    const errors = [];
    const fail = function (field, message) { errors.push({ field: field, message: message }); };
    if (!isObject(raw)) {
      fail("name", "La búsqueda no tiene el formato esperado.");
      return { definition: null, errors: errors };
    }
    const definition = { name: "" };
    if (typeof raw.name !== "string" || !cleanText(raw.name)) fail("name", "Escriba un nombre.");
    else definition.name = cleanText(raw.name);
    if (definition.name.length > MAX_NAME_LENGTH) fail("name", "El nombre tiene más de " + MAX_NAME_LENGTH + " caracteres.");

    for (const field of LIST_FIELDS) {
      const values = raw[field] === undefined ? [] : raw[field];
      const problem = listProblem(values, field);
      if (problem) fail(field, problem);
      definition[field] = problem ? [] : uniqueTerms(values);
    }
    const groups = raw.synonyms === undefined ? [] : raw.synonyms;
    let groupProblem = Array.isArray(groups) ? null : FIELD_LABELS.synonyms + ": debe ser una lista de grupos.";
    definition.synonyms = [];
    for (const group of Array.isArray(groups) ? groups : []) {
      groupProblem = groupProblem || listProblem(group, "synonyms");
      if (groupProblem) break;
      const terms = uniqueTerms(group);
      if (terms.length < 2) groupProblem = FIELD_LABELS.synonyms + ": cada renglón necesita dos o más palabras equivalentes, separadas por comas.";
      definition.synonyms.push(terms);
    }
    if (groupProblem) fail("synonyms", groupProblem);

    // Los códigos UNSPSC solo llegan al copiar una búsqueda guardada que los tenga.
    const prefixes = raw.unspsc_prefixes === undefined ? [] : raw.unspsc_prefixes;
    if (!Array.isArray(prefixes) || prefixes.some(function (p) { return typeof p !== "string" || !/^\d{2,10}$/.test(p); })) {
      fail("include", "Los códigos UNSPSC no son válidos.");
      definition.unspsc_prefixes = [];
    } else {
      definition.unspsc_prefixes = prefixes.slice();
    }
    if (raw.use_synonyms !== undefined && typeof raw.use_synonyms !== "boolean") fail("synonyms", "«Usar sinónimos» debe ser sí o no.");
    definition.use_synonyms = raw.use_synonyms !== false;

    if (!errors.length && !definition.include.length && !definition.unspsc_prefixes.length) {
      fail("include", "Escriba al menos una palabra por incluir.");
    }
    const words = LIST_FIELDS.reduce(function (total, field) { return total + definition[field].length; },
      definition.synonyms.flat().length + definition.unspsc_prefixes.length);
    if (words > MAX_WORDS) {
      fail("include", "La búsqueda tiene " + words + " palabras o frases en total; el máximo es " + MAX_WORDS + ".");
    }
    if (!errors.length) {
      const all = (repoSynonyms || []).concat(definition.synonyms);
      const conflicts = synonymConflicts(all, definition.use_synonyms ? definition.include : []);
      if (conflicts.length) {
        fail("synonyms", conflicts.map(function (c) {
          return "«" + c.term + "» queda en dos grupos de sinónimos: " +
            c.groups.map(function (g) { return "(" + g.join(", ") + ")"; }).join(" y ") + ".";
        }).join(" ") + " Quítela de uno de los grupos.");
      }
    }
    return { definition: errors.length ? null : definition, errors: errors };
  }

  /** Lista para matchSearch, con los sinónimos del repositorio y los propios. */
  function compile(definition, repoSynonyms, id) {
    return M.makeSearch(Object.assign({}, definition, { id: id }), (repoSynonyms || []).concat(definition.synonyms));
  }

  /** Copia editable de una búsqueda guardada (config.json) o propia. */
  function copyOf(search, takenNames) {
    return {
      name: uniqueName(search.name, takenNames),
      include: (search.include || []).slice(),
      exclude: (search.exclude || []).slice(),
      ignore_phrases: (search.ignore_phrases || []).slice(),
      synonyms: (search.synonyms || []).map(function (g) { return g.slice(); }),
      unspsc_prefixes: (search.unspsc_prefixes || []).slice(),
      use_synonyms: search.use_synonyms !== false,
    };
  }

  /** "X", o "X (2)", "X (3)"… si ya existe; sin distinguir tildes ni mayúsculas. */
  function uniqueName(name, takenNames) {
    const taken = new Set((takenNames || []).map(nameKey));
    if (!taken.has(nameKey(name))) return name;
    const base = name.replace(/ \(\d+\)$/, "");
    for (let number = 2; ; number++) {
      const suffix = " (" + number + ")";
      const candidate = Array.from(base).slice(0, MAX_NAME_LENGTH - suffix.length).join("").slice(0, MAX_NAME_LENGTH - suffix.length) + suffix;
      if (!taken.has(nameKey(candidate))) return candidate;
    }
  }

  function newId() {
    const bytes = new Uint8Array(8);
    globalThis.crypto.getRandomValues(bytes);
    return ID_PREFIX + Array.from(bytes, function (b) { return b.toString(16).padStart(2, "0"); }).join("");
  }

  // --- Guardado en el navegador ---------------------------------------------

  /**
   * Búsquedas propias en `storage` (localStorage o null). Si no se puede leer
   * o escribir, quedan en memoria y `problem` dice por qué:
   * "blocked", "full", "damaged" o "newer" (guardadas por una versión posterior).
   */
  function createStore(storage, repoSynonyms) {
    let searches = [];
    let problem = null;
    let memoryOnly = false;

    function parse(text) {
      const data = JSON.parse(text);
      if (!isObject(data) || !Number.isInteger(data.version) || !Array.isArray(data.searches)) throw new Error("format");
      if (data.version > STORAGE_VERSION) return { newer: true, searches: [], damaged: 0 };
      const valid = [];
      const ids = new Set();
      for (const item of data.searches) {
        // Los grupos del repositorio cambian: un choque nuevo no borra la búsqueda.
        const definition = validateDefinition(item, []).definition;
        if (!definition || typeof item.id !== "string" || !item.id.startsWith(ID_PREFIX) || ids.has(item.id)) continue;
        ids.add(item.id);
        valid.push(Object.assign({ id: item.id }, definition));
      }
      return { newer: false, searches: valid, damaged: data.searches.length - valid.length };
    }

    function read() {
      if (memoryOnly) return;
      let text;
      try {
        if (!storage) throw new Error("no storage");
        text = storage.getItem(STORAGE_KEY);
      } catch (error) {
        memoryOnly = true;
        problem = "blocked";
        return;
      }
      if (text === null) {
        searches = [];
        return;
      }
      let result;
      try {
        result = parse(text);
      } catch (error) {
        result = { newer: false, searches: [], damaged: 1 };
      }
      searches = result.searches;
      if (result.newer) {
        // No se escribe encima de un formato que esta versión no conoce.
        memoryOnly = true;
        problem = "newer";
      } else if (result.damaged) {
        problem = "damaged";
        try {
          storage.setItem(BACKUP_KEY, text);
        } catch (error) {
          memoryOnly = true;
        }
      }
    }

    /** Aplica un cambio sobre lo último guardado, por si otra pestaña escribió. */
    function change(apply) {
      read();
      searches = apply(searches.slice());
      if (memoryOnly) return false;
      try {
        storage.setItem(STORAGE_KEY, JSON.stringify({ version: STORAGE_VERSION, searches: searches }));
        if (problem === "full") problem = null;
        return true;
      } catch (error) {
        memoryOnly = true;
        problem = error && (error.name === "QuotaExceededError" || error.name === "NS_ERROR_DOM_QUOTA_REACHED") ? "full" : "blocked";
        return false;
      }
    }

    read();
    return {
      get problem() { return problem; },
      get persistent() { return !memoryOnly; },
      list: function () { return searches.slice(); },
      get: function (id) { return searches.find(function (s) { return s.id === id; }) || null; },
      reload: read,
      /** Crea (sin id) o reemplaza. Devuelve {id, saved}; saved: quedó en el navegador. */
      save: function (definition, id) {
        const target = id || newId();
        const item = Object.assign({ id: target }, definition);
        const saved = change(function (list) {
          const index = list.findIndex(function (s) { return s.id === target; });
          if (index < 0) list.push(item);
          else list[index] = item;
          return list;
        });
        return { id: target, saved: saved };
      },
      remove: function (id) {
        return change(function (list) { return list.filter(function (s) { return s.id !== id; }); });
      },
    };
  }

  // --- YAML -----------------------------------------------------------------

  /** Texto entre comillas dobles: el JSON de un texto también es YAML. */
  function yamlText(value) {
    return JSON.stringify(cleanText(value));
  }

  function yamlList(values) {
    return "[" + values.map(yamlText).join(", ") + "]";
  }

  /** Id corto en minúsculas, a partir del nombre, que no choque con los del repositorio. */
  function yamlId(name, takenIds) {
    const base = M.normalizeText(name).replace(/[^0-9a-z]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40) || "search";
    let id = /^\d/.test(base) ? "s_" + base : base;
    for (let number = 2; (takenIds || []).includes(id); number++) id = base + "_" + number;
    return id;
  }

  /**
   * Archivo YAML completo, que carga con load_config, con la búsqueda y los
   * sinónimos que usa. Para agregarla a searches.yml se pegan solo sus bloques.
   */
  function toYaml(definition, config) {
    const lines = [
      "# Búsqueda exportada del buscador del SECOP II.",
      "# Para agregarla a config/searches.yml, pegue el bloque de «searches» al final",
      "# de ese archivo" + (definition.synonyms.length ? " y los grupos marcados como propios en su lista «synonyms»." : "."),
      "defaults:",
      "  published_since: " + yamlText(config.published_since),
      "  excluded_modalities: " + yamlList(config.excluded_modalities || []),
      "",
    ];
    const repoSynonyms = config.synonyms || [];
    if (repoSynonyms.length || definition.synonyms.length) lines.push("synonyms:");
    for (const group of repoSynonyms) lines.push("  - " + yamlList(group));
    if (definition.synonyms.length) lines.push("  # Propios de esta búsqueda:");
    for (const group of definition.synonyms) lines.push("  - " + yamlList(group));
    lines.push(
      "",
      "searches:",
      "  - id: " + yamlText(yamlId(definition.name, (config.searches || []).map(function (s) { return s.id; }))),
      "    name: " + yamlText(definition.name),
      "    include: " + yamlList(definition.include),
      "    ignore_phrases: " + yamlList(definition.ignore_phrases),
      "    exclude: " + yamlList(definition.exclude),
      "    unspsc_prefixes: " + yamlList(definition.unspsc_prefixes)
    );
    if (!definition.use_synonyms) lines.push("    use_synonyms: false");
    return lines.join("\n") + "\n";
  }

  // --- Compartir ------------------------------------------------------------

  function toBase64Url(text) {
    let binary = "";
    for (const byte of new TextEncoder().encode(text)) binary += String.fromCharCode(byte);
    return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function fromBase64Url(text) {
    if (!/^[A-Za-z0-9_-]+$/.test(text)) throw new Error("base64");
    const binary = atob(text.replace(/-/g, "+").replace(/_/g, "/"));
    return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(binary, function (c) { return c.charCodeAt(0); }));
  }

  const TEXT_FILTERS = ["text", "exclude", "savedSearch", "department", "modality", "linkType"];
  const DATE_FILTERS = ["deadlineFrom", "deadlineTo", "publishedFrom", "publishedTo"];
  const NUMBER_FILTERS = ["priceMin", "priceMax"];
  const LIST_FILTERS = ["deadlineStatus", "recordType"];

  /** Solo los filtros conocidos y con el tipo correcto; null si alguno no lo es. */
  function cleanFilters(raw) {
    if (!isObject(raw)) return null;
    const filters = {};
    for (const key of TEXT_FILTERS) {
      if (raw[key] === undefined) continue;
      if (typeof raw[key] !== "string" || raw[key].length > MAX_TEXT_LENGTH) return null;
      const text = cleanText(raw[key]);
      if (text) filters[key] = text;
    }
    for (const key of DATE_FILTERS) {
      if (raw[key] === undefined || raw[key] === "") continue;
      if (typeof raw[key] !== "string" || !ISO_DATE.test(raw[key])) return null;
      filters[key] = raw[key];
    }
    for (const key of NUMBER_FILTERS) {
      if (raw[key] === undefined || raw[key] === null) continue;
      if (typeof raw[key] !== "number" || !isFinite(raw[key]) || raw[key] < 0) return null;
      filters[key] = raw[key];
    }
    for (const key of LIST_FILTERS) {
      if (raw[key] === undefined) continue;
      if (!Array.isArray(raw[key]) || raw[key].length > 10 ||
          raw[key].some(function (v) { return typeof v !== "string" || !/^[a-z_]{1,40}$/.test(v); })) return null;
      filters[key] = raw[key].slice();
    }
    if (raw.useSynonyms !== undefined) {
      if (typeof raw.useSynonyms !== "boolean") return null;
      if (!raw.useSynonyms) filters.useSynonyms = false;
    }
    return filters;
  }

  /**
   * Parte del enlace que va después de la dirección, con su "#".
   * Devuelve {hash} o {error: "too_long"}.
   */
  function encodeLink(filters, definition) {
    const clean = cleanFilters(filters);
    if (!clean) return { error: "too_long" };
    const payload = { f: clean };
    if (definition) {
      delete clean.savedSearch;
      payload.q = {
        name: definition.name,
        include: definition.include,
        exclude: definition.exclude,
        ignore_phrases: definition.ignore_phrases,
        synonyms: definition.synonyms,
        unspsc_prefixes: definition.unspsc_prefixes,
        use_synonyms: definition.use_synonyms,
      };
    }
    const hash = LINK_PREFIX + LINK_VERSION + "." + toBase64Url(JSON.stringify(payload));
    return hash.length > MAX_LINK_LENGTH ? { error: "too_long" } : { hash: hash };
  }

  /**
   * Lee el "#…" de la dirección. null si no es un enlace de "Compartir".
   * Devuelve {filters, definition} o {error: "damaged" | "too_long" | "version" | "synonyms"}.
   */
  function decodeLink(hash, repoSynonyms) {
    const text = String(hash || "");
    if (!text.startsWith(LINK_PREFIX)) return null;
    if (text.length > MAX_LINK_LENGTH) return { error: "too_long" };
    const match = /^(\d{1,6})\.(.*)$/.exec(text.slice(LINK_PREFIX.length));
    if (!match) return { error: "damaged" };
    if (Number(match[1]) !== LINK_VERSION) return { error: "version" };
    let payload;
    try {
      payload = JSON.parse(fromBase64Url(match[2]));
    } catch (error) {
      return { error: "damaged" };
    }
    const filters = isObject(payload) ? cleanFilters(payload.f) : null;
    if (!filters) return { error: "damaged" };
    if (payload.q === undefined) return { filters: filters, definition: null };
    delete filters.savedSearch;
    if (!validateDefinition(payload.q, []).definition) return { error: "damaged" };
    const definition = validateDefinition(payload.q, repoSynonyms).definition;
    return definition ? { filters: filters, definition: definition } : { error: "synonyms" };
  }

  return {
    STORAGE_KEY: STORAGE_KEY,
    BACKUP_KEY: BACKUP_KEY,
    STORAGE_VERSION: STORAGE_VERSION,
    MAX_LINK_LENGTH: MAX_LINK_LENGTH,
    splitList: splitList,
    joinList: joinList,
    splitGroups: splitGroups,
    joinGroups: joinGroups,
    synonymConflicts: synonymConflicts,
    validateDefinition: validateDefinition,
    compile: compile,
    copyOf: copyOf,
    uniqueName: uniqueName,
    nameKey: nameKey,
    createStore: createStore,
    toYaml: toYaml,
    cleanFilters: cleanFilters,
    encodeLink: encodeLink,
    decodeLink: decodeLink,
  };
});
