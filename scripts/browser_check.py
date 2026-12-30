"""Check the page in a real browser with real data (tasks 4 and 5).

Opens the page in Microsoft Edge (Playwright, headless) at 360 px and 1280 px
and checks: loading (also with each data file blocked), the first result in
view without scrolling (1280x720 and 360x740), the size of "Ver documentos",
every filter including "Excluir palabras" (result counts compared with a count
made here in Python with the same rules), "Ver documentos" (also with the API
down), copying the reference, the three downloads (the filtered Excel is opened
with openpyxl and compared with the nightly one), the warning for old data,
the Colombia date in the Excel name, keyboard access, horizontal overflow and
the time until the page can be used. Screenshots go to ``docs/reports/img/``.

By default it serves ``site/`` locally and needs the five data files in
``site/data/``. With ``--url`` it checks a published page instead; then
``--data-dir`` must hold the same five files, downloaded from that page, and
``--network`` also measures the bytes transferred on the first and second
visit, compression, and loading on a simulated phone network.

Only on the owner's computer: ``pip install playwright==1.49.1`` in the
``secop`` environment (Edge is already installed on Windows).

    PYTHONPATH=src python scripts/browser_check.py --output <results.json>
    PYTHONPATH=src python scripts/browser_check.py --url https://.../ --data-dir <folder> --network --prefix task-05-public --output <results.json>
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import gzip
import hashlib
import http.server
import json
import re
import tempfile
import threading
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import openpyxl
from playwright.sync_api import Page, expect, sync_playwright

from secop.matching import match_exclude, match_free_text, normalize_text, parse_exclude_text, parse_free_text

REPO = Path(__file__).resolve().parents[1]
SITE = REPO / "site"
IMAGES = REPO / "docs" / "reports" / "img"
# Viewports of SPEC section 6: the first result must be in view at these sizes.
VIEWPORTS = {360: 740, 1280: 720}
STATUS_KEYS = ("open", "no_deadline", "closed")
NO_MODALITY = "Sin modalidad informada"
SETTLE_MS = 450  # text filters wait 200 ms before applying
COLOMBIA = dt.timezone(dt.timedelta(hours=-5))
# Chrome DevTools presets ("Slow 4G" and "Fast 4G"), in bytes per second.
NETWORKS = {
    "slow_4g": {"latency": 150, "downloadThroughput": 1.6 * 1024 * 1024 / 8 * 0.9, "uploadThroughput": 750 * 1024 / 8 * 0.9},
    "fast_4g": {"latency": 60, "downloadThroughput": 9 * 1024 * 1024 / 8 * 0.9, "uploadThroughput": 1.5 * 1024 * 1024 / 8 * 0.9},
}


# --- Local server ---------------------------------------------------------------


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:
        pass


class PagesLikeHandler(QuietHandler):
    """Serves like GitHub Pages does (measured on the public page): gzip for
    text files, ``Cache-Control: max-age=600``, ETag and 304 on revalidation.
    Used to simulate a phone network without the real connection's speed."""

    COMPRESSED = {".html", ".js", ".css", ".json", ".csv"}
    _cache: dict[Path, tuple[bytes, bytes, str]] = {}

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        path = Path(self.translate_path(self.path.split("?")[0]))
        if path.is_dir():
            path = path / "index.html"
        if not path.is_file():
            self.send_error(404)
            return
        if path not in self._cache:
            raw = path.read_bytes()
            self._cache[path] = (raw, gzip.compress(raw, 6), f'W/"{hashlib.md5(raw).hexdigest()}"')
        raw, packed, etag = self._cache[path]
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "max-age=600")
            self.end_headers()
            return
        use_gzip = path.suffix in self.COMPRESSED and "gzip" in (self.headers.get("Accept-Encoding") or "")
        body = packed if use_gzip else raw
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=600")
        self.send_header("ETag", etag)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(body)


def serve(directory: Path, pages_like: bool = False) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(PagesLikeHandler if pages_like else QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


# --- Expected counts, computed in Python ------------------------------------------


class Expected:
    """Same filter rules as site/app.js, on processes.json."""

    def __init__(self, data: Path, loaded_at_ms: float) -> None:
        self.data = data
        self.config = json.loads((data / "config.json").read_text(encoding="utf-8"))
        payload = json.loads((data / "processes.json").read_text(encoding="utf-8"))
        self.generated_at = payload["generated_at"]
        now = dt.datetime.fromtimestamp(loaded_at_ms / 1000, dt.timezone.utc)
        self.labels = self.config["columns"]["labels"]
        self.processes = []
        self.recalculated = set()
        for p in payload["processes"]:
            p = dict(p)
            if p["deadline_status"] == "open" and dt.datetime.fromisoformat(p["deadline_at"]) <= now:
                p["deadline_status"] = "closed"
                self.recalculated.add(p["process_id"])
            p["_fields"] = [normalize_text(p[k]) for k in ("title", "description", "entity", "reference")]
            p["_index"] = len(self.processes)
            self.processes.append(p)
        # Same order as the page: open by nearest deadline, then no deadline, then closed.
        order = {key: rank for rank, key in enumerate(STATUS_KEYS)}
        self.processes.sort(key=lambda p: (
            order[p["deadline_status"]],
            p["deadline_at"] if p["deadline_status"] == "open" else "",
            p["_index"],
        ))

    def link_label(self, p: dict[str, Any]) -> str:
        return self.labels["url_type"][p["url_type"] if p["url"] else "none"]

    def ids(self, f: dict[str, Any]) -> list[str]:
        return self.ids_and_excluded(f)[0]

    def ids_and_excluded(self, f: dict[str, Any]) -> tuple[list[str], int]:
        tokens = parse_free_text(f.get("text", ""), self.config["synonyms"], f.get("use_synonyms", True))
        excluded_tokens = parse_exclude_text(f.get("exclude", ""))
        statuses = f.get("deadline_status", STATUS_KEYS)
        record_types = f.get("record_type", tuple(self.labels["record_type"]))
        result, excluded = [], 0
        for p in self.processes:
            if f.get("saved") and f["saved"] not in p["matched_searches"]:
                continue
            if p["deadline_status"] not in statuses or p["record_type"] not in record_types:
                continue
            if f.get("department") and p["department"] != f["department"]:
                continue
            if f.get("modality") and p["modality"] != f["modality"]:
                continue
            if f.get("link") and self.link_label(p) != f["link"]:
                continue
            low, high = f.get("price_min"), f.get("price_max")
            if low is not None or high is not None:
                price = p["base_price"]
                if not isinstance(price, (int, float)):
                    continue
                if (low is not None and price < low) or (high is not None and price > high):
                    continue
            if not _in_range(p["deadline_at"], f.get("deadline_from"), f.get("deadline_to")):
                continue
            if not _in_range(p["published_at"], f.get("published_from"), f.get("published_to")):
                continue
            if tokens and not match_free_text(tokens, p["_fields"]):
                continue
            if excluded_tokens and match_exclude(excluded_tokens, p["_fields"][:2]):
                excluded += 1
                continue
            result.append(p["process_id"])
        return result, excluded


def _in_range(value: str | None, start: str | None, end: str | None) -> bool:
    if not start and not end:
        return True
    if not value:
        return False
    day = value[:10]
    return (not start or day >= start) and (not end or day <= end)


# --- Driving the page --------------------------------------------------------------


READY_TIMEOUT_MS = 180_000


def wait_ready(page: Page) -> None:
    page.wait_for_selector("html[data-ready=true]", timeout=READY_TIMEOUT_MS)


def ready_ms(page: Page) -> float:
    return page.evaluate("performance.getEntriesByName('secop-ready')[0].startTime")


def open_filter_panel(page: Page) -> None:
    """On a phone the filters (except the free text) are folded under "Filtros"."""
    toggle = page.locator("#filters-toggle")
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
        toggle.click()


def open_more_filters(page: Page) -> None:
    if not page.evaluate("document.getElementById('more-filters').open"):
        page.click("#more-filters > summary")


def set_filters(page: Page, f: dict[str, Any]) -> None:
    open_filter_panel(page)
    page.click("#clear-filters")
    if "text" in f:
        page.fill("#q", f["text"])
    if "exclude" in f:
        page.fill("#exclude", f["exclude"])
    if f.get("use_synonyms") is False:
        page.uncheck("#use-synonyms")
    if f.get("saved"):
        page.select_option("#saved-search", f["saved"])
    if "deadline_status" in f:
        for key in STATUS_KEYS:
            page.set_checked(f"#deadline_status-{key}", key in f["deadline_status"])
    more = {"record_type", "department", "modality", "link", "price_min", "price_max",
            "deadline_from", "deadline_to", "published_from", "published_to"}
    if more & set(f):
        open_more_filters(page)
    if "record_type" in f:
        for key in ("tender", "information_request", "undetermined"):
            page.set_checked(f"#record_type-{key}", key in f["record_type"])
    for key, selector in (("department", "#department"), ("modality", "#modality"), ("link", "#link-type")):
        if f.get(key):
            page.select_option(selector, f[key])
    for key, selector in (("price_min", "#price-min"), ("price_max", "#price-max")):
        if f.get(key) is not None:
            page.fill(selector, str(f[key]))
    for key in ("deadline_from", "deadline_to", "published_from", "published_to"):
        if f.get(key):
            page.fill("#" + key.replace("_", "-"), f[key])
    page.wait_for_timeout(SETTLE_MS)


def clear_filters(page: Page) -> None:
    open_filter_panel(page)
    page.click("#clear-filters")
    page.wait_for_timeout(SETTLE_MS)


def page_count(page: Page) -> int:
    return page.evaluate("window.SecopApp.resultCount")


def scenarios(expected: Expected, today: str) -> list[tuple[str, dict[str, Any]]]:
    config = expected.config
    departments: dict[str, int] = {}
    for p in expected.processes:
        if p["department"]:
            departments[p["department"]] = departments.get(p["department"], 0) + 1
    top_department = max(departments, key=departments.get)
    in_week = (dt.date.fromisoformat(today) + dt.timedelta(days=7)).isoformat()
    first = config["searches"][0]["id"]
    items: list[tuple[str, dict[str, Any]]] = [("sin filtros", {})]
    for search in config["searches"]:
        items.append((f"búsqueda guardada: {search['name']}", {"saved": search["id"]}))
    for text in ("acueducto", "\"agua potable\"", "deslizamientos", "ptap", "movimientos en masa", "raquira acued"):
        items.append((f"texto: {text}", {"text": text}))
    items.append(("texto: deslizamientos, sin sinónimos", {"text": "deslizamientos", "use_synonyms": False}))
    for word in ("construccion", "construcción", "CONSTRUCCIÓN", "construcción (tilde combinada)"):
        items.append((f"excluir: {word}", {"exclude": word.split(" (")[0]}))
    items.append(("excluir: construccion, en la primera búsqueda guardada", {"saved": first, "exclude": "construccion"}))
    items.append(("excluir: dos palabras (construccion, interventoria)", {"exclude": "construccion, interventoria"}))
    items.append(("excluir: frase sin comillas (construcción de vías)", {"exclude": "construcción de vías"}))
    items.append(("excluir: frase \"agua potable\"", {"exclude": "\"agua potable\""}))
    items.append(("texto y exclusión iguales: acueducto", {"text": "acueducto", "exclude": "acueducto"}))
    items.append(("excluir solo lo escrito: texto deslizamientos, excluir deslizamientos", {"text": "deslizamientos", "exclude": "deslizamientos"}))
    for key in STATUS_KEYS:
        items.append((f"vigencia: solo {expected.labels['deadline_status'][key]}", {"deadline_status": [key]}))
    items.append(("tipo de registro: ocultar solicitudes de información", {"record_type": ["tender", "undetermined"]}))
    items.append((f"departamento: {top_department}", {"department": top_department}))
    items.append((f"modalidad: {NO_MODALITY}", {"modality": NO_MODALITY}))
    for link in dict.fromkeys(expected.labels["url_type"].values()):
        items.append((f"enlace: {link}", {"link": link}))
    items.append(("cuantía desde 0 (deja fuera los procesos sin cuantía)", {"price_min": 0}))
    items.append(("cuantía desde 100.000.000", {"price_min": 100_000_000}))
    items.append(("cuantía hasta 50.000.000", {"price_max": 50_000_000}))
    items.append(("cuantía entre 10 y 20 millones", {"price_min": 10_000_000, "price_max": 20_000_000}))
    items.append((f"cierre entre {today} y {in_week}", {"deadline_from": today, "deadline_to": in_week}))
    items.append(("publicación del 1 al 15 de diciembre de 2026", {"published_from": "2026-12-01", "published_to": "2026-12-15"}))
    items.append(("combinado: búsqueda + vigentes + texto + exclusión",
                  {"saved": first, "deadline_status": ["open", "no_deadline"], "text": "estudio", "exclude": "construccion"}))
    return items


def check_filters(page: Page, expected: Expected, today: str) -> list[dict[str, Any]]:
    results = []
    for name, f in scenarios(expected, today):
        set_filters(page, f)
        got = page_count(page)
        want, excluded = expected.ids_and_excluded(f)
        row: dict[str, Any] = {"filter": name, "page": got, "python": len(want), "ok": got == len(want)}
        if f.get("exclude"):
            page_excluded = page.evaluate("window.SecopApp.excludedCount")
            note = page.inner_text("#exclude-note-text")
            row.update({"excluded_page": page_excluded, "excluded_python": excluded, "note": note,
                        "ok": row["ok"] and page_excluded == excluded})
        results.append(row)
    clear_filters(page)
    return results


def check_exclude_clear(page: Page, expected: Expected) -> dict[str, Any]:
    """"Quitar exclusión" with one click, and "Limpiar filtros" also clears it."""
    set_filters(page, {"text": "acueducto", "exclude": "construccion"})
    page.click("#exclude-clear")
    page.wait_for_timeout(SETTLE_MS)
    after_remove = {"exclude_value": page.input_value("#exclude"), "text_kept": page.input_value("#q"),
                    "count": page_count(page), "python": len(expected.ids({"text": "acueducto"})),
                    "note_hidden": page.locator("#exclude-note").is_hidden()}
    set_filters(page, {"exclude": "construccion"})
    clear_filters(page)
    return {"quitar_exclusion": after_remove, "limpiar_filtros_clears_exclude": page.input_value("#exclude") == ""}


def box(page: Page, selector: str) -> dict[str, float] | None:
    return page.evaluate(
        """(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect();
                    return {top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height}; }""",
        selector,
    )


def check_first_view(page: Page, width: int) -> dict[str, Any]:
    """SPEC section 6: on opening, the first result's title is in view."""
    page.evaluate("window.scrollTo(0, 0)")
    viewport = page.viewport_size
    title = box(page, "#result-list > li:first-child .result-title")
    docs = box(page, "#result-list > li:first-child .button-docs")
    return {
        "viewport": f"{viewport['width']}x{viewport['height']}",
        "first_title_top": round(title["top"]),
        "first_title_bottom": round(title["bottom"]),
        "first_title_in_view": 0 <= title["top"] and title["bottom"] <= viewport["height"],
        "ver_documentos_top": round(docs["top"]),
        "ver_documentos_in_view": docs["bottom"] <= viewport["height"],
        "filters_toggle_visible": page.locator("#filters-toggle").is_visible(),
        "exclude_visible_without_opening": page.locator("#exclude").is_visible(),
        "download_button_visible": page.locator("#download-toggle").is_visible(),
    }


def check_buttons(page: Page, width: int) -> dict[str, Any]:
    """"Ver documentos" as big as the main link, accent colour, icon; stacked on a phone."""
    card = "#result-list > li:has(.action-row a.button-primary)"
    data = page.evaluate(
        """(card) => {
             const li = document.querySelector(card);
             const link = li.querySelector('.action-row a.button-primary');
             const docs = li.querySelector('.action-row .button-docs');
             const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
             const probe = document.createElement('span'); probe.style.color = accent; document.body.appendChild(probe);
             const accentRgb = getComputedStyle(probe).color; probe.remove();
             const s = (e) => { const c = getComputedStyle(e), r = e.getBoundingClientRect();
               return {font_size: c.fontSize, height: r.height, width: r.width, min_width: c.minWidth, top: r.top, bottom: r.bottom,
                       color: c.color, border_color: c.borderTopColor, border_width: c.borderTopWidth}; };
             return {link: s(link), docs: s(docs), accent: accentRgb, icon: !!docs.querySelector('svg'),
                     same_parent: link.parentElement === docs.parentElement,
                     row_width: link.parentElement.getBoundingClientRect().width};
           }""",
        card,
    )
    link, docs = data["link"], data["docs"]
    result = {
        **data,
        "same_font_size": link["font_size"] == docs["font_size"],
        "same_height": abs(link["height"] - docs["height"]) < 0.5,
        "same_min_width": link["min_width"] == docs["min_width"],
        "at_least_44px": docs["height"] >= 44,
        "accent_border_and_text": docs["color"] == data["accent"] and docs["border_color"] == data["accent"],
    }
    if width < 560:
        result["stacked_full_width"] = (docs["top"] >= link["bottom"] and abs(link["width"] - data["row_width"]) < 1
                                        and abs(docs["width"] - data["row_width"]) < 1)
    else:
        result["same_row"] = abs(link["top"] - docs["top"]) < 1
    return result


def check_documents(page: Page, expected: Expected) -> dict[str, Any]:
    set_filters(page, {"link": expected.labels["url_type"]["document"]})
    card = page.locator("#result-list > li").first
    process_id = card.locator(".facts-more .fact", has_text="Identificador").locator("dd").text_content()
    chosen = next(p for p in expected.processes if p["process_id"] == process_id)
    card.get_by_role("button", name="Ver documentos").click()
    status = card.locator(".documents p.help").first
    expect(status).not_to_have_text(re.compile("^Consultando"), timeout=60_000)
    items = card.locator(".document-list li")
    names = items.locator(".document-name").all_inner_texts()
    hrefs = items.locator("a").evaluate_all("els => els.map(e => e.href)")
    bad = [h for h in hrefs if not (urlparse(h).hostname or "").endswith("secop.gov.co")]
    card.scroll_into_view_if_needed()
    # The files themselves are not downloaded here: the portal's firewall
    # answers 403 to the automated browser. The owner checks them by hand.
    return {
        "process_id": process_id,
        "status_text": status.inner_text(),
        "api_answered": not status.inner_text().startswith("No se pudo consultar"),
        "files": len(names),
        "first_file": names[0] if names else None,
        "pipeline_document": chosen["document_name"],
        "first_is_pipeline_choice": bool(names) and names[0] == chosen["document_name"],
        "links": len(hrefs),
        "links_outside_secop": bad,
    }


def check_documents_api_down(page: Page) -> dict[str, Any]:
    page.route("https://www.datos.gov.co/**", lambda route: route.abort())
    clear_filters(page)
    card = page.locator("#result-list > li").nth(1)
    card.get_by_role("button", name="Ver documentos").click()
    status = card.locator(".documents p.help").first
    expect(status).not_to_have_text(re.compile("^Consultando"), timeout=60_000)
    text = status.inner_text()
    page.unroute("https://www.datos.gov.co/**")
    page.fill("#q", "a")
    page.wait_for_timeout(SETTLE_MS)
    still_works = page_count(page) > 0
    clear_filters(page)
    return {"message": text, "says_failed": text.startswith("No se pudo consultar"), "page_still_filters": still_works}


def check_copy(page: Page, expected: Expected) -> dict[str, Any]:
    set_filters(page, {"link": expected.labels["url_type"]["none"]})
    card = page.locator("#result-list > li").first
    reference = card.locator(".no-link .reference").inner_text()
    card.get_by_role("button", name="Copiar referencia").click()
    page.wait_for_timeout(200)
    clipboard = page.evaluate("navigator.clipboard.readText()")
    return {"reference": reference, "clipboard": clipboard, "ok": clipboard == reference,
            "message": card.locator(".no-link [aria-live]").inner_text()}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def open_download_menu(page: Page) -> None:
    if page.get_attribute("#download-toggle", "aria-expanded") != "true":
        page.click("#download-toggle")


def check_downloads(page: Page, expected: Expected, folder: Path, width: int) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for label, source in (("Excel (.xlsx)", "processes.xlsx"), ("CSV", "processes.csv")):
        open_download_menu(page)
        with page.expect_download() as info:
            page.get_by_role("link", name=label).click()
        target = folder / f"{width}-{info.value.suggested_filename}"
        info.value.save_as(target)
        result[source] = {"same_bytes_as_nightly": sha256(target) == sha256(expected.data / source),
                          "bytes": target.stat().st_size}

    search = expected.config["searches"][0]
    f = {"saved": search["id"], "exclude": "construccion"}
    set_filters(page, f)
    open_download_menu(page)
    with page.expect_download(timeout=120_000) as info:
        page.click("#download-filtered")
    target = folder / f"{width}-filtered-{info.value.suggested_filename}"
    info.value.save_as(target)
    today = dt.datetime.now(COLOMBIA).date().isoformat()
    result["filtered"] = compare_filtered_excel(target, expected, f)
    result["filtered"]["file_name"] = info.value.suggested_filename
    result["filtered"]["file_name_has_colombia_date"] = info.value.suggested_filename == f"secop-resultados-{today}.xlsx"
    result["filtered"]["status_text"] = page.inner_text("#download-status")
    page.keyboard.press("Escape")
    clear_filters(page)
    return result


def compare_filtered_excel(path: Path, expected: Expected, f: dict[str, Any]) -> dict[str, Any]:
    browser = openpyxl.load_workbook(path)
    nightly = openpyxl.load_workbook(expected.data / "processes.xlsx")
    b, n = browser["Procesos"], nightly["Procesos"]
    headers_b = [c.value for c in b[1]]
    headers_n = [c.value for c in n[1]]
    id_col = headers_n.index("Identificador")
    status_col = headers_n.index("Vigencia")
    price_col = headers_n.index("Cuantía (COP)")
    nightly_rows = {row[id_col].value: row for row in n.iter_rows(min_row=2)}
    cell = lambda c: (c.value, c.data_type, c.hyperlink.target if c.hyperlink else None)
    ids, differences, recalculated, empty_price = [], [], 0, 0
    for row in b.iter_rows(min_row=2):
        process_id = row[id_col].value
        ids.append(process_id)
        empty_price += row[price_col].value is None
        other = nightly_rows[process_id]
        for index, (x, y) in enumerate(zip(row, other)):
            if cell(x) == cell(y):
                continue
            if index == status_col and process_id in expected.recalculated:
                recalculated += 1
                continue
            differences.append((process_id, headers_n[index], cell(x), cell(y)))
    validations = lambda s: sorted((v.type, v.formula1) for v in s.data_validations.dataValidation)
    info = {r[0].value: r[1].value for r in browser["Información"].iter_rows(min_row=3) if r[0].value}
    zero_prices = sum(1 for row in b.iter_rows(min_row=2) if row[price_col].value == 0)
    want = expected.ids(f)
    return {
        "rows": len(ids),
        "python_rows": len(want),
        "same_ids_and_order": ids == want,
        "same_headers": headers_b == headers_n,
        "cell_differences": differences[:10],
        "cell_difference_count": len(differences),
        "status_recalculated_cells": recalculated,
        "empty_price_cells": empty_price,
        "zero_price_cells": zero_prices,
        "frozen": b.freeze_panes,
        "autofilter": b.auto_filter.ref,
        "dropdowns_same_as_nightly": validations(b) == validations(n),
        "info_filters": info.get("Filtros aplicados"),
        "info_mentions_exclusion": "Excluir palabras" in str(info.get("Filtros aplicados")),
        "info_rows": info.get("Procesos"),
        "info_user_columns_note": info.get("Columnas Marca, Prioridad y Notas"),
    }


def check_keyboard(page: Page) -> dict[str, Any]:
    page.goto(page.url)
    wait_ready(page)
    order = []
    for _ in range(4):
        page.keyboard.press("Tab")
        order.append(page.evaluate("document.activeElement.id || document.activeElement.className"))
        if order[-1] == "q":
            break
    page.keyboard.type("acueducto")
    page.wait_for_timeout(SETTLE_MS)
    typed = page_count(page)
    page.keyboard.press("Tab")
    after_q = page.evaluate("document.activeElement.id")
    page.keyboard.press("Space")
    page.wait_for_timeout(SETTLE_MS)
    toggled = page.evaluate("document.getElementById('use-synonyms').checked")
    page.focus("#download-toggle")
    page.keyboard.press("Enter")
    menu_opened = page.locator("#download-panel").is_visible()
    page.keyboard.press("Escape")
    menu_closed = page.locator("#download-panel").is_hidden()
    unlabeled = page.evaluate(
        """Array.from(document.querySelectorAll('input, select, textarea'))
             .filter(e => e.type !== 'hidden' && !(e.labels && e.labels.length) && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby'))
             .map(e => e.id || e.name)"""
    )
    clear_filters(page)
    return {
        "tab_order_to_text": order, "results_after_typing": typed, "tab_after_text": after_q,
        "space_toggles_synonyms_off": toggled is False, "download_menu_enter_opens": menu_opened,
        "download_menu_escape_closes": menu_closed, "controls_without_label": unlabeled,
    }


def check_stale_warning(browser, url: str, generated_at: str) -> dict[str, Any]:
    """The page warns when the last update is more than 48 hours old."""
    generated = dt.datetime.fromisoformat(generated_at)
    result = {}
    for hours in (47, 49):
        context = browser.new_context(viewport={"width": 360, "height": VIEWPORTS[360]}, locale="es-CO")
        page = context.new_page()
        page.clock.set_fixed_time(generated + dt.timedelta(hours=hours))
        page.goto(url)
        wait_ready(page)
        warning = page.locator("#stale-warning")
        result[f"{hours}_hours"] = {"visible": warning.is_visible(), "text": warning.inner_text() if warning.is_visible() else ""}
        context.close()
    return result


def horizontal_overflow(page: Page) -> int:
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def new_context(browser, width: int, **extra: Any):
    return browser.new_context(
        viewport={"width": width, "height": VIEWPORTS[width]},
        device_scale_factor=2 if width == 360 else 1,
        is_mobile=width == 360,
        has_touch=width == 360,
        locale="es-CO",
        **extra,
    )


def measure_load(browser, url: str, width: int, cpu_rate: int, screenshot: Path | None, dark: bool = False) -> dict[str, Any]:
    context = new_context(browser, width, color_scheme="dark" if dark else "light")
    page = context.new_page()
    if cpu_rate > 1:
        session = context.new_cdp_session(page)
        session.send("Emulation.setCPUThrottlingRate", {"rate": cpu_rate})
    page.goto(url)
    wait_ready(page)
    timing = page.evaluate(
        """(() => { const n = performance.getEntriesByType('navigation')[0];
                    return {dom_content_loaded: n.domContentLoadedEventEnd, load: n.loadEventEnd}; })()"""
    )
    result = {"width": width, "cpu_slowdown": cpu_rate, "dark": dark, "ready_ms": round(ready_ms(page)),
              **{k: round(v) for k, v in timing.items()}, "overflow_px": horizontal_overflow(page)}
    if screenshot:
        page.screenshot(path=str(screenshot))
    context.close()
    return result


RESOURCES_JS = """() => performance.getEntriesByType('navigation').concat(performance.getEntriesByType('resource'))
  .map(e => ({name: e.name, transfer: e.transferSize, encoded: e.encodedBodySize, decoded: e.decodedBodySize,
              status: e.responseStatus || null}))"""


def visit(page: Page, url: str, encodings: dict[str, str]) -> dict[str, Any]:
    def on_response(response):
        if response.url.startswith(url):
            encodings[response.url] = f"{response.status} {response.headers.get('content-encoding', '-')}"

    page.on("response", on_response)
    page.goto(url)
    wait_ready(page)
    resources = page.evaluate(RESOURCES_JS)
    own = [r for r in resources if r["name"].startswith(url)]
    return {
        "ready_ms": round(ready_ms(page)),
        "transferred_bytes": sum(r["transfer"] for r in own),
        "files": {r["name"][len(url):] or "index.html": {k: r[k] for k in ("transfer", "encoded", "decoded", "status")} for r in own},
    }


def measure_network(browser, url: str, phones: bool) -> dict[str, Any]:
    """Bytes on the first and second visit (same browser cache), compression,
    and, with ``phones``, loading on simulated phone networks with a 4x
    slower CPU."""
    result: dict[str, Any] = {"url": url}
    context = new_context(browser, 1280)
    encodings: dict[str, str] = {}
    result["first_visit"] = visit(context.new_page(), url, encodings)
    result["first_visit_headers"] = dict(encodings)
    encodings.clear()
    result["second_visit"] = visit(context.new_page(), url, encodings)
    result["second_visit_headers"] = dict(encodings)
    context.close()
    for name, conditions in NETWORKS.items() if phones else ():
        context = new_context(browser, 360)
        page = context.new_page()
        session = context.new_cdp_session(page)
        session.send("Network.enable")
        session.send("Network.emulateNetworkConditions", {"offline": False, **conditions})
        session.send("Emulation.setCPUThrottlingRate", {"rate": 4})
        page.goto(url)
        wait_ready(page)
        result[f"phone_{name}_cpu4x"] = {"ready_ms": round(ready_ms(page)), "network": conditions}
        context.close()
    return result


def check_load_failure(browser, url: str) -> dict[str, Any]:
    """Block each data file in turn: the page must say so and hide the filters."""
    result: dict[str, Any] = {}
    for name in ("config.json", "status.json", "processes.json"):
        page = browser.new_page(viewport={"width": 360, "height": VIEWPORTS[360]})
        page.route(f"**/data/{name}", lambda route: route.abort())
        page.goto(url)
        error_box = page.locator("#load-error")
        expect(error_box).to_be_visible(timeout=30_000)
        result[name] = {
            "message": error_box.inner_text().replace("\n", " "),
            "filters_hidden": page.locator("#filters-section").is_hidden(),
            "download_button_hidden": page.locator("#download-toggle").is_hidden(),
        }
        page.close()
    return result


def close_quietly(browser) -> None:
    """Closing can crash the Playwright driver after downloads; results are already saved."""
    try:
        browser.close()
    except Exception as error:  # noqa: BLE001
        print("browser close:", str(error).splitlines()[0])


def run(output: Path, url: str | None, data: Path, prefix: str, network: bool) -> dict[str, Any]:
    server = None
    if url is None:
        server, url = serve(SITE)
    IMAGES.mkdir(parents=True, exist_ok=True)
    image = lambda name: IMAGES / f"{prefix}-{name}.png"
    results: dict[str, Any] = {"url": url, "checked_at": dt.datetime.now(COLOMBIA).isoformat(timespec="seconds")}
    save = lambda: output.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        results["browser"] = browser.version
        results["load"] = [
            measure_load(browser, url, 1280, 1, image("load-1280")),
            measure_load(browser, url, 360, 1, image("load-360")),
            measure_load(browser, url, 360, 4, None),
            measure_load(browser, url, 360, 1, image("load-360-dark"), dark=True),
        ]
        results["load_failure"] = check_load_failure(browser, url)
        generated_at = json.loads((data / "processes.json").read_text(encoding="utf-8"))["generated_at"]
        results["stale_warning"] = check_stale_warning(browser, url, generated_at)
        if network:
            results["network"] = measure_network(browser, url, phones=False)
            # Phone networks on a local server that serves like Pages: the real
            # connection may be slower than the simulated one.
            local, local_url = serve(SITE, pages_like=True)
            results["network_simulated"] = measure_network(browser, local_url, phones=True)
            local.shutdown()
        save()
        close_quietly(browser)
    for width in VIEWPORTS:
        # One Playwright driver per width, so a crash on close cannot stop the next one.
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = new_context(browser, width, accept_downloads=True)
            context.grant_permissions(["clipboard-read", "clipboard-write"], origin=url.rstrip("/"))
            page = context.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(url)
            wait_ready(page)
            loaded_at = page.evaluate("window.SecopApp.loadedAt")
            expected = Expected(data, loaded_at)
            today = dt.datetime.fromtimestamp(loaded_at / 1000, COLOMBIA).date().isoformat()
            section: dict[str, Any] = {"overflow_px": horizontal_overflow(page), "console_errors_on_load": list(errors)}
            section["first_view"] = check_first_view(page, width)
            section["buttons"] = check_buttons(page, width)
            page.locator("#result-list > li").first.screenshot(path=str(image(f"card-{width}")))
            section["colombia_date_at_22h_bogota"] = page.evaluate("SecopApp.colombiaDate(new Date('2026-12-23T03:30:00Z'))")
            section["filters"] = check_filters(page, expected, today)
            section["exclude_clear"] = check_exclude_clear(page, expected)
            if width == 360:
                open_filter_panel(page)
                page.fill("#exclude", "construccion")
                page.wait_for_timeout(SETTLE_MS)
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=str(image("filters-360")))
                clear_filters(page)
            section["documents"] = check_documents(page, expected)
            page.screenshot(path=str(image(f"documents-{width}")))
            section["documents_api_down"] = check_documents_api_down(page)
            section["copy_reference"] = check_copy(page, expected)
            section["downloads"] = check_downloads(page, expected, Path(tmp), width)
            if width == 1280:
                set_filters(page, {"text": "acueducto", "exclude": "construccion"})
                open_download_menu(page)
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=str(image("menu-1280")))
                page.keyboard.press("Escape")
            section["keyboard"] = check_keyboard(page)
            section["overflow_px_after"] = horizontal_overflow(page)
            # The "API down" check aborts requests on purpose; those errors are expected.
            section["console_errors"] = errors
            results[f"width_{width}"] = section
            save()
            close_quietly(browser)
    if server:
        server.shutdown()
    save()
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--url", help="published page to check instead of serving site/ locally")
    parser.add_argument("--data-dir", type=Path, default=SITE / "data", help="the five data files behind the page")
    parser.add_argument("--prefix", default="task-05-local", help="screenshot name prefix")
    parser.add_argument("--network", action="store_true", help="also measure transfer, compression and phone networks")
    parser.add_argument("--ready-timeout", type=int, default=180, help="seconds to wait for the data on each load")
    args = parser.parse_args()
    global READY_TIMEOUT_MS
    READY_TIMEOUT_MS = args.ready_timeout * 1000
    url = args.url if args.url is None or args.url.endswith("/") else args.url + "/"
    results = run(args.output, url, args.data_dir, args.prefix, args.network)
    for key in ("width_360", "width_1280"):
        section = results[key]
        failed = [r for r in section["filters"] if not r["ok"]]
        print(key, "filters:", len(section["filters"]), "failed:", failed)
        print(key, "first view:", section["first_view"])
    print(json.dumps(results["load"], indent=1))


if __name__ == "__main__":
    main()
