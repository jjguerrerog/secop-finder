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
    normalized: null,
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
    state.processes = state.payload.processes.map(function (process, index) {
      const deadline = instant(process.deadline_at);
      let status = process.deadline_status;
      if (status === "open" && deadline && deadline.getTime() <= now) status = "closed";
      return Object.assign({}, process, { deadline_status: status, _index: index, _deadline: deadline });
    });
    state.processes.sort(function (a, b) {
      const rank = STATUS_ORDER[a.deadline_status] - STATUS_ORDER[b.deadline_status];
      if (rank) return rank;
      if (a.deadline_status === "open") {
        const diff = a._deadline.getTime() - b._deadline.getTime();
        if (diff) return diff;
      }
      return a._index - b._index;
    });
  }

  function normalizedFields() {
    if (!state.normalized) {
      state.normalized = new Map();
      for (const p of state.processes) {
        state.normalized.set(p, [p.title, p.description, p.entity, p.reference].map(M.normalizeText));
      }
    }
    return state.normalized;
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

  function buildControls() {
    const labels = state.config.columns.labels;
    addOptions(byId("saved-search"), state.config.searches.map(function (s) { return { value: s.id, text: s.name }; }));
    addChecks(byId("deadline-status-group"), "deadline_status",
      Object.keys(STATUS_ORDER).map(function (key) { return { value: key, text: labels.deadline_status[key] }; }));
    addChecks(byId("record-type-group"), "record_type",
      Object.keys(labels.record_type).map(function (key) { return { value: key, text: labels.record_type[key] }; }));
    addOptions(byId("department"), distinct("department").map(function (v) { return { value: v, text: v }; }));
    addOptions(byId("modality"), distinct("modality").map(function (v) { return { value: v, text: v }; }));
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

    byId("data-dates").textContent =
      "Datos del " + formatDateTime(state.payload.generated_at) +
      " · publicación más reciente incluida: " + formatDateTime(state.status.latest_published_at) +
      " (hora de Colombia)";
    renderStaleWarning();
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

  function matchesFilters(p, f, query, fields) {
    if (f.savedSearch && p.matched_searches.indexOf(f.savedSearch) < 0) return false;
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
    const fields = query.tokens.length || excludeQuery.tokens.length ? normalizedFields() : null;
    state.filters = f;
    state.query = query;
    state.excludeQuery = excludeQuery;
    const filtered = [];
    let excluded = 0;
    for (const p of state.processes) {
      if (!matchesFilters(p, f, query, fields)) continue;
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
    if (f.savedSearch) parts.push("Búsqueda guardada: " + state.searchNames.get(f.savedSearch));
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
    return parts.join("; ") + ". Vigencia recalculada al abrir la página: " + dateTimeFormat.format(new Date(state.loadedAt)) + " (hora de Colombia).";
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
          generatedAt: state.payload.generated_at,
          sourceLastModified: state.payload.source && state.payload.source.source_last_modified,
          latestPublishedAt: state.status.latest_published_at,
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
    get excludedCount() { return state.excludedCount; },
    colombiaDate: colombiaDate,
  };

  load();
})();
