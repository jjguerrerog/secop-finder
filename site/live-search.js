/*
 * Buscar en todo el SECOP (SPEC sección 6): arma las consultas a la API de
 * datos.gov.co y limpia las filas con las reglas de la sección 5.
 *
 * Sin acceso al DOM. La limpieza es el espejo de src/secop/transform.py; las
 * dos versiones se prueban con tests/fixtures/live_cases.json. No contiene
 * términos ni modalidades: llegan de data/config.json y del usuario.
 *
 * Funciona en el navegador (window.SecopLive) y en Node (module.exports).
 */
(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./matching.js"), require("./excel.js"));
  } else {
    root.SecopLive = factory(root.SecopMatching, root.SecopExcel);
  }
})(typeof self !== "undefined" ? self : this, function (M, X) {
  "use strict";

  const RESOURCE_URL = "https://www.datos.gov.co/resource/p6dx-8zbt.json";
  const MAX_ROWS = 1000;
  // La API respondió con direcciones de 15.000 caracteres y rechazó (414) una
  // de más de 24.000 (medido el 2026-12-30).
  const MAX_URL_LENGTH = 12000;
  const MAX_PARTS = 4;
  // Periodos en que se divide la consulta, del más reciente al más antiguo.
  // Cada uno recorre menos filas, y al pasar de MAX_ROWS no hace falta seguir.
  const PERIOD_MONTHS = 3;
  const SHORT_PERIODS = 8;
  const LONG_PERIOD_MONTHS = 12;
  const TIMEOUT_MS = 90000;
  const RETRY_WAIT_MS = 3000;
  const PARALLEL_QUERIES = 3;
  // Las palabras más cortas de una frase no se envían: casi no filtran.
  const MIN_PHRASE_WORD = 4;
  const PUBLISHED_STATUS = "Publicado";
  const NO_MODALITY = "Sin modalidad informada";
  const COLOMBIA_OFFSET = "-05:00";
  const FILLER_VALUES = new Set(["no definido", "no defenido", "no adjudicado", "no aplica", "no especificado"]);
  // Las mismas columnas que SELECTED_COLUMNS en src/secop/client.py.
  const COLUMNS = [
    "id_del_portafolio", "id_del_proceso", "referencia_del_proceso", "entidad", "nit_entidad",
    "departamento_entidad", "ciudad_entidad", "nombre_del_procedimiento", "descripci_n_del_procedimiento",
    "modalidad_de_contratacion", "tipo_de_contrato", "fase", "estado_del_procedimiento", "precio_base",
    "fecha_de_publicacion_del", "fecha_de_ultima_publicaci", "fecha_de_recepcion_de",
    "codigo_principal_de_categoria", "categorias_adicionales", "nombre_del_proveedor",
    "valor_total_adjudicacion", "urlproceso",
  ];
  const TITLE_TEXT = "coalesce(nombre_del_procedimiento, '') || ' ' || coalesce(descripci_n_del_procedimiento, '')";
  const ALL_TEXT = TITLE_TEXT + " || ' ' || coalesce(entidad, '') || ' ' || coalesce(referencia_del_proceso, '')";

  // --- Consulta -------------------------------------------------------------

  /** Texto SoQL entre comillas simples; las de adentro se duplican. */
  function soqlString(value) {
    return "'" + String(value).replace(/'/g, "''") + "'";
  }

  /**
   * Formas de una palabra que se envían, en mayúsculas: sin tilde, una por
   * cada vocal con tilde, con "ñ" en lugar de cada "n" y con las dos cosas, y
   * con "ü" en "gue" y "gui". La coincidencia local decide después.
   */
  function wordVariants(word) {
    const plain = word.toUpperCase();
    const accents = { A: "Á", E: "É", I: "Í", O: "Ó", U: "Ú" };
    const replaceAt = function (text, index, letter) { return text.slice(0, index) + letter + text.slice(index + 1); };
    const withN = [plain];
    const variants = [];
    for (let i = 0; i < plain.length; i++) if (plain[i] === "N") withN.push(replaceAt(plain, i, "Ñ"));
    for (const form of withN) {
      variants.push(form);
      for (let i = 0; i < form.length; i++) if (accents[form[i]]) variants.push(replaceAt(form, i, accents[form[i]]));
    }
    for (let i = 1; i < plain.length - 1; i++) {
      if (plain[i] === "U" && plain[i - 1] === "G" && /[EI]/.test(plain[i + 1])) variants.push(replaceAt(plain, i, "Ü"));
    }
    return variants;
  }

  /**
   * Patrones cortos que cubren todas las formas de una palabra: "_" vale por
   * cualquier letra. Descartan casi todas las filas antes de comparar cada
   * forma, que es lo lento. Una palabra con pocas letras fijas usa sus formas.
   */
  function roughPatterns(word) {
    const pattern = word.toUpperCase().replace(/[AEIOUN]/g, "_");
    return pattern.replace(/_/g, "").length < 3 ? wordVariants(word) : [pattern];
  }

  /** Palabras de un término que se exigen en la consulta. */
  function requiredWords(term) {
    const words = Array.from(new Set(M.splitTerm(term).body.split(/[^0-9a-z]+/).filter(Boolean)));
    const long = words.filter(function (w) { return w.length >= MIN_PHRASE_WORD; });
    return long.length ? long : words;
  }

  /** Quita los términos cuya consulta ya queda cubierta por la de otro. */
  function dropCovered(lists) {
    const covers = function (a, b) {
      return a.every(function (word) { return b.some(function (other) { return other.includes(word); }); });
    };
    const kept = [];
    for (const words of lists) {
      if (kept.some(function (k) { return covers(k, words); })) continue;
      for (let i = kept.length - 1; i >= 0; i--) if (covers(words, kept[i])) kept.splice(i, 1);
      kept.push(words);
    }
    return kept;
  }

  /** Alternativas de una lista: cada una con su condición aproximada y la exacta. */
  function termAlternatives(terms, column) {
    const condition = function (words, forms) {
      return words.map(function (word) {
        return "(" + forms(word).map(function (v) { return column + " like " + soqlString("%" + v + "%"); }).join(" or ") + ")";
      }).join(" and ");
    };
    return dropCovered(terms.map(requiredWords)).map(function (words) {
      return { rough: condition(words, roughPatterns), exact: condition(words, wordVariants) };
    });
  }

  function groupsCondition(groups, kind) {
    return groups.map(function (g) {
      return "(" + g.any.map(function (c) { return "(" + c[kind] + ")"; }).join(" or ") + ")";
    }).join(" and ");
  }

  function buildUrl(groups, period, excludedModalities) {
    const conditions = ["fecha_de_publicacion_del >= " + soqlString(period.from + "T00:00:00")];
    if (period.before) conditions.push("fecha_de_publicacion_del < " + soqlString(period.before + "T00:00:00"));
    if (excludedModalities && excludedModalities.length) {
      conditions.push("modalidad_de_contratacion not in (" + excludedModalities.map(soqlString).join(", ") + ")");
    }
    const uses = function (column) { return groups.some(function (g) { return g.column === column; }); };
    const inner = "select " + COLUMNS.join(", ") +
      (uses("t") ? ", upper(" + TITLE_TEXT + ") as t" : "") +
      (uses("a") ? ", upper(" + ALL_TEXT + ") as a" : "") +
      " where " + conditions.join(" and ");
    const query = inner + " |> select * where " + groupsCondition(groups, "rough") +
      " |> select " + COLUMNS.join(", ") + " where " + groupsCondition(groups, "exact") +
      " order by fecha_de_publicacion_del desc, id_del_proceso desc limit " + (MAX_ROWS + 1);
    return RESOURCE_URL + "?" + new URLSearchParams({ $query: query }).toString();
  }

  /** Periodos [from, before) desde `since` hasta hoy; el más reciente no tiene final. */
  function periods(since, today) {
    const result = [];
    let before = null;
    const [year, month] = today.split("-").map(Number);
    let index = year * 12 + month - 1;
    for (;;) {
      index -= before === null ? PERIOD_MONTHS - 1 : result.length < SHORT_PERIODS ? PERIOD_MONTHS : LONG_PERIOD_MONTHS;
      const from = String(Math.floor(index / 12)).padStart(4, "0") + "-" + String(index % 12 + 1).padStart(2, "0") + "-01";
      if (from <= since) {
        result.push({ from: since, before: before });
        return result;
      }
      result.push({ from: from, before: before });
      before = from;
    }
  }

  /**
   * Consultas por hacer, una lista de direcciones por periodo, del más
   * reciente al más antiguo; la unión de sus filas es el resultado.
   * options: {search (de makeSearch) o null, freeText (de parseFreeText) o null,
   *   since y today "AAAA-MM-DD", excludedModalities: [...]}
   * Si una dirección queda muy larga, se parte en dos la lista de alternativas
   * más larga, las veces que haga falta.
   */
  function buildQueries(options) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(options.since || "")) throw new Error("Elija desde qué fecha buscar.");
    const groups = [];
    if (options.search) {
      const any = termAlternatives(options.search.terms.map(function (t) { return t.term; }), "t");
      for (const prefix of options.search.unspscPrefixes) {
        const condition = "codigo_principal_de_categoria like " + soqlString("V1." + prefix + "%") +
          " or categorias_adicionales like " + soqlString("%V1." + prefix + "%");
        any.push({ rough: condition, exact: condition });
      }
      groups.push({ column: "t", any: any });
    }
    for (const token of options.freeText ? options.freeText.tokens : []) {
      groups.push({ column: "a", any: termAlternatives(token.alternatives.map(function (a) { return a.term; }), "a") });
    }
    if (!groups.length) throw new Error("Escriba alguna palabra o elija una búsqueda.");
    const allPeriods = periods(options.since, options.today);
    // Con fecha final la dirección es más larga: el largo se mide con ese caso.
    const longest = { from: options.since, before: options.since };
    const size = function (any) { return any.reduce(function (n, c) { return n + c.rough.length + c.exact.length; }, 0); };
    const parts = [];
    const pending = [groups];
    while (pending.length) {
      const current = pending.shift();
      if (buildUrl(current, longest, options.excludedModalities).length <= MAX_URL_LENGTH) {
        parts.push(current);
        continue;
      }
      let widest = -1;
      current.forEach(function (g, index) {
        if (g.any.length > 1 && (widest < 0 || size(g.any) > size(current[widest].any))) widest = index;
      });
      if (widest < 0 || parts.length + pending.length + 2 > MAX_PARTS) {
        throw new Error("La búsqueda es demasiado larga para consultarla en vivo. Use menos palabras.");
      }
      const any = current[widest].any;
      const middle = Math.ceil(any.length / 2);
      for (const half of [any.slice(0, middle), any.slice(middle)]) {
        const next = current.slice();
        next[widest] = { column: current[widest].column, any: half };
        pending.push(next);
      }
    }
    return allPeriods.map(function (period) {
      return parts.map(function (part) { return buildUrl(part, period, options.excludedModalities); });
    });
  }

  // --- Limpieza (SPEC sección 5; espejo de transform.py) ----------------------

  function cleanText(value) {
    if (value === null || value === undefined) return null;
    const text = String(value).trim();
    return !text || FILLER_VALUES.has(M.normalizeText(text)) ? null : text;
  }

  /** "2026-12-16T17:46:03.579" → "2026-12-16T17:46:03-05:00": ya está en hora de Colombia. */
  function cleanDate(value) {
    const match = /^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?)?$/.exec(cleanText(value) || "");
    if (!match) return null;
    const text = match[1] + "T" + (match[2] || "00:00:00");
    const date = new Date(text + "Z");
    return isNaN(date.getTime()) || date.toISOString().slice(0, 19) !== text ? null : text + COLOMBIA_OFFSET;
  }

  /** Un valor de 0 significa que la fuente no lo informó. */
  function cleanAmount(value) {
    const text = cleanText(value);
    if (text === null || !/^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(text)) return null;
    return Number(text) || null;
  }

  function cleanCodes(principal, additional) {
    const codes = [];
    for (const raw of [principal, additional]) {
      for (const part of (cleanText(raw) || "").split(",")) {
        const code = M.stripUnspscPrefix(part);
        if (code && codes.indexOf(code) < 0) codes.push(code);
      }
    }
    return codes;
  }

  /** Una fila de la fuente con los campos de processes.json. */
  function cleanRow(raw) {
    const rowId = cleanText(raw.id_del_proceso);
    const link = raw.urlproceso;
    return {
      _rowId: rowId,
      process_id: cleanText(raw.id_del_portafolio) || rowId,
      reference: cleanText(raw.referencia_del_proceso),
      record_type: null,
      entity: cleanText(raw.entidad),
      entity_tax_id: cleanText(raw.nit_entidad),
      department: cleanText(raw.departamento_entidad),
      city: cleanText(raw.ciudad_entidad),
      title: cleanText(raw.nombre_del_procedimiento),
      description: cleanText(raw.descripci_n_del_procedimiento),
      modality: cleanText(raw.modalidad_de_contratacion) || NO_MODALITY,
      contract_type: cleanText(raw.tipo_de_contrato),
      phase: cleanText(raw.fase),
      status: cleanText(raw.estado_del_procedimiento),
      base_price: cleanAmount(raw.precio_base),
      published_at: cleanDate(raw.fecha_de_publicacion_del),
      last_published_at: cleanDate(raw.fecha_de_ultima_publicaci),
      deadline_at: cleanDate(raw.fecha_de_recepcion_de),
      deadline_status: null,
      unspsc_codes: cleanCodes(raw.codigo_principal_de_categoria, raw.categorias_adicionales),
      awarded_supplier: cleanText(raw.nombre_del_proveedor),
      awarded_value: cleanAmount(raw.valor_total_adjudicacion),
      matched_searches: [],
      url: X.safeSecopUrl(cleanText(link && typeof link === "object" ? link.url : link)),
      url_type: null,
      document_name: null,
    };
  }

  /** Positivo si `a` es más reciente que `b`. */
  function compareRecency(a, b) {
    for (const field of ["last_published_at", "published_at"]) {
      const x = a[field] || "", y = b[field] || "";
      if (x !== y) return x > y ? 1 : -1;
    }
    const number = function (record) {
      const match = /(\d+)$/.exec(record._rowId || "");
      return match ? Number(match[1]) : -1;
    };
    return number(a) - number(b);
  }

  /** Quita los sufijos " (<fase>)" del final, si su contenido es una fase conocida. */
  function stripPhaseSuffix(text, phases) {
    let result = text;
    while (result) {
      const trimmed = result.trimEnd();
      if (!trimmed.endsWith(")")) break;
      let depth = 0;
      let open = -1;
      for (let i = trimmed.length - 1; i >= 0 && open < 0; i--) {
        if (trimmed[i] === ")") depth++;
        else if (trimmed[i] === "(" && --depth === 0) open = i;
      }
      const before = open < 0 ? "" : trimmed.slice(0, open).trimEnd();
      if (!before || !phases.has(M.normalizeText(trimmed.slice(open + 1, -1)))) break;
      result = before;
    }
    return result;
  }

  function recordType(modality, recordTypes) {
    if (modality === NO_MODALITY) return "undetermined";
    const normalized = M.normalizeText(modality);
    for (const type of ["information_request", "undetermined"]) {
      if (((recordTypes || {})[type] || []).some(function (m) { return M.normalizeText(m) === normalized; })) return type;
    }
    return "tender";
  }

  function deadlineStatus(record, now) {
    if (record.status !== PUBLISHED_STATUS) return "closed";
    if (!record.deadline_at) return "no_deadline";
    return record.deadline_at.slice(0, 19) > now ? "open" : "closed";
  }

  /**
   * Limpia, deduplica y completa las filas.
   * options: {now "AAAA-MM-DDTHH:MM:SS" en hora de Colombia, recordTypes,
   *   searches (de makeSearch), knownPhases: fases vistas en la base}
   */
  function processRows(rows, options) {
    const phases = new Set((options.knownPhases || []).map(M.normalizeText));
    const kept = new Map();
    const links = new Map();
    for (const raw of rows) {
      const record = cleanRow(raw);
      if (record.phase) phases.add(M.normalizeText(record.phase));
      if (!record.process_id) continue;
      const current = kept.get(record.process_id);
      if (!current || compareRecency(record, current) > 0) kept.set(record.process_id, record);
      const link = links.get(record.process_id);
      if (record.url && (!link || compareRecency(record, link) > 0)) links.set(record.process_id, record);
    }
    return Array.from(kept.values(), function (record) {
      const other = links.get(record.process_id);
      const result = Object.assign({}, record, {
        reference: stripPhaseSuffix(record.reference, phases),
        title: stripPhaseSuffix(record.title, phases),
        deadline_status: deadlineStatus(record, options.now),
        record_type: recordType(record.modality, options.recordTypes),
        url: record.url || (other ? other.url : null),
        url_type: record.url ? "process" : other ? "other_phase" : "none",
      });
      delete result._rowId;
      result.matched_searches = M.matchProcess(options.searches || [], result.title, result.description, result.unspsc_codes)
        .map(function (m) { return m.search_id; });
      return result;
    });
  }

  // --- Descarga -------------------------------------------------------------

  function abortError() {
    const error = new Error("Consulta cancelada.");
    error.name = "AbortError";
    return error;
  }

  function pause(ms, signal) {
    return new Promise(function (resolve, reject) {
      const onAbort = function () { clearTimeout(timer); reject(abortError()); };
      const timer = setTimeout(function () { signal.removeEventListener("abort", onAbort); resolve(); }, ms);
      signal.addEventListener("abort", onAbort, { once: true });
    });
  }

  async function fetchRows(url, options) {
    const retryWait = options.retryWaitMs === undefined ? RETRY_WAIT_MS : options.retryWaitMs;
    for (let attempt = 0; ; attempt++) {
      if (options.signal.aborted) throw abortError();
      const controller = new AbortController();
      const onAbort = function () { controller.abort(); };
      options.signal.addEventListener("abort", onAbort, { once: true });
      let timedOut = false;
      const timer = setTimeout(function () { timedOut = true; controller.abort(); }, options.timeoutMs || TIMEOUT_MS);
      try {
        const response = await options.fetch(url, { signal: controller.signal, headers: { Accept: "application/json" } });
        if (response.ok) {
          const rows = await response.json();
          if (!Array.isArray(rows)) throw new Error("la respuesta no tiene el formato esperado");
          return rows;
        }
        if (attempt > 0 || (response.status !== 429 && response.status < 500)) {
          throw new Error("la API respondió con el error " + response.status);
        }
      } catch (error) {
        if (options.signal.aborted) throw abortError();
        if (timedOut) throw new Error("la consulta tardó demasiado");
        if (error instanceof TypeError) throw new Error("no hubo conexión con datos.gov.co");
        if (error instanceof SyntaxError) throw new Error("la respuesta llegó incompleta");
        throw error;
      } finally {
        clearTimeout(timer);
        options.signal.removeEventListener("abort", onAbort);
      }
      await pause(retryWait, options.signal);
    }
  }

  /**
   * Hace las consultas de buildQueries y une las filas, de la publicación más
   * reciente a la más antigua. Para cuando los periodos recientes ya pasan de
   * MAX_ROWS. Si una consulta falla, falla todo: no se muestran resultados
   * incompletos como si fueran todos.
   * options: {fetch, signal, onProgress(hechas, total)}
   * Devuelve {rows, truncated}; truncated: hay más de MAX_ROWS filas.
   */
  async function fetchAll(queries, options) {
    if (options.signal.aborted) throw abortError();
    const jobs = queries.flatMap(function (urls, period) { return urls.map(function (url) { return { url: url, period: period }; }); });
    const pendingByPeriod = queries.map(function (urls) { return urls.length; });
    const rowsByPeriod = queries.map(function () { return new Map(); });
    const inner = new AbortController();
    const onAbort = function () { inner.abort(); };
    options.signal.addEventListener("abort", onAbort, { once: true });
    let next = 0;
    let done = 0;
    let enough = false;
    // Suma los periodos recientes ya completos, sin saltarse ninguno.
    const checkEnough = function () {
      let count = 0;
      for (let i = 0; i < queries.length && pendingByPeriod[i] === 0; i++) count += rowsByPeriod[i].size;
      return count > MAX_ROWS;
    };
    const worker = async function () {
      while (next < jobs.length && !enough) {
        const job = jobs[next++];
        let rows;
        try {
          rows = await fetchRows(job.url, Object.assign({}, options, { signal: inner.signal }));
        } catch (error) {
          if (enough) return;
          throw error;
        }
        for (const row of rows) rowsByPeriod[job.period].set(row.id_del_proceso || JSON.stringify(row), row);
        pendingByPeriod[job.period]--;
        done++;
        if (options.onProgress && !enough) options.onProgress(done, jobs.length);
        if (checkEnough()) {
          enough = true;
          inner.abort();
        }
      }
    };
    try {
      await Promise.all(Array.from({ length: Math.min(PARALLEL_QUERIES, jobs.length) }, worker));
    } finally {
      inner.abort();
      options.signal.removeEventListener("abort", onAbort);
    }
    if (options.signal.aborted) throw abortError();
    const rows = rowsByPeriod.flatMap(function (map) { return Array.from(map.values()); }).sort(function (a, b) {
      const x = a.fecha_de_publicacion_del || "", y = b.fecha_de_publicacion_del || "";
      return x < y ? 1 : x > y ? -1 : 0;
    });
    return { rows: rows.slice(0, MAX_ROWS), truncated: rows.length > MAX_ROWS };
  }

  return {
    COLUMNS: COLUMNS,
    MAX_ROWS: MAX_ROWS,
    MAX_URL_LENGTH: MAX_URL_LENGTH,
    soqlString: soqlString,
    wordVariants: wordVariants,
    periods: periods,
    buildQueries: buildQueries,
    cleanRow: cleanRow,
    stripPhaseSuffix: stripPhaseSuffix,
    processRows: processRows,
    fetchAll: fetchAll,
  };
});
