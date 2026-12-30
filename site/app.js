/*
 * Página del buscador (SPEC sección 6).
 *
 * Carga data/config.json, data/status.json y data/processes.json, filtra en
 * el navegador y muestra los resultados por tandas. Todo texto de terceros se
 * inserta con textContent; solo se enlaza a direcciones de secop.gov.co.
 * No hay términos de ningún tema en este archivo: vienen de config.json.
 */
(function () {
  "use strict";

  const M = window.SecopMatching;
  const X = window.SecopExcel;
  const S = window.SecopMySearches;
  const L = window.SecopLive;

  const DATA_FILES = {
    config: "data/config.json",
    status: "data/status.json",
    processes: "data/processes.json",
  };
  const EXCELJS_SRC = "vendor/exceljs-4.4.0/exceljs.min.js";
  const PORTAL_SEARCH_URL =
    "https://community.secop.gov.co/Public/Tendering/ContractNoticeManagement/Index?currentLanguage=es-CO&Page=login&Country=CO&SkinName=CCE";
  const DATOS_RESOURCE_URL = "https://www.datos.gov.co/resource/";
  const DATASET_ID = /^[a-z0-9]{4}-[a-z0-9]{4}$/;
  const DOCUMENT_FIELDS = "id_documento,nombre_archivo,extensi_n,tamanno_archivo,fecha_carga,url_descarga_documento";
  const DOCUMENT_LIMIT = 1000;
  // Consultas a la API (Ver documentos). Los datos de la página pesan unos
  // 2 MB comprimidos: en una conexión lenta tardan más, así que tienen su
  // propio límite, y a los pocos segundos la página avisa que sigue cargando.
  const FETCH_TIMEOUT_MS = 30000;
  const DATA_TIMEOUT_MS = 5 * 60 * 1000;
  const SLOW_LOAD_NOTICE_MS = 8000;
  const BATCH_SIZE = 25;
  const TEXT_DEBOUNCE_MS = 200;
  const TIME_ZONE = "America/Bogota";
  const STATUS_ORDER = { open: 0, no_deadline: 1, closed: 2 };
  const DESCRIPTION_PREVIEW = 180;
  const HOUR_MS = 3600 * 1000;
  const DAY_MS = 24 * HOUR_MS;
  const STALE_AFTER_MS = 48 * HOUR_MS;
  const NARROW_QUERY = "(max-width: 759px)";
  // Valor del selector para la búsqueda que llegó en un enlace, sin guardar.
  const SHARED_ID = "link:shared";
  const STORE_PROBLEMS = {
    blocked: "Este navegador no permite guardar búsquedas. Las que cree funcionan hasta que cierre la página.",
    full: "El espacio de este navegador está lleno y no se pudo guardar. La búsqueda funciona hasta que cierre la página; expórtela para no perderla.",
    damaged: "Una o más de sus búsquedas guardadas en este navegador estaban dañadas y no se pudieron leer. El resto de la página funciona igual.",
    newer: "Sus búsquedas se guardaron con una versión más nueva de la página y aquí no se pueden leer; no se borraron. Recargue la página.",
  };
  const LINK_PROBLEMS = {
    damaged: "El enlace compartido está dañado o incompleto, así que no se aplicó. Pida que se lo envíen de nuevo.",
    too_long: "El enlace compartido es demasiado largo, así que no se aplicó.",
    version: "El enlace compartido es de otra versión de la página, así que no se aplicó. Recargue la página o pida un enlace nuevo.",
    synonyms: "La búsqueda del enlace tiene sinónimos que chocan con los de la página, así que no se aplicó.",
  };
  const SVG_NS = "http://www.w3.org/2000/svg";
  // Ícono de documento (hoja con esquina doblada y renglones), 24×24.
  const DOCUMENT_ICON_PATHS = [
    "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z",
    "M14 3v5h5",
    "M9 13h6M9 17h6",
  ];

  const state = {
    config: null,
    status: null,
    payload: null,
    processes: [],
    searchNames: new Map(),
    normalized: new WeakMap(),
    base: [],
    store: null,
    shared: null,
    customCache: new Map(),
    editing: null,
    // Resultados en vivo que reemplazan a la base en la lista; null si se ve la base.
    live: null,
    liveRequest: null,
    filtered: [],
    shown: 0,
    filters: null,
    query: null,
    excludeQuery: null,
    excludedCount: 0,
    loadedAt: null,
    priorityPatterns: [],
  };

  const byId = function (id) { return document.getElementById(id); };

  const dateTimeFormat = new Intl.DateTimeFormat("es-CO", {
    timeZone: TIME_ZONE, day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit",
  });
  const dateFormat = new Intl.DateTimeFormat("es-CO", {
    timeZone: TIME_ZONE, day: "numeric", month: "short", year: "numeric",
  });
  // en-CA da AAAA-MM-DD; con la zona de Colombia, para el nombre del Excel.
  const isoDateFormat = new Intl.DateTimeFormat("en-CA", {
    timeZone: TIME_ZONE, year: "numeric", month: "2-digit", day: "2-digit",
  });
  // sv-SE da AAAA-MM-DD HH:MM:SS.
  const isoDateTimeFormat = new Intl.DateTimeFormat("sv-SE", {
    timeZone: TIME_ZONE, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });
  const moneyFormat = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
  const integerFormat = new Intl.NumberFormat("es-CO");

  // --- Utilidades -----------------------------------------------------------

  /** Crea un elemento; los textos van siempre con textContent. */
  function h(tag, attributes, children) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (name === "className") element.className = value;
      else if (name === "text") element.textContent = value;
      else element.setAttribute(name, value === true ? "" : String(value));
    }
    for (const child of [].concat(children || [])) {
      if (child === null || child === undefined || child === false) continue;
      element.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    }
    return element;
  }

  function instant(value) {
    if (!value) return null;
    const date = new Date(value);
    return isNaN(date.getTime()) ? null : date;
  }

  function formatDateTime(value) {
    const date = instant(value);
    return date ? dateTimeFormat.format(date) : "sin dato";
  }

  function formatDate(value) {
    const date = instant(value);
    return date ? dateFormat.format(date) : "sin dato";
  }

  function plural(number, singular, pluralForm) {
    return integerFormat.format(number) + " " + (number === 1 ? singular : pluralForm);
  }

  /** "Faltan 3 días y 4 horas", calculado en instantes absolutos. */
  function timeLeft(deadline, now) {
    const diff = deadline.getTime() - now;
    if (diff <= 0) return { text: "Ya cerró", urgent: false, closed: true };
    const days = Math.floor(diff / DAY_MS);
    const hours = Math.floor((diff % DAY_MS) / HOUR_MS);
    const minutes = Math.floor((diff % HOUR_MS) / 60000);
    let text;
    if (days >= 1) text = "Faltan " + plural(days, "día", "días") + (hours ? " y " + plural(hours, "hora", "horas") : "");
    else if (hours >= 1) text = "Faltan " + plural(hours, "hora", "horas") + (minutes ? " y " + plural(minutes, "minuto", "minutos") : "");
    else text = "Faltan " + plural(Math.max(minutes, 1), "minuto", "minutos");
    return { text: text, urgent: diff < 2 * DAY_MS, closed: false };
  }

  function label(group, value) {
    const labels = state.config.columns.labels[group] || {};
    return labels[value] === undefined ? value : labels[value];
  }

  /**
   * `revalidate`: el navegador siempre pregunta al servidor si hay una versión
   * nueva (cache "no-cache"); si no la hay, recibe 304 y usa su copia.
   */
  async function fetchJson(url, revalidate) {
    const controller = new AbortController();
    const timer = setTimeout(function () { controller.abort(); }, revalidate ? DATA_TIMEOUT_MS : FETCH_TIMEOUT_MS);
    try {
      const options = { signal: controller.signal, headers: { Accept: "application/json" } };
      if (revalidate) options.cache = "no-cache";
      const response = await fetch(url, options);
      if (!response.ok) throw new Error("HTTP " + response.status);
      return await response.json();
    } catch (error) {
      if (error.name === "AbortError") throw new Error("la consulta tardó demasiado");
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }

  function debounce(fn, wait) {
    let timer = null;
    return function () {
      clearTimeout(timer);
      timer = setTimeout(fn, wait);
    };
  }

  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const area = h("textarea", { readonly: true, className: "visually-hidden" });
    area.value = text;
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    if (!ok) throw new Error("copy failed");
  }

  // --- Carga ----------------------------------------------------------------

  async function load() {
    const slowNotice = setTimeout(function () {
      byId("loading-text").textContent =
        "La conexión está lenta: los datos pesan unos 2 MB y siguen llegando. Espere un poco más; no hace falta recargar.";
    }, SLOW_LOAD_NOTICE_MS);
    try {
      const results = await Promise.all([
        fetchJson(DATA_FILES.config, true),
        fetchJson(DATA_FILES.status, true),
        fetchJson(DATA_FILES.processes, true),
      ]);
      state.config = results[0];
      state.status = results[1];
      state.payload = results[2];
    } catch (error) {
      showLoadError(error);
      return;
    } finally {
      clearTimeout(slowNotice);
    }
    try {
      prepare();
      buildControls();
      byId("loading").hidden = true;
      byId("filters-section").hidden = false;
      byId("download-toggle").hidden = false;
      byId("portal-box").hidden = false;
      applyFilters();
      document.documentElement.dataset.ready = "true";
      if (window.performance && performance.mark) performance.mark("secop-ready");
    } catch (error) {
      showLoadError(error);
    }
  }

  function showLoadError(error) {
    byId("loading").hidden = true;
    const box = byId("load-error");
    box.hidden = false;
    box.textContent = "";
    box.appendChild(h("strong", { text: "No se pudieron cargar los datos." }));
    box.appendChild(document.createTextNode(
      " Revise su conexión y recargue la página. Si el problema sigue, los archivos de datos pueden no estar publicados todavía. Detalle: " +
      (error && error.message ? error.message : String(error))
    ));
    byId("result-count").textContent = "Sin datos";
  }

  /** Recalcula open/closed con la hora actual y ordena: vigentes por cierre más próximo. */
  function prepare() {
    const now = Date.now();
    state.loadedAt = now;
    state.config.searches.forEach(function (s) { state.searchNames.set(s.id, s.name); });
    state.priorityPatterns = M.compilePriority(state.config.document_priority);
    state.base = sortProcesses(state.payload.processes.map(function (process, index) {
      const deadline = instant(process.deadline_at);
      let status = process.deadline_status;
      if (status === "open" && deadline && deadline.getTime() <= now) status = "closed";
      return Object.assign({}, process, { deadline_status: status, _index: index, _deadline: deadline });
    }));
    state.processes = state.base;
    let storage = null;
    try {
      storage = window.localStorage;
    } catch (error) {
      // El navegador lo bloquea: las búsquedas quedan en memoria.
    }
    state.store = S.createStore(storage, state.config.synonyms);
  }

  function sortProcesses(processes) {
    return processes.sort(function (a, b) {
      const rank = STATUS_ORDER[a.deadline_status] - STATUS_ORDER[b.deadline_status];
      if (rank) return rank;
      if (a.deadline_status === "open") {
        const diff = a._deadline.getTime() - b._deadline.getTime();
        if (diff) return diff;
      }
      return a._index - b._index;
    });
  }

  function normalizedFields(processes) {
    for (const p of processes) {
      if (!state.normalized.has(p)) {
        state.normalized.set(p, [p.title, p.description, p.entity, p.reference].map(M.normalizeText));
      }
    }
    return state.normalized;
  }

  // --- Mis búsquedas --------------------------------------------------------

  /** Definición propia o del enlace; null si `id` es de una búsqueda guardada. */
  function customDefinition(id) {
    if (id === SHARED_ID) return state.shared;
    return state.store.get(id);
  }

  /**
   * Búsqueda lista y procesos de `state.processes` que la cumplen.
   * {search, matches} o {error}, si sus sinónimos chocan con los de la página.
   */
  function customResult(id) {
    if (state.customCache.has(id)) return state.customCache.get(id);
    let result;
    try {
      const search = S.compile(customDefinition(id), state.config.synonyms, id);
      result = { search: search, matches: new Set(matchingProcesses(search, state.processes).map(function (m) { return m.process; })) };
    } catch (error) {
      result = { search: null, matches: new Set(), error: error };
    }
    state.customCache.set(id, result);
    return result;
  }

  function matchingProcesses(search, processes) {
    const fields = normalizedFields(processes);
    const found = [];
    for (const p of processes) {
      const match = M.matchSearch(search, fields.get(p).slice(0, 2), (p.unspsc_codes || []).map(M.stripUnspscPrefix));
      if (match) found.push({ process: p, labels: match.labels });
    }
    return found;
  }

  function searchName(id) {
    const custom = customDefinition(id);
    return custom ? custom.name : state.searchNames.get(id) || id;
  }

  function takenNames(exceptId) {
    return state.config.searches.map(function (s) { return s.name; })
      .concat(state.store.list().filter(function (s) { return s.id !== exceptId; }).map(function (s) { return s.name; }));
  }

  /** Llena el selector: guardadas, propias y la del enlace, en grupos aparte. */
  function refreshSearchOptions(selected) {
    const select = byId("saved-search");
    const keep = selected === undefined ? select.value : selected;
    select.textContent = "";
    select.appendChild(h("option", { value: "", text: "Todos los procesos" }));
    const group = function (text, items) {
      if (!items.length) return;
      select.appendChild(h("optgroup", { label: text }, items.map(function (s) { return h("option", { value: s.id, text: s.name }); })));
    };
    group("Guardadas", state.config.searches);
    group("Mis búsquedas", state.store.list());
    if (state.shared) group("Del enlace", [{ id: SHARED_ID, name: state.shared.name }]);
    select.value = keep;
    if (select.selectedIndex < 0) select.value = "";
  }

  function searchesChanged(selected) {
    state.customCache.clear();
    refreshSearchOptions(selected);
    renderStoreProblem();
    applyFilters();
  }

  function renderStoreProblem() {
    const text = STORE_PROBLEMS[state.store.problem];
    byId("store-problem").hidden = !text;
    byId("store-problem").textContent = text || "";
  }

  /** Aviso y acciones de la búsqueda propia o compartida que está en uso. */
  function renderSearchNote(id) {
    const custom = id ? customDefinition(id) : null;
    byId("search-note").hidden = !custom;
    if (!custom) return;
    const shared = id === SHARED_ID;
    byId("own-actions").hidden = shared;
    byId("shared-actions").hidden = !shared;
    byId("search-live").hidden = Boolean(state.live || customResult(id).error);
    let text = shared ? "Búsqueda de un enlace: «" + custom.name + "». No está guardada en este navegador. " : "Búsqueda propia: «" + custom.name + "». ";
    if (customResult(id).error) {
      text += "No se puede usar: sus sinónimos chocan con los de la página. Edítela para corregirlos.";
    } else if (!state.live) {
      text += "La base trae todos los procesos vigentes, pero el histórico solo de las búsquedas guardadas: pueden faltar procesos cerrados.";
    }
    byId("search-note-text").textContent = text;
  }

  function fillSearchForm(definition) {
    byId("search-name").value = definition.name;
    byId("search-include").value = S.joinList(definition.include);
    byId("search-exclude").value = S.joinList(definition.exclude);
    byId("search-ignore").value = S.joinList(definition.ignore_phrases);
    byId("search-synonyms").value = S.joinGroups(definition.synonyms);
    byId("search-use-synonyms").checked = definition.use_synonyms !== false;
    state.editing.unspscPrefixes = definition.unspsc_prefixes || [];
    byId("advanced").open = Boolean(definition.exclude.length || definition.ignore_phrases.length ||
      definition.synonyms.length || definition.use_synonyms === false);
  }

  function readSearchForm() {
    return {
      name: byId("search-name").value,
      include: S.splitList(byId("search-include").value),
      exclude: S.splitList(byId("search-exclude").value),
      ignore_phrases: S.splitList(byId("search-ignore").value),
      synonyms: S.splitGroups(byId("search-synonyms").value),
      unspsc_prefixes: state.editing.unspscPrefixes,
      use_synonyms: byId("search-use-synonyms").checked,
    };
  }

  /** Abre el formulario. `id`: la que se edita; null al crear o duplicar. */
  function openSearchForm(title, definition, id, chooseStart) {
    state.editing = { id: id, unspscPrefixes: [] };
    byId("search-dialog-title").textContent = title;
    byId("start-from-field").hidden = !chooseStart;
    const start = byId("start-from");
    start.textContent = "";
    start.appendChild(h("option", { value: "", text: "Cero" }));
    addOptions(start, state.config.searches.map(function (s) { return { value: s.id, text: "Copia de " + s.name }; }));
    fillSearchForm(definition);
    showFieldErrors([]);
    state.editing.initial = JSON.stringify(readSearchForm());
    renderPreview();
    byId("search-dialog").showModal();
    byId("search-dialog").scrollTop = 0;
    byId("search-name").focus();
  }

  const EMPTY_DEFINITION = { name: "", include: [], exclude: [], ignore_phrases: [], synonyms: [], unspsc_prefixes: [], use_synonyms: true };

  function showFieldErrors(errors) {
    const inputs = { name: "search-name", include: "search-include", exclude: "search-exclude", ignore_phrases: "search-ignore", synonyms: "search-synonyms" };
    let first = null;
    for (const field of Object.keys(inputs)) {
      const messages = errors.filter(function (e) { return e.field === field; }).map(function (e) { return e.message; });
      const box = byId("error-" + field);
      box.hidden = !messages.length;
      box.textContent = messages.join(" ");
      byId(inputs[field]).setAttribute("aria-invalid", String(messages.length > 0));
      if (messages.length && field !== "name" && field !== "include") byId("advanced").open = true;
      if (messages.length && !first) first = byId(inputs[field]);
    }
    return first;
  }

  /** Cuántos procesos de la base cumplen lo escrito, y cuántos por cada palabra. */
  function renderPreview() {
    const total = byId("preview-total");
    const list = byId("preview-terms");
    list.textContent = "";
    const raw = readSearchForm();
    if (!raw.include.length && !raw.unspsc_prefixes.length) {
      total.textContent = "Escriba palabras por incluir para ver cuántos procesos de la base las tienen.";
      return;
    }
    const checked = S.validateDefinition(Object.assign(raw, { name: raw.name.trim() ? raw.name : "-" }), state.config.synonyms);
    if (!checked.definition) {
      total.textContent = checked.errors.map(function (e) { return e.message; }).join(" ");
      return;
    }
    const search = S.compile(checked.definition, state.config.synonyms, "preview");
    const found = matchingProcesses(search, state.base);
    const counts = new Map(search.terms.map(function (t) { return [M.termLabel(t), 0]; })
      .concat(search.unspscPrefixes.map(function (p) { return [p, 0]; })));
    for (const match of found) for (const text of match.labels) counts.set(text, counts.get(text) + 1);
    total.textContent = found.length === 1 ? "1 proceso de la base cumple esta búsqueda." :
      integerFormat.format(found.length) + " procesos de la base cumplen esta búsqueda.";
    for (const [text, count] of counts) list.appendChild(h("li", { text: text + ": " + integerFormat.format(count) }));
  }

  function submitSearchForm() {
    const checked = S.validateDefinition(readSearchForm(), state.config.synonyms);
    const errors = checked.errors.slice();
    const name = S.nameKey(byId("search-name").value);
    if (name && takenNames(state.editing.id).some(function (n) { return S.nameKey(n) === name; })) {
      errors.push({ field: "name", message: "Ya hay una búsqueda con ese nombre. Escriba otro." });
    }
    const first = showFieldErrors(errors);
    if (first) {
      first.focus();
      return;
    }
    const saved = state.store.save(checked.definition, state.editing.id);
    byId("search-dialog").close();
    searchesChanged(saved.id);
  }

  function closeSearchForm() {
    if (JSON.stringify(readSearchForm()) !== state.editing.initial && !window.confirm("¿Cerrar sin guardar los cambios?")) return;
    byId("search-dialog").close();
  }

  /** Ventana con un texto para copiar (enlace o YAML). */
  function openTextDialog(title, help, value, multiline) {
    byId("text-dialog-title").textContent = title;
    byId("text-dialog-help").textContent = help;
    const area = byId("text-dialog-value");
    area.value = value;
    area.rows = multiline ? 12 : 4;
    byId("text-dialog-status").textContent = "";
    byId("text-dialog").showModal();
    byId("text-dialog-copy").focus();
  }

  function setupMySearches() {
    const selected = function () { return byId("saved-search").value; };
    byId("create-search").addEventListener("click", function () {
      openSearchForm("Crear búsqueda", EMPTY_DEFINITION, null, true);
    });
    byId("start-from").addEventListener("change", function () {
      const source = state.config.searches.find(function (s) { return s.id === byId("start-from").value; });
      fillSearchForm(source ? S.copyOf(source, takenNames(null)) : EMPTY_DEFINITION);
      showFieldErrors([]);
      renderPreview();
    });
    byId("edit-search").addEventListener("click", function () {
      openSearchForm("Editar búsqueda", state.store.get(selected()), selected(), false);
    });
    byId("duplicate-search").addEventListener("click", function () {
      openSearchForm("Duplicar búsqueda", S.copyOf(state.store.get(selected()), takenNames(null)), null, false);
    });
    byId("delete-search").addEventListener("click", function () {
      if (!window.confirm("¿Borrar «" + searchName(selected()) + "» de este navegador? No se puede deshacer.")) return;
      state.store.remove(selected());
      searchesChanged("");
      byId("saved-search").focus();
    });
    byId("export-search").addEventListener("click", function () {
      openTextDialog("Exportar como YAML", "Para agregarla a las búsquedas de la página, pegue los bloques indicados en config/searches.yml.",
        S.toYaml(state.store.get(selected()), state.config), true);
    });
    byId("save-shared").addEventListener("click", function () {
      const saved = state.store.save(S.copyOf(state.shared, takenNames(null)), null);
      state.shared = null;
      clearHash();
      searchesChanged(saved.id);
      byId("edit-search").focus();
    });
    const form = byId("search-form");
    const update = debounce(function () { if (byId("search-dialog").open) renderPreview(); }, 300);
    form.addEventListener("input", function (event) {
      if (event.target.id === "start-from") return;
      // El error de un campo se quita al corregirlo; al guardar se revisa todo.
      event.target.removeAttribute("aria-invalid");
      const error = event.target.parentElement.querySelector(".field-error");
      if (error) error.hidden = true;
      update();
    });
    form.addEventListener("submit", function (event) { event.preventDefault(); submitSearchForm(); });
    byId("search-cancel").addEventListener("click", closeSearchForm);
    byId("search-dialog").addEventListener("cancel", function (event) { event.preventDefault(); closeSearchForm(); });
    byId("text-dialog-close").addEventListener("click", function () { byId("text-dialog").close(); });
    byId("text-dialog-copy").addEventListener("click", function () {
      const status = byId("text-dialog-status");
      copyText(byId("text-dialog-value").value).then(function () {
        status.textContent = "Copiado.";
      }, function () {
        byId("text-dialog-value").select();
        status.textContent = "No se pudo copiar; el texto quedó seleccionado para que lo copie.";
      });
    });
    byId("share").addEventListener("click", share);
    // Otra pestaña cambió las búsquedas guardadas.
    window.addEventListener("storage", function (event) {
      if (event.key !== S.STORAGE_KEY && event.key !== null) return;
      state.store.reload();
      searchesChanged();
    });
    window.addEventListener("hashchange", function () {
      if (openLink()) applyFilters();
    });
  }

  // --- Buscar en todo el SECOP ----------------------------------------------

  /** Hora de Colombia como "AAAA-MM-DDTHH:MM:SS", comparable con las de la fuente. */
  function colombiaNow() {
    return isoDateTimeFormat.format(new Date()).replace(" ", "T");
  }

  /** Lo que se consulta en vivo: la búsqueda elegida y el texto libre. */
  function liveQuery() {
    const f = readFilters();
    let search = null;
    if (customDefinition(f.savedSearch)) {
      const result = customResult(f.savedSearch);
      if (result.error) throw new Error("La búsqueda propia tiene sinónimos que chocan con los de la página. Edítela primero.");
      search = result.search;
    } else if (f.savedSearch) {
      search = M.makeSearch(state.config.searches.find(function (s) { return s.id === f.savedSearch; }), state.config.synonyms);
    }
    const freeText = M.parseFreeText(f.text, state.config.synonyms, f.useSynonyms);
    const parts = [];
    if (search) parts.push("la búsqueda «" + search.name + "»");
    if (freeText.tokens.length) parts.push("el texto «" + f.text.trim() + "»" + (f.useSynonyms ? "" : " sin sinónimos"));
    return {
      search: search,
      freeText: freeText,
      text: parts.join(" y "),
      // Para saber si después cambió lo que se había consultado.
      key: JSON.stringify([search && [search.id, search.terms.map(M.termLabel), search.exclude, search.ignorePhrases, search.unspscPrefixes],
        freeText.tokens.map(function (t) { return t.alternatives.map(function (a) { return a.term; }); })]),
    };
  }

  function setLiveBusy(busy) {
    for (const id of ["live-start", "live-since", "live-excluded"]) byId(id).disabled = busy;
    byId("live-progress").hidden = !busy;
    byId("live-progress").value = 0;
  }

  function openLiveDialog() {
    let query = null;
    let problem = "";
    try {
      query = liveQuery();
      if (!query.text) problem = "Escriba palabras en el texto libre o elija una búsqueda, y vuelva a este botón.";
    } catch (error) {
      problem = error.message;
    }
    setLiveBusy(false);
    byId("live-what").textContent = problem || "Se consulta " + query.text + ". Los demás filtros se aplican después, sobre lo que llegue.";
    byId("live-start").disabled = Boolean(problem);
    byId("live-status").textContent = "";
    if (!byId("live-since").value) byId("live-since").value = state.config.published_since;
    byId("live-since").max = colombiaDate(new Date());
    byId("live-dialog").showModal();
    byId(problem ? "live-cancel" : "live-start").focus();
  }

  function closeLiveDialog() {
    if (state.liveRequest) state.liveRequest.abort();
    byId("live-dialog").close();
  }

  async function runLiveSearch() {
    const status = byId("live-status");
    const since = byId("live-since").value;
    const includeExcluded = byId("live-excluded").checked;
    const now = colombiaNow();
    const request = new AbortController();
    let query, result;
    try {
      query = liveQuery();
      const queries = L.buildQueries({
        search: query.search, freeText: query.freeText, since: since, today: now.slice(0, 10),
        excludedModalities: includeExcluded ? [] : state.config.excluded_modalities,
      });
      state.liveRequest = request;
      setLiveBusy(true);
      status.textContent = "Consultando datos.gov.co…";
      result = await L.fetchAll(queries, {
        fetch: window.fetch.bind(window),
        signal: request.signal,
        onProgress: function (done, total) {
          byId("live-progress").value = done / total;
          status.textContent = "Consultando datos.gov.co: van " + done + " de " + total + " partes, de lo más reciente a lo más antiguo.";
        },
      });
      showLive(result, query, { since: since, includeExcluded: includeExcluded, now: now });
      byId("live-dialog").close();
      byId("results").focus();
      window.scrollTo(0, 0);
    } catch (error) {
      // Al cancelar, la ventana ya se cerró y la base sigue como estaba.
      if (error.name !== "AbortError") {
        status.textContent = "No se pudo buscar en todo el SECOP: " + error.message.replace(/\.$/, "") + ". La base de la página sigue funcionando.";
      }
    } finally {
      if (state.liveRequest === request) {
        state.liveRequest = null;
        setLiveBusy(false);
      }
    }
  }

  function showLive(result, query, options) {
    const searches = state.config.searches.map(function (s) { return M.makeSearch(s, state.config.synonyms); });
    const phases = new Set(state.base.map(function (p) { return p.phase; }).filter(Boolean));
    const cleaned = L.processRows(result.rows, {
      now: options.now, recordTypes: state.config.record_types, searches: searches, knownPhases: Array.from(phases),
    }).map(function (p, index) { return Object.assign(p, { _index: index, _deadline: instant(p.deadline_at) }); });
    const fields = normalizedFields(cleaned);
    const inSearch = query.search ? new Set(matchingProcesses(query.search, cleaned).map(function (m) { return m.process; })) : null;
    const processes = cleaned.filter(function (p) {
      return (!inSearch || inSearch.has(p)) && M.matchFreeText(query.freeText, fields.get(p));
    });
    const dates = processes.map(function (p) { return p.published_at; }).filter(Boolean).sort();
    state.live = {
      since: options.since,
      includeExcluded: options.includeExcluded,
      searchedAt: options.now + "-05:00",
      latestPublishedAt: dates[dates.length - 1] || null,
      truncated: result.truncated,
      oldestAt: dates[0] || null,
      total: processes.length,
      text: query.text,
      key: query.key,
      // Los filtros con que se llegó, para restaurarlos al volver a la base.
      filters: state.live ? state.live.filters : readFilters(),
    };
    setProcesses(sortProcesses(processes));
  }

  /** Cambia los procesos de la lista: la base o los resultados en vivo. */
  function setProcesses(processes) {
    state.processes = processes;
    state.customCache.clear();
    fillDistinctOptions();
    renderDates();
    applyFilters();
  }

  function backToBase() {
    const filters = state.live.filters;
    state.live = null;
    writeFilters(filters);
    setProcesses(state.base);
    byId("results").focus();
    window.scrollTo(0, 0);
  }

  function renderLiveNote() {
    const live = state.live;
    byId("live-note").hidden = !live;
    byId("empty-live").hidden = Boolean(live);
    if (!live) return;
    let changed = true;
    try {
      changed = liveQuery().key !== live.key;
    } catch (error) {
      // La búsqueda dejó de ser válida: cambió.
    }
    let text = "Resultados en vivo de datos.gov.co para " + live.text + ", publicados desde el " + formatDate(live.since + "T00:00:00-05:00") + ": ";
    text += live.total ? plural(live.total, "proceso", "procesos") + "." : "no se encontró ninguno. Pruebe con otras palabras o una fecha anterior.";
    if (live.truncated) {
      text += " Hay más de " + integerFormat.format(L.MAX_ROWS) + " filas y solo se trajeron las publicadas más recientemente" +
        (live.oldestAt ? ", hasta el " + formatDate(live.oldestAt) : "") + ". Para ver menos y completas, acorte las fechas.";
    }
    const hidden = live.total - state.filtered.length;
    if (hidden > 0) text += " Los filtros activos ocultan " + integerFormat.format(hidden) + ".";
    if (changed) text += " Usted cambió las palabras o la búsqueda: aquí solo se filtra lo que ya llegó. Consulte de nuevo para buscarlas en todo el SECOP.";
    byId("live-note-text").textContent = text;
  }

  function setupLiveSearch() {
    byId("live-excluded-text").textContent = "Incluir también: " + state.config.excluded_modalities.join(" y ");
    document.querySelectorAll(".open-live").forEach(function (button) { button.addEventListener("click", openLiveDialog); });
    byId("live-form").addEventListener("submit", function (event) { event.preventDefault(); runLiveSearch(); });
    byId("live-cancel").addEventListener("click", closeLiveDialog);
    byId("live-dialog").addEventListener("cancel", function (event) { event.preventDefault(); closeLiveDialog(); });
    byId("live-back").addEventListener("click", backToBase);
  }

  // --- Compartir ------------------------------------------------------------

  function share() {
    const f = readFilters();
    const all = Object.keys(STATUS_ORDER).length;
    if (f.deadlineStatus.length === all) delete f.deadlineStatus;
    if (f.recordType.length === Object.keys(state.config.columns.labels.record_type).length) delete f.recordType;
    const link = S.encodeLink(f, customDefinition(f.savedSearch));
    if (link.error) {
      openTextDialog("Compartir", "La búsqueda o el texto son demasiado largos para un enlace. Use menos palabras.", "", false);
      return;
    }
    openTextDialog("Compartir", "Quien abra este enlace verá estos filtros" + (customDefinition(f.savedSearch) ? " y esta búsqueda" : "") +
      ", con los datos de ese día" + (state.live ? ", en la base y no en vivo" : "") + ". No se le guarda nada hasta que lo decida.", location.href.split("#")[0] + link.hash, false);
  }

  function clearHash() {
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  }

  /** Aplica el enlace de la dirección, si lo hay. true si cambió los filtros. */
  function openLink() {
    const link = S.decodeLink(location.hash, state.config.synonyms);
    if (!link) return false;
    const box = byId("link-problem");
    const fail = function (text) {
      box.textContent = text;
      box.hidden = false;
    };
    box.hidden = true;
    if (link.error) {
      fail(LINK_PROBLEMS[link.error]);
      return false;
    }
    state.shared = link.definition;
    state.customCache.delete(SHARED_ID);
    const filters = Object.assign({}, link.filters);
    if (link.definition) filters.savedSearch = SHARED_ID;
    refreshSearchOptions("");
    if (filters.savedSearch && !link.definition && !state.searchNames.has(filters.savedSearch)) {
      fail("La búsqueda guardada de este enlace ya no existe en la página. Los demás filtros sí se aplicaron.");
      delete filters.savedSearch;
    }
    writeFilters(filters);
    return true;
  }

  /** Agrega la opción si no está: los datos de hoy pueden no traerla. */
  function setOption(id, value) {
    const select = byId(id);
    if (value && !Array.from(select.options).some(function (o) { return o.value === value; })) {
      select.appendChild(h("option", { value: value, text: value }));
    }
    select.value = value || "";
  }

  /** Lo contrario de readFilters; lo que falte queda como al abrir la página. */
  function writeFilters(f) {
    byId("filters").reset();
    byId("q").value = f.text || "";
    byId("exclude").value = f.exclude || "";
    byId("use-synonyms").checked = f.useSynonyms !== false;
    byId("saved-search").value = f.savedSearch || "";
    if (byId("saved-search").selectedIndex < 0) byId("saved-search").value = "";
    const lists = { deadline_status: f.deadlineStatus, record_type: f.recordType };
    for (const name of Object.keys(lists)) {
      document.querySelectorAll("input[name=" + name + "]").forEach(function (input) {
        input.checked = !lists[name] || lists[name].indexOf(input.value) >= 0;
      });
    }
    setOption("department", f.department);
    setOption("modality", f.modality);
    setOption("link-type", f.linkType);
    const number = function (value) { return value === null || value === undefined ? "" : String(value); };
    byId("price-min").value = number(f.priceMin);
    byId("price-max").value = number(f.priceMax);
    byId("deadline-from").value = f.deadlineFrom || "";
    byId("deadline-to").value = f.deadlineTo || "";
    byId("published-from").value = f.publishedFrom || "";
    byId("published-to").value = f.publishedTo || "";
  }

  // --- Controles ------------------------------------------------------------

  function addOptions(select, values) {
    for (const item of values) select.appendChild(h("option", { value: item.value, text: item.text }));
  }

  function addChecks(fieldset, name, values) {
    for (const item of values) {
      const id = name + "-" + item.value;
      fieldset.appendChild(h("label", { className: "check", for: id }, [
        h("input", { type: "checkbox", id: id, name: name, value: item.value, checked: true }),
        " " + item.text,
      ]));
    }
  }

  function distinct(field) {
    const values = new Set();
    for (const p of state.processes) if (p[field]) values.add(p[field]);
    return Array.from(values).sort(function (a, b) { return a.localeCompare(b, "es"); });
  }

  /** Departamentos y modalidades de los procesos que se ven, sin perder lo elegido. */
  function fillDistinctOptions() {
    for (const id of ["department", "modality"]) {
      const select = byId(id);
      const value = select.value;
      while (select.options.length > 1) select.remove(1);
      addOptions(select, distinct(id).map(function (v) { return { value: v, text: v }; }));
      setOption(id, value);
    }
  }

  function buildControls() {
    const labels = state.config.columns.labels;
    refreshSearchOptions("");
    addChecks(byId("deadline-status-group"), "deadline_status",
      Object.keys(STATUS_ORDER).map(function (key) { return { value: key, text: labels.deadline_status[key] }; }));
    addChecks(byId("record-type-group"), "record_type",
      Object.keys(labels.record_type).map(function (key) { return { value: key, text: labels.record_type[key] }; }));
    fillDistinctOptions();
    const linkLabels = [];
    for (const key of Object.keys(labels.url_type)) {
      if (linkLabels.indexOf(labels.url_type[key]) < 0) linkLabels.push(labels.url_type[key]);
    }
    addOptions(byId("link-type"), linkLabels.map(function (v) { return { value: v, text: v }; }));

    byId("portal-link").href = PORTAL_SEARCH_URL;
    const source = state.config.source;
    const sourceLine = byId("source-line");
    sourceLine.textContent = "Fuente: " + source.name + ", ";
    sourceLine.appendChild(h("a", { href: source.dataset_url, rel: "noopener noreferrer", target: "_blank", text: "conjunto de datos en datos.gov.co" }));
    sourceLine.appendChild(document.createTextNode(". Licencia "));
    sourceLine.appendChild(h("a", { href: source.license_url, rel: "noopener noreferrer license", target: "_blank", text: source.license }));
    sourceLine.appendChild(document.createTextNode(". Los archivos descargables citan la misma fuente y licencia."));

    renderDates();
    const failures = state.status.link_lookup_failures || [];
    if (failures.length) {
      const warning = byId("link-warning");
      warning.hidden = false;
      warning.textContent = "En la última actualización no se pudo consultar " +
        failures.map(function (f) { return f.dataset; }).join(", ") +
        ". Algunos procesos sin enlace propio pueden no mostrar su enlace de respaldo.";
    }

    const form = byId("filters");
    const onText = debounce(applyFilters, TEXT_DEBOUNCE_MS);
    form.addEventListener("input", function (event) {
      if (event.target.matches("input[type=search], input[type=number]")) onText();
    });
    form.addEventListener("change", function (event) {
      if (!event.target.matches("input[type=search], input[type=number]")) applyFilters();
    });
    form.addEventListener("submit", function (event) { event.preventDefault(); applyFilters(); });
    byId("clear-filters").addEventListener("click", function () {
      form.reset();
      clearHash();
      byId("link-problem").hidden = true;
      if (state.shared) {
        state.shared = null;
        refreshSearchOptions("");
      }
      applyFilters();
      byId("q").focus();
    });
    byId("exclude-clear").addEventListener("click", function () {
      byId("exclude").value = "";
      applyFilters();
      byId("exclude-note").hidden = true;
      byId("q").focus();
    });
    byId("show-more").addEventListener("click", function () { renderMore(true); });
    byId("download-filtered").addEventListener("click", downloadFiltered);
    setupFiltersToggle();
    setupDownloadMenu();
    setupMySearches();
    setupLiveSearch();
    renderStoreProblem();
    openLink();
  }

  function renderDates() {
    const live = state.live;
    byId("data-dates").textContent =
      (live ? "Consulta en vivo del " : "Datos del ") + formatDateTime(live ? live.searchedAt : state.payload.generated_at) +
      " · publicación más reciente incluida: " + formatDateTime(live ? live.latestPublishedAt : state.status.latest_published_at) +
      " (hora de Colombia)";
    if (live) byId("stale-warning").hidden = true;
    else renderStaleWarning();
  }

  /** Aviso si la última actualización tiene más de 48 horas (SPEC sección 6). */
  function renderStaleWarning() {
    const generated = instant(state.payload.generated_at);
    const box = byId("stale-warning");
    if (!generated || state.loadedAt - generated.getTime() <= STALE_AFTER_MS) {
      box.hidden = true;
      return;
    }
    const days = Math.floor((state.loadedAt - generated.getTime()) / DAY_MS);
    box.hidden = false;
    box.textContent = "Atención: los datos tienen " + plural(days, "día", "días") +
      ". La última actualización fue el " + formatDateTime(state.payload.generated_at) +
      " (hora de Colombia), así que la actualización diaria puede estar fallando. La vigencia sí se recalcula con la hora actual; confirme en el portal.";
  }

  /** En celular, los filtros (salvo el texto libre) van plegados en "Filtros". */
  function setupFiltersToggle() {
    const toggle = byId("filters-toggle");
    const form = byId("filters");
    toggle.addEventListener("click", function () {
      const open = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", String(open));
      form.classList.toggle("filters-open", open);
      if (open) byId("exclude").focus();
    });
  }

  /** Botón "Descargar" junto al número de resultados, que abre las opciones. */
  function setupDownloadMenu() {
    const toggle = byId("download-toggle");
    const panel = byId("download-panel");
    const menu = byId("download-menu");
    const setOpen = function (open) {
      toggle.setAttribute("aria-expanded", String(open));
      panel.hidden = !open;
    };
    toggle.addEventListener("click", function () {
      setOpen(toggle.getAttribute("aria-expanded") !== "true");
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !panel.hidden) {
        setOpen(false);
        toggle.focus();
      }
    });
    document.addEventListener("click", function (event) {
      if (!panel.hidden && !menu.contains(event.target)) setOpen(false);
    });
  }

  // --- Filtros --------------------------------------------------------------

  function checkedValues(name) {
    return Array.from(document.querySelectorAll("input[name=" + name + "]:checked")).map(function (i) { return i.value; });
  }

  function numberOrNull(id) {
    const raw = byId(id).value.trim();
    if (raw === "") return null;
    const value = Number(raw);
    return isFinite(value) ? value : null;
  }

  function readFilters() {
    return {
      text: byId("q").value,
      exclude: byId("exclude").value,
      useSynonyms: byId("use-synonyms").checked,
      savedSearch: byId("saved-search").value,
      deadlineStatus: checkedValues("deadline_status"),
      recordType: checkedValues("record_type"),
      department: byId("department").value,
      modality: byId("modality").value,
      linkType: byId("link-type").value,
      priceMin: numberOrNull("price-min"),
      priceMax: numberOrNull("price-max"),
      deadlineFrom: byId("deadline-from").value,
      deadlineTo: byId("deadline-to").value,
      publishedFrom: byId("published-from").value,
      publishedTo: byId("published-to").value,
    };
  }

  function inDateRange(value, from, to) {
    if (!from && !to) return true;
    if (!value) return false;
    const day = value.slice(0, 10);
    return (!from || day >= from) && (!to || day <= to);
  }

  function matchesFilters(p, f, query, fields, customMatches) {
    if (f.savedSearch && !(customMatches ? customMatches.has(p) : p.matched_searches.indexOf(f.savedSearch) >= 0)) return false;
    if (f.deadlineStatus.indexOf(p.deadline_status) < 0) return false;
    if (f.recordType.indexOf(p.record_type) < 0) return false;
    if (f.department && p.department !== f.department) return false;
    if (f.modality && p.modality !== f.modality) return false;
    if (f.linkType && X.cellValue(p, { field: "url", type: "link" }, state.config.columns) !== f.linkType) return false;
    if (f.priceMin !== null || f.priceMax !== null) {
      if (typeof p.base_price !== "number") return false;
      if (f.priceMin !== null && p.base_price < f.priceMin) return false;
      if (f.priceMax !== null && p.base_price > f.priceMax) return false;
    }
    if (!inDateRange(p.deadline_at, f.deadlineFrom, f.deadlineTo)) return false;
    if (!inDateRange(p.published_at, f.publishedFrom, f.publishedTo)) return false;
    if (query && query.tokens.length && !M.matchFreeText(query, fields.get(p))) return false;
    return true;
  }

  /**
   * Aplica los filtros. La exclusión va al final: cuenta los procesos que
   * cumplían todo lo demás y que ella ocultó (SPEC sección 6).
   */
  function applyFilters() {
    const f = readFilters();
    const query = M.parseFreeText(f.text, state.config.synonyms, f.useSynonyms);
    const excludeQuery = M.parseExcludeText(f.exclude);
    const fields = query.tokens.length || excludeQuery.tokens.length ? normalizedFields(state.processes) : null;
    const customMatches = customDefinition(f.savedSearch) ? customResult(f.savedSearch).matches : null;
    state.filters = f;
    state.query = query;
    state.excludeQuery = excludeQuery;
    const filtered = [];
    let excluded = 0;
    for (const p of state.processes) {
      if (!matchesFilters(p, f, query, fields, customMatches)) continue;
      if (excludeQuery.tokens.length && M.matchExclude(excludeQuery, fields.get(p).slice(0, 2))) {
        excluded++;
        continue;
      }
      filtered.push(p);
    }
    state.filtered = filtered;
    state.excludedCount = excluded;
    state.shown = 0;
    byId("result-list").textContent = "";
    renderSynonymsNote(query, f.useSynonyms);
    renderExcludeNote(excludeQuery, excluded);
    renderSearchNote(f.savedSearch);
    renderLiveNote();
    renderActiveCounts(f, excludeQuery);
    renderMore(false);
  }

  function renderExcludeNote(excludeQuery, excluded) {
    const note = byId("exclude-note");
    if (!excludeQuery.tokens.length) {
      note.hidden = true;
      return;
    }
    note.hidden = false;
    const words = excludeQuery.tokens.map(function (t) { return "«" + t.text + "»"; }).join(", ");
    byId("exclude-note-text").textContent = excluded
      ? "La exclusión de " + words + " ocultó " + plural(excluded, "proceso", "procesos") + "."
      : "La exclusión de " + words + " no ocultó ningún proceso.";
  }

  function renderSynonymsNote(query, useSynonyms) {
    const note = byId("synonyms-note");
    const parts = query.tokens.filter(function (t) { return t.added.length; }).map(function (t) {
      return "«" + t.text + "» también busca: " + t.added.map(function (a) { return a.replace(/\*$/, "…"); }).join(", ");
    });
    if (!useSynonyms) note.textContent = query.tokens.length ? "Sinónimos desactivados." : "";
    else note.textContent = parts.length ? parts.join(" · ") : "";
  }

  function activeText(count) {
    return count ? "(" + count + " activo" + (count === 1 ? "" : "s") + ")" : "";
  }

  /** Cuenta los filtros activos de "Más filtros" y de todo el panel "Filtros". */
  function renderActiveCounts(f, excludeQuery) {
    let more = 0;
    if (f.recordType.length !== Object.keys(state.config.columns.labels.record_type).length) more++;
    if (f.department) more++;
    if (f.modality) more++;
    if (f.linkType) more++;
    if (f.priceMin !== null || f.priceMax !== null) more++;
    if (f.deadlineFrom || f.deadlineTo) more++;
    if (f.publishedFrom || f.publishedTo) more++;
    let panel = more;
    if (excludeQuery.tokens.length) panel++;
    if (f.savedSearch) panel++;
    if (f.deadlineStatus.length !== Object.keys(STATUS_ORDER).length) panel++;
    byId("more-active").textContent = activeText(more);
    byId("filters-active").textContent = activeText(panel);
  }

  /** Texto de los filtros aplicados, para la hoja "Información"; null si no hay ninguno. */
  function describeFilters(f, query, excludeQuery, excludedCount) {
    const labels = state.config.columns.labels;
    const parts = [];
    const live = state.live;
    if (live) {
      parts.push("Consulta en vivo a datos.gov.co para " + live.text + ", publicados desde el " + live.since +
        (live.includeExcluded ? ", con todas las modalidades" : "") +
        (live.truncated ? " (había más de " + L.MAX_ROWS + " filas; solo las más recientes)" : ""));
    }
    if (f.savedSearch) parts.push(describeSearch(f.savedSearch));
    if (query.tokens.length) {
      let text = "Texto: «" + f.text.trim() + "»";
      const added = query.tokens.flatMap(function (t) { return t.added; });
      if (!f.useSynonyms) text += " (sin sinónimos)";
      else if (added.length) text += " (con sinónimos: " + added.join(", ") + ")";
      parts.push(text);
    }
    if (excludeQuery.tokens.length) {
      parts.push("Excluir palabras: «" + f.exclude.trim() + "» (separadas por comas), en título y descripción, sin sinónimos (ocultó " +
        plural(excludedCount, "proceso", "procesos") + ")");
    }
    if (f.deadlineStatus.length !== Object.keys(STATUS_ORDER).length) {
      parts.push("Vigencia: " + (f.deadlineStatus.map(function (s) { return labels.deadline_status[s]; }).join(", ") || "ninguna"));
    }
    if (f.recordType.length !== Object.keys(labels.record_type).length) {
      parts.push("Tipo de registro: " + (f.recordType.map(function (s) { return labels.record_type[s]; }).join(", ") || "ninguno"));
    }
    if (f.department) parts.push("Departamento: " + f.department);
    if (f.modality) parts.push("Modalidad: " + f.modality);
    if (f.linkType) parts.push("Enlace: " + f.linkType);
    if (f.priceMin !== null || f.priceMax !== null) {
      parts.push("Cuantía (COP): " + rangeText(f.priceMin === null ? "" : integerFormat.format(f.priceMin), f.priceMax === null ? "" : integerFormat.format(f.priceMax)));
    }
    if (f.deadlineFrom || f.deadlineTo) parts.push("Cierre: " + rangeText(f.deadlineFrom, f.deadlineTo));
    if (f.publishedFrom || f.publishedTo) parts.push("Publicación: " + rangeText(f.publishedFrom, f.publishedTo));
    if (!parts.length) return null;
    return parts.join("; ") + ". Vigencia calculada con la hora de " + (live ? "la consulta: " + formatDateTime(live.searchedAt) : "apertura de la página: " + dateTimeFormat.format(new Date(state.loadedAt))) + " (hora de Colombia).";
  }

  /** Una búsqueda propia se describe completa: el Excel no la trae en otra parte. */
  function describeSearch(id) {
    const custom = customDefinition(id);
    if (!custom) return "Búsqueda guardada: " + state.searchNames.get(id);
    const parts = ["incluir: " + S.joinList(custom.include)];
    if (custom.unspsc_prefixes.length) parts.push("códigos UNSPSC: " + custom.unspsc_prefixes.join(", "));
    if (custom.exclude.length) parts.push("excluir: " + S.joinList(custom.exclude));
    if (custom.ignore_phrases.length) parts.push("ignorar: " + S.joinList(custom.ignore_phrases));
    if (!custom.use_synonyms) parts.push("sin sinónimos");
    else if (custom.synonyms.length) parts.push("sinónimos propios: " + custom.synonyms.map(function (g) { return "(" + S.joinList(g) + ")"; }).join(" "));
    return "Búsqueda propia: «" + custom.name + "» (" + parts.join("; ") + ")";
  }

  function rangeText(from, to) {
    if (from && to) return "desde " + from + " hasta " + to;
    return from ? "desde " + from : "hasta " + to;
  }

  // --- Resultados -----------------------------------------------------------

  function renderMore(moveFocus) {
    const list = byId("result-list");
    const start = state.shown;
    const end = Math.min(start + BATCH_SIZE, state.filtered.length);
    const now = Date.now();
    let first = null;
    for (let i = start; i < end; i++) {
      const item = renderProcess(state.filtered[i], now);
      if (!first) first = item;
      list.appendChild(item);
    }
    state.shown = end;
    const total = state.filtered.length;
    const count = byId("result-count");
    count.textContent = "";
    count.appendChild(h("span", { className: "total-count", text: total ? plural(total, "proceso", "procesos") : "Ningún proceso" }));
    if (total > end) count.appendChild(h("span", { className: "shown-count", text: " · se muestran " + integerFormat.format(end) }));
    byId("empty-results").hidden = total > 0;
    const more = byId("show-more");
    more.hidden = end >= total;
    more.textContent = "Mostrar " + integerFormat.format(Math.min(BATCH_SIZE, total - end)) + " más (quedan " + integerFormat.format(total - end) + ")";
    if (moveFocus && first) first.querySelector("article").focus();
  }

  function badge(text, kind) {
    return h("span", { className: "badge badge-" + kind, text: text });
  }

  function fact(term, value) {
    if (value === null || value === undefined || value === "") return null;
    return h("div", { className: "fact" }, [h("dt", { text: term }), h("dd", {}, [value])]);
  }

  function deadlineFact(p, now) {
    if (p.deadline_status === "no_deadline" || !p._deadline) {
      return h("span", { text: p.deadline_at ? formatDateTime(p.deadline_at) : "Sin fecha de cierre" });
    }
    const left = timeLeft(p._deadline, now);
    const wrapper = h("span", {}, [formatDateTime(p.deadline_at) + ", hora de Colombia"]);
    if (p.deadline_status === "open") {
      wrapper.appendChild(h("span", { className: "time-left" + (left.urgent ? " time-left-urgent" : ""), text: left.text }));
    }
    return wrapper;
  }

  function renderProcess(p, now) {
    const titleId = "t-" + p.process_id.replace(/[^A-Za-z0-9_-]/g, "_");
    const badges = h("p", { className: "badges" }, [
      badge(label("deadline_status", p.deadline_status), p.deadline_status),
      p.record_type !== "tender" ? badge(label("record_type", p.record_type), "record") : null,
    ].concat(p.matched_searches.map(function (id) { return badge(state.searchNames.get(id) || id, "search"); })));

    const title = h("h3", { className: "result-title", id: titleId, text: p.title || p.reference || p.process_id });
    let preview = null;
    if (p.title && p.reference && p.title.trim() === p.reference.trim() && p.description) {
      const text = p.description.length > DESCRIPTION_PREVIEW ? p.description.slice(0, DESCRIPTION_PREVIEW).trim() + "…" : p.description;
      preview = h("p", { className: "preview", text: text });
    }
    const place = [p.city, p.department].filter(Boolean).join(", ");
    const facts = h("dl", { className: "facts" }, [
      fact("Entidad", p.entity),
      fact("Lugar", place),
      fact("Modalidad", p.modality),
      fact("Cuantía", typeof p.base_price === "number" && p.base_price > 0 ? moneyFormat.format(p.base_price) : "No informada"),
      fact("Cierre", deadlineFact(p, now)),
    ]);

    const documents = renderDocuments(p);
    const article = h("article", { className: "result", "aria-labelledby": titleId, tabindex: "-1" }, [
      badges, title, preview, facts, renderLink(p, documents.button), documents.panel, renderDetails(p),
    ]);
    return h("li", {}, [article]);
  }

  /** Enlace principal y "Ver documentos", en la misma fila (SPEC sección 6). */
  function renderLink(p, documentsButton) {
    const url = X.safeSecopUrl(p.url);
    const actions = state.config.columns.link_actions || {};
    if (url && p.url_type !== "none") {
      const text = actions[p.url_type] || actions.process;
      const row = h("div", { className: "link-row action-row" }, [
        h("a", { className: "button button-primary action-button", href: url, target: "_blank", rel: "noopener noreferrer", text: text }),
        documentsButton,
      ]);
      let note = null;
      if (p.url_type === "document" && p.document_name) {
        note = h("p", { className: "link-note", text: "Archivo: " + p.document_name });
      } else if (p.url_type === "other_phase") {
        note = h("p", { className: "link-note", text: "El enlace propio no está disponible; este lleva a otra fase del mismo proceso." });
      }
      return h("div", { className: "actions" }, [row, note]);
    }
    const copyButton = h("button", { type: "button", className: "button button-secondary", text: "Copiar referencia" });
    const copyStatus = h("span", { className: "help", "aria-live": "polite" });
    copyButton.addEventListener("click", function () {
      copyText(p.reference || p.process_id).then(function () {
        copyStatus.textContent = "Referencia copiada.";
      }, function () {
        copyStatus.textContent = "No se pudo copiar; seleccione la referencia y cópiela.";
      });
    });
    return h("div", { className: "no-link" }, [
      h("p", {}, [
        h("strong", { text: label("url_type", "none") + ". " }),
        "Busque la referencia ",
        h("span", { className: "reference", text: p.reference || p.process_id }),
        " de " + (p.entity || "la entidad") + " en el portal.",
      ]),
      h("div", { className: "link-row action-row" }, [
        documentsButton,
        copyButton,
        h("a", { className: "button button-secondary", href: PORTAL_SEARCH_URL, target: "_blank", rel: "noopener noreferrer", text: "Ir al portal" }),
      ]),
      copyStatus,
    ]);
  }

  function renderDetails(p) {
    const codes = (p.unspsc_codes || []).join(", ");
    return h("details", { className: "details" }, [
      h("summary", { text: "Descripción y más datos" }),
      p.description ? h("p", { className: "description", text: p.description }) : h("p", { className: "help", text: "Sin descripción." }),
      h("dl", { className: "facts facts-more" }, [
        fact("Referencia", p.reference),
        fact("Identificador", p.process_id),
        fact("Fase", p.phase),
        fact("Estado", p.status),
        fact("Tipo de contrato", p.contract_type),
        fact("Publicación", p.published_at ? formatDateTime(p.published_at) : null),
        fact("Última publicación", p.last_published_at ? formatDateTime(p.last_published_at) : null),
        fact("Códigos UNSPSC", codes),
        fact("Adjudicatario", p.awarded_supplier),
        fact("Valor adjudicado", typeof p.awarded_value === "number" && p.awarded_value > 0 ? moneyFormat.format(p.awarded_value) : null),
        fact("NIT entidad", p.entity_tax_id),
      ]),
    ]);
  }

  // --- Ver documentos -------------------------------------------------------

  function documentIcon() {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "20");
    svg.setAttribute("height", "20");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    svg.setAttribute("class", "icon");
    for (const d of DOCUMENT_ICON_PATHS) {
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("d", d);
      svg.appendChild(path);
    }
    return svg;
  }

  /** Botón "Ver documentos" y su panel; el botón va en la fila del enlace principal. */
  function renderDocuments(p) {
    const text = h("span", { text: "Ver documentos" });
    const panelId = "docs-" + p.process_id.replace(/[^A-Za-z0-9_-]/g, "_");
    const button = h("button", {
      type: "button", className: "button button-docs action-button", "aria-expanded": "false", "aria-controls": panelId,
    }, [documentIcon(), text]);
    const panel = h("div", { className: "documents", id: panelId, hidden: true });
    const status = h("p", { className: "help", "aria-live": "polite" });
    panel.appendChild(status);
    let loaded = false;
    button.addEventListener("click", function () {
      const open = button.getAttribute("aria-expanded") === "true";
      button.setAttribute("aria-expanded", String(!open));
      panel.hidden = open;
      text.textContent = open ? "Ver documentos" : "Ocultar documentos";
      if (!open && !loaded) {
        loaded = true;
        loadDocuments(p, panel, status);
      }
    });
    return { button: button, panel: panel };
  }

  async function loadDocuments(p, panel, status) {
    status.textContent = "Consultando los archivos en datos.gov.co…";
    const datasets = (state.config.document_datasets || []).filter(function (id) { return DATASET_ID.test(id); });
    const where = "proceso = '" + String(p.process_id).replace(/'/g, "''") + "'";
    const params = new URLSearchParams({ $select: DOCUMENT_FIELDS, $where: where, $order: "fecha_carga DESC", $limit: String(DOCUMENT_LIMIT) });
    const results = await Promise.allSettled(datasets.map(function (id) {
      return fetchJson(DATOS_RESOURCE_URL + id + ".json?" + params.toString());
    }));
    const failed = results.filter(function (r) { return r.status === "rejected"; });
    const rows = results.filter(function (r) { return r.status === "fulfilled" && Array.isArray(r.value); })
      .flatMap(function (r) { return r.value; });
    if (failed.length === results.length && results.length) {
      status.textContent = "No se pudo consultar los archivos (" + (failed[0].reason && failed[0].reason.message || "error") +
        "). El resto de la página sigue funcionando; intente de nuevo más tarde o busque en el portal.";
      return;
    }
    const documents = rows.map(function (row) {
      const rank = M.documentRank(row.nombre_archivo, state.priorityPatterns);
      return {
        name: row.nombre_archivo || "(sin nombre)",
        type: row.extensi_n || "",
        size: Number(row.tamanno_archivo),
        uploaded: row.fecha_carga || "",
        id: Number(row.id_documento) || 0,
        url: X.safeSecopUrl(row.url_descarga_documento && row.url_descarga_documento.url),
        rank: rank < 0 ? Infinity : rank,
      };
    });
    documents.sort(function (a, b) {
      return a.rank - b.rank || (a.uploaded < b.uploaded ? 1 : a.uploaded > b.uploaded ? -1 : 0) || b.id - a.id;
    });
    let message = documents.length
      ? plural(documents.length, "archivo", "archivos") + ". Primero los que suelen servir para decidir."
      : "datos.gov.co no tiene archivos de este proceso. Estos datos llegan con varios días de atraso; revise el portal del SECOP II.";
    if (failed.length) message += " Una de las consultas falló, así que puede faltar algún archivo.";
    status.textContent = message;
    if (!documents.length) return;
    const list = h("ul", { className: "document-list" });
    for (const doc of documents) {
      const meta = [doc.type.toUpperCase(), formatSize(doc.size), doc.uploaded ? "cargado el " + doc.uploaded.slice(0, 10) : ""].filter(Boolean).join(" · ");
      list.appendChild(h("li", {}, [
        h("span", { className: "document-name", text: doc.name }),
        doc.rank !== Infinity ? badge("Útil para decidir", "useful") : null,
        h("span", { className: "document-meta", text: meta }),
        doc.url
          ? h("a", { href: doc.url, target: "_blank", rel: "noopener noreferrer", text: "Descargar" })
          : h("span", { className: "help", text: "Sin enlace válido" }),
      ]));
    }
    panel.appendChild(list);
  }

  function formatSize(bytes) {
    if (!isFinite(bytes) || bytes <= 0) return "";
    if (bytes < 1024 * 1024) return integerFormat.format(Math.max(1, Math.round(bytes / 1024))) + " KB";
    return new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 }).format(bytes / (1024 * 1024)) + " MB";
  }

  // --- Excel de los resultados filtrados -------------------------------------

  function loadScript(src) {
    return new Promise(function (resolve, reject) {
      if (window.ExcelJS) return resolve();
      const script = document.createElement("script");
      script.src = src;
      script.onload = function () { resolve(); };
      script.onerror = function () { reject(new Error("no se pudo cargar " + src)); };
      document.head.appendChild(script);
    });
  }

  async function downloadFiltered() {
    const button = byId("download-filtered");
    const status = byId("download-status");
    if (!state.filtered.length) {
      status.textContent = "No hay resultados para descargar.";
      return;
    }
    button.disabled = true;
    status.textContent = "Preparando el Excel de " + plural(state.filtered.length, "proceso", "procesos") + "…";
    try {
      await loadScript(EXCELJS_SRC);
      const processes = state.filtered.map(function (p) {
        const copy = Object.assign({}, p);
        delete copy._index;
        delete copy._deadline;
        return copy;
      });
      const workbook = X.buildWorkbook(window.ExcelJS, {
        processes: processes,
        config: state.config,
        info: {
          generatedAt: state.live ? state.live.searchedAt : state.payload.generated_at,
          sourceLastModified: state.live ? null : state.payload.source && state.payload.source.source_last_modified,
          latestPublishedAt: state.live ? state.live.latestPublishedAt : state.status.latest_published_at,
          filters: describeFilters(state.filters, state.query, state.excludeQuery, state.excludedCount),
        },
      });
      const buffer = await workbook.xlsx.writeBuffer();
      const blob = new Blob([buffer], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
      const url = URL.createObjectURL(blob);
      const link = h("a", { href: url, download: "secop-resultados-" + colombiaDate(new Date()) + ".xlsx" });
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
      status.textContent = "Listo: Excel con " + plural(processes.length, "proceso", "procesos") + ".";
    } catch (error) {
      status.textContent = "No se pudo preparar el Excel: " + (error && error.message ? error.message : String(error));
    } finally {
      button.disabled = false;
    }
  }

  /** AAAA-MM-DD en hora de Colombia (no UTC: de noche sería el día siguiente). */
  function colombiaDate(date) {
    return isoDateFormat.format(date);
  }

  // Solo para pruebas en el navegador: estado de solo lectura.
  window.SecopApp = {
    get loadedAt() { return state.loadedAt; },
    get resultCount() { return state.filtered.length; },
    get resultIds() { return state.filtered.map(function (p) { return p.process_id; }); },
    get excludedCount() { return state.excludedCount; },
    colombiaDate: colombiaDate,
  };

  load();
})();
