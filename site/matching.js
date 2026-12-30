/*
 * Reglas de coincidencia (SPEC sección 4) y texto libre (SPEC sección 6).
 *
 * Es el espejo de src/secop/matching.py. Las dos versiones se prueban con
 * tests/fixtures/matching_cases.json y tests/fixtures/free_text_cases.json.
 * Una "letra de palabra" es [0-9a-z] después de normalizar, igual en Python.
 *
 * Este archivo no contiene términos de ningún tema: las búsquedas y los
 * sinónimos llegan desde data/config.json.
 *
 * Funciona en el navegador (window.SecopMatching) y en Node (module.exports).
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.SecopMatching = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const WORD = "0-9a-z";
  const WORD_CHAR = new RegExp("[" + WORD + "]");
  const PREFIX_WILDCARD = "*";
  const UNSPSC_VERSION_PREFIX = "V1.";
  // Reemplaza cada tramo tapado: no es letra, número ni espacio.
  const MASK_SEPARATOR = "\u0000";
  // Los mismos espacios que str.split() de Python.
  const WHITESPACE = /[\t\n\v\f\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/;
  const COMBINING_MARKS = /\p{M}/gu;

  function synonymLabel(term, source) {
    return term + " (sinónimo de " + source + ")";
  }

  /** Minúsculas, sin tildes, espacios colapsados. */
  function normalizeText(text) {
    if (!text) return "";
    const withoutMarks = String(text).normalize("NFKD").replace(COMBINING_MARKS, "");
    return withoutMarks.toLowerCase().split(WHITESPACE).filter(Boolean).join(" ");
  }

  function stripUnspscPrefix(code) {
    const trimmed = String(code).trim();
    return trimmed.toUpperCase().startsWith(UNSPSC_VERSION_PREFIX)
      ? trimmed.slice(UNSPSC_VERSION_PREFIX.length)
      : trimmed;
  }

  function escapeRegExp(text) {
    return text.replace(/[.*+?^${}()|[\]\\\/-]/g, "\\$&");
  }

  /** Cuerpo normalizado de un término y si termina en `*`. */
  function splitTerm(term) {
    const normalized = normalizeText(term);
    const isPrefix = normalized.endsWith(PREFIX_WILDCARD);
    const body = normalized.replace(/\*+$/, "").trim();
    if (!body) throw new Error("Search term is empty after normalization: " + JSON.stringify(term));
    return { body: body, isPrefix: isPrefix };
  }

  function termSource(term, consumeWord) {
    const parts = splitTerm(term);
    let source = "(?<![" + WORD + "])" + escapeRegExp(parts.body);
    if (!parts.isPrefix) source += "(?![" + WORD + "])";
    else if (consumeWord) source += "[" + WORD + "]*";
    return source;
  }

  /** Expresión de un término sobre texto normalizado (sección 4). */
  function compileTerm(term, consumeWord) {
    return new RegExp(termSource(term, Boolean(consumeWord)));
  }

  /** Versión con lookahead, para ver coincidencias que se solapan. */
  function overlapping(term) {
    return new RegExp("(?=(" + termSource(term, true) + "))", "g");
  }

  function findSpans(pattern, text) {
    const spans = [];
    pattern.lastIndex = 0;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      const start = match.index;
      const end = start + match[1].length;
      if (end > start) spans.push([start, end]);
      pattern.lastIndex = match.index + 1;
    }
    return spans;
  }

  function mergeSpans(spans) {
    const sorted = spans.slice().sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    const merged = [];
    for (const span of sorted) {
      const last = merged[merged.length - 1];
      if (last && span[0] <= last[1]) last[1] = Math.max(last[1], span[1]);
      else merged.push([span[0], span[1]]);
    }
    return merged;
  }

  /** Ubica todas las frases sobre el texto original y tapa los tramos unidos. */
  function maskText(text, patterns) {
    const spans = [];
    for (const pattern of patterns) spans.push.apply(spans, findSpans(pattern, text));
    const merged = mergeSpans(spans);
    if (!merged.length) return text;
    let result = "";
    let position = 0;
    for (const span of merged) {
      result += text.slice(position, span[0]) + MASK_SEPARATOR;
      position = span[1];
    }
    return result + text.slice(position);
  }

  /** Un término pertenece a un grupo si es igual a un miembro o lo cubre un miembro con `*`. */
  function termInGroup(term, group) {
    const body = splitTerm(term).body;
    return group.some(function (member) {
      const parts = splitTerm(member);
      return body === parts.body || (parts.isPrefix && body.startsWith(parts.body));
    });
  }

  function groupsOf(term, groups) {
    const owners = [];
    groups.forEach(function (group, index) {
      if (termInGroup(term, group)) owners.push(index);
    });
    return owners;
  }

  /** Error si un miembro o uno de `terms` pertenece a dos grupos. */
  function validateSynonymGroups(groups, terms) {
    const candidates = [];
    for (const group of groups) for (const member of group) candidates.push(member);
    for (const term of terms || []) candidates.push(term);
    const seen = new Set();
    for (const term of candidates) {
      if (seen.has(term)) continue;
      seen.add(term);
      const owners = groupsOf(term, groups);
      if (owners.length > 1) {
        throw new Error("Term " + JSON.stringify(term) + " belongs to more than one synonym group");
      }
    }
  }

  function termKey(term) {
    const parts = splitTerm(term);
    return parts.body + (parts.isPrefix ? "*" : "");
  }

  /** Miembros que agregan los grupos a `include`, una sola vez: [[miembro, término], ...]. */
  function expandSynonyms(include, groups) {
    const seen = new Set(include.map(termKey));
    const added = [];
    for (const term of include) {
      for (const group of groups) {
        if (!termInGroup(term, group)) continue;
        for (const member of group) {
          const key = termKey(member);
          if (!seen.has(key)) {
            seen.add(key);
            added.push([member, term]);
          }
        }
      }
    }
    return added;
  }

  /**
   * Arma una búsqueda como en searches.yml / config.json.
   * raw: {id, name, include, exclude, ignore_phrases, unspsc_prefixes, use_synonyms}
   */
  function makeSearch(raw, synonyms) {
    const include = (raw.include || []).slice();
    const exclude = (raw.exclude || []).slice();
    const ignorePhrases = (raw.ignore_phrases || []).slice();
    const unspscPrefixes = (raw.unspsc_prefixes || []).map(function (p) { return stripUnspscPrefix(String(p)); });
    const useSynonyms = raw.use_synonyms === undefined ? true : raw.use_synonyms;
    if (typeof useSynonyms !== "boolean") throw new Error("Search " + raw.id + ": 'use_synonyms' must be true or false.");
    if (!raw.id) throw new Error("Every search needs an 'id'.");
    if (!include.length && !unspscPrefixes.length) {
      throw new Error("Search " + JSON.stringify(raw.id) + " needs 'include' or 'unspsc_prefixes'.");
    }
    let synonymTerms = [];
    if (useSynonyms && synonyms && synonyms.length) {
      validateSynonymGroups(synonyms, include);
      synonymTerms = expandSynonyms(include, synonyms);
    }
    const bySource = new Map();
    for (const pair of synonymTerms) {
      if (!bySource.has(pair[1])) bySource.set(pair[1], []);
      bySource.get(pair[1]).push(pair);
    }
    const ordered = [];
    for (const term of include) {
      ordered.push({ term: term, source: null });
      for (const pair of bySource.get(term) || []) ordered.push({ term: pair[0], source: pair[1] });
      bySource.delete(term);
    }
    for (const pairs of bySource.values()) {
      for (const pair of pairs) ordered.push({ term: pair[0], source: pair[1] });
    }
    return {
      id: String(raw.id),
      name: String(raw.name || raw.id),
      include: include,
      exclude: exclude,
      ignorePhrases: ignorePhrases,
      unspscPrefixes: unspscPrefixes,
      useSynonyms: useSynonyms,
      synonymTerms: synonymTerms,
      terms: ordered.map(function (t) { return { term: t.term, source: t.source, pattern: compileTerm(t.term) }; }),
      excludePatterns: exclude.map(function (t) { return compileTerm(t); }),
      ignorePatterns: ignorePhrases.map(function (p) { return { plain: compileTerm(p, true), spans: overlapping(p) }; }),
    };
  }

  function termLabel(term) {
    return term.source === null ? term.term : synonymLabel(term.term, term.source);
  }

  function isExcluded(search, texts) {
    return search.excludePatterns.some(function (pattern) {
      return texts.some(function (text) { return pattern.test(text); });
    });
  }

  function maskIgnored(search, texts) {
    if (!search.ignorePatterns.length) return texts;
    return texts.map(function (text) {
      const present = search.ignorePatterns
        .filter(function (p) { return p.plain.test(text); })
        .map(function (p) { return p.spans; });
      return present.length ? maskText(text, present) : text;
    });
  }

  function matchedTerms(search, texts) {
    return search.terms.filter(function (term) {
      return texts.some(function (text) { return term.pattern.test(text); });
    });
  }

  /**
   * Aplica una búsqueda a un proceso. `texts`: título y descripción ya
   * normalizados. Devuelve null o {search_id, labels}.
   * Tapa primero y busca después, siempre (SPEC sección 4).
   */
  function matchSearch(search, texts, unspscCodes) {
    if (isExcluded(search, texts)) return null;
    const found = matchedTerms(search, maskIgnored(search, texts));
    const prefixes = search.unspscPrefixes.filter(function (prefix) {
      return unspscCodes.some(function (code) { return code.startsWith(prefix); });
    });
    if (!found.length && !prefixes.length) return null;
    return { search_id: search.id, labels: found.map(termLabel).concat(prefixes) };
  }

  function matchProcess(searches, title, description, unspscCodes) {
    const texts = [normalizeText(title), normalizeText(description)];
    const codes = (unspscCodes || []).map(stripUnspscPrefix);
    const matches = [];
    for (const search of searches) {
      const result = matchSearch(search, texts, codes);
      if (result) matches.push(result);
    }
    return matches;
  }

  // --- Texto libre (SPEC sección 6) ------------------------------------------

  const QUOTES = /["“”«»]/;

  function hasWordCharacter(text) {
    return WORD_CHAR.test(text);
  }

  /**
   * Divide el texto libre en palabras y frases.
   * - Lo que va entre comillas es una frase exacta (palabras completas).
   * - Cada palabra suelta vale como prefijo de palabra.
   * - Si el texto completo, sin comillas, pertenece a un grupo de sinónimos,
   *   se trata como una sola frase.
   * Devuelve [{text, term, isPhrase}], sin repetir.
   */
  function splitFreeText(text, synonyms) {
    const raw = String(text || "");
    const tokens = [];
    const add = function (piece, isPhrase) {
      const normalized = normalizeText(piece).replace(/\*+$/, "").trim();
      if (!normalized || !hasWordCharacter(normalized)) return;
      const explicitPrefix = /\*\s*$/.test(piece);
      const term = isPhrase && !explicitPrefix ? normalized : normalized + "*";
      if (!tokens.some(function (t) { return t.term === term; })) {
        tokens.push({ text: normalized, term: term, isPhrase: isPhrase });
      }
    };
    if (!QUOTES.test(raw)) {
      const whole = normalizeText(raw).replace(/\*+$/, "").trim();
      if (whole.includes(" ") && hasWordCharacter(whole) && (synonyms || []).some(function (g) { return termInGroup(whole, g); })) {
        add(whole, true);
        return tokens;
      }
    }
    const parts = raw.split(QUOTES);
    parts.forEach(function (part, index) {
      if (index % 2 === 1) add(part, true);
      else part.split(WHITESPACE).forEach(function (word) { add(word, false); });
    });
    return tokens;
  }

  /**
   * Prepara una consulta de texto libre.
   * Devuelve {tokens: [{text, isPhrase, alternatives: [{term, pattern}], added: [miembros]}]}.
   */
  function parseFreeText(text, synonyms, useSynonyms) {
    const groups = useSynonyms === false ? [] : synonyms || [];
    const tokens = splitFreeText(text, groups).map(function (token) {
      const own = splitTerm(token.term);
      const alternatives = [{ term: token.term, pattern: compileTerm(token.term) }];
      const added = [];
      const seen = new Set([termKey(token.term)]);
      for (const index of groupsOf(token.term, groups)) {
        for (const member of groups[index]) {
          const key = termKey(member);
          if (seen.has(key)) continue;
          seen.add(key);
          alternatives.push({ term: member, pattern: compileTerm(member) });
          if (splitTerm(member).body !== own.body) added.push(member);
        }
      }
      return { text: token.text, isPhrase: token.isPhrase, alternatives: alternatives, added: added };
    });
    return { tokens: tokens };
  }

  /** Cada palabra o frase debe aparecer, en cualquier campo; `fields` ya normalizados. */
  function matchFreeText(query, fields) {
    return query.tokens.every(function (token) {
      return token.alternatives.some(function (alt) {
        return fields.some(function (field) { return alt.pattern.test(field); });
      });
    });
  }

  // --- Excluir palabras (SPEC sección 6) -------------------------------------

  /**
   * Partes por excluir, separadas por comas: cada una es una palabra o una
   * frase completa, y su última palabra vale como prefijo. Lo que va entre
   * comillas es una frase exacta y sus comas no separan. Sin sinónimos, para
   * ocultar solo lo que el usuario escribió.
   * Devuelve {tokens: [{text, isPhrase, pattern}]}; isPhrase: iba entre comillas.
   */
  function parseExcludeText(text) {
    const tokens = [];
    const terms = new Set();
    const add = function (piece, isPhrase) {
      const body = normalizeText(piece).replace(/\*+$/, "").trim();
      if (!hasWordCharacter(body)) return;
      const term = isPhrase && !/\*\s*$/.test(piece) ? body : body + PREFIX_WILDCARD;
      if (terms.has(term)) return;
      terms.add(term);
      tokens.push({ text: body, isPhrase: isPhrase, pattern: compileTerm(term) });
    };
    String(text || "").split(QUOTES).forEach(function (part, index) {
      if (index % 2 === 1) add(part, true);
      else part.split(",").forEach(function (piece) { add(piece, false); });
    });
    return { tokens: tokens };
  }

  /** true si aparece alguna palabra o frase; `texts`: título y descripción normalizados. */
  function matchExclude(query, texts) {
    return query.tokens.some(function (token) {
      return texts.some(function (text) { return token.pattern.test(text); });
    });
  }

  // --- Nombres de archivo (SPEC sección 5, document_priority) ---------------

  /** Nombre normalizado, con "_", "-" y "." como espacios. */
  function normalizeFileName(name) {
    return normalizeText(String(name || "").replace(/[_\-.]+/g, " "));
  }

  /** Expresiones de document_priority, con las reglas de palabra de la sección 4. */
  function compilePriority(phrases) {
    return (phrases || []).map(function (phrase) { return compileTerm(phrase); });
  }

  /** Posición de la primera frase que aparece en el nombre, o -1. */
  function documentRank(name, patterns) {
    const normalized = normalizeFileName(name);
    for (let index = 0; index < patterns.length; index++) {
      if (patterns[index].test(normalized)) return index;
    }
    return -1;
  }

  return {
    MASK_SEPARATOR: MASK_SEPARATOR,
    normalizeFileName: normalizeFileName,
    compilePriority: compilePriority,
    documentRank: documentRank,
    normalizeText: normalizeText,
    stripUnspscPrefix: stripUnspscPrefix,
    splitTerm: splitTerm,
    compileTerm: compileTerm,
    overlapping: overlapping,
    maskText: maskText,
    termInGroup: termInGroup,
    validateSynonymGroups: validateSynonymGroups,
    expandSynonyms: expandSynonyms,
    makeSearch: makeSearch,
    termLabel: termLabel,
    matchSearch: matchSearch,
    matchProcess: matchProcess,
    splitFreeText: splitFreeText,
    parseFreeText: parseFreeText,
    matchFreeText: matchFreeText,
    parseExcludeText: parseExcludeText,
    matchExclude: matchExclude,
  };
});
