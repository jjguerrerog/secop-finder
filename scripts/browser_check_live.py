"""Check "Buscar en todo el SECOP" in a real browser (task 6, part C).

Uses Microsoft Edge (Playwright, headless) against ``site/`` served locally.
The datos.gov.co API is simulated with the rows of
``tests/fixtures/secop_rows.json``, so it uses no internet data. With
``--real`` it only makes one real query, for the screenshots.

    PYTHONPATH=src python scripts/browser_check_live.py --width 1280 --output <results.json>
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path
from typing import Any

import openpyxl
from playwright.sync_api import Browser, Page, sync_playwright

from browser_check import (
    IMAGES, REPO, SETTLE_MS, SITE, VIEWPORTS, close_quietly, horizontal_overflow, new_context, open_download_menu, open_filter_panel, page_count, serve, wait_ready,
)
from browser_check_searches import failures, fill_form, open_page, submit

API = re.compile(r"https://www\.datos\.gov\.co/")
CORS = {"Access-Control-Allow-Origin": "*"}


def fixture_rows() -> list[dict[str, Any]]:
    groups = json.loads((REPO / "tests" / "fixtures" / "secop_rows.json").read_text(encoding="utf-8"))["groups"]
    return list({row["id_del_proceso"]: row for group in groups.values() for row in group}.values())


class FakeApi:
    """Answers every request of the page to datos.gov.co, by ``mode``."""

    def __init__(self, page: Page) -> None:
        self.mode = "rows"
        self.rows = fixture_rows()
        self.queries: list[str] = []
        page.route(API, self.handle)

    def handle(self, route) -> None:
        self.queries.append(route.request.url)
        if self.mode == "down":
            route.abort()
        elif self.mode == "hang":
            pass  # never answered: the page has to cancel
        elif self.mode == "error":
            route.fulfill(status=400, headers=CORS, json={"error": True, "message": "bad query"})
        else:
            route.fulfill(status=200, headers=CORS, json=[] if self.mode == "empty" else self.rows)


def run_live(page: Page, wait: bool = True) -> None:
    """Open the dialog from the first visible button and start."""
    page.locator(".open-live:visible").first.click()
    page.click("#live-start")
    if wait:
        # Polled from here: the page's CSP does not allow wait_for_function.
        for _ in range(900):
            if page.locator("#live-dialog").is_hidden() or page.inner_text("#live-status").startswith("No se pudo"):
                break
            page.wait_for_timeout(100)
        page.wait_for_timeout(100)


def filter_state(page: Page) -> dict[str, Any]:
    return page.evaluate("""Object.fromEntries(Array.from(document.querySelectorAll('#filters input, #filters select'))
        .map(e => [e.id, e.type === 'checkbox' ? e.checked : e.value]))""")


def check_real(browser: Browser, url: str, width: int, image) -> dict[str, Any]:
    """One real query, on its own: the driver can crash after a download."""
    errors: list[str] = []
    context = new_context(browser, width)
    page = open_page(context, url, errors)
    page.fill("#q", "hidrología")
    page.wait_for_timeout(SETTLE_MS)
    run_live(page)
    if image:
        page.evaluate("document.getElementById('live-note').scrollIntoView({block: 'center'})")
        page.screenshot(path=str(image(f"live-{width}")))
    result = {"note": page.inner_text("#live-note-text"), "count": page_count(page), "some": page_count(page) > 0, "console_errors": errors}
    context.close()
    return result


def check_width(browser: Browser, url: str, width: int) -> dict[str, Any]:
    errors: list[str] = []
    r: dict[str, Any] = {}
    context = new_context(browser, width, accept_downloads=True)
    page = open_page(context, url, errors)
    api = FakeApi(page)
    base = page_count(page)

    page.locator("#portal-box .open-live").click()
    r["nothing_to_search_is_explained"] = page.is_disabled("#live-start") and "Escriba palabras" in page.inner_text("#live-what")
    r["default_since"] = page.input_value("#live-since") == "2025-01-01"
    r["overflow_dialog"] = page.evaluate("(() => { const d = document.getElementById('live-dialog'); return d.scrollWidth - d.clientWidth; })()")
    page.click("#live-cancel")
    r["no_request_before_click"] = not api.queries

    open_filter_panel(page)
    page.fill("#q", "hidráulico")
    page.fill("#exclude", "canal antropico")
    page.set_checked("#deadline_status-no_deadline", False)
    page.wait_for_timeout(SETTLE_MS)
    before, count_before = filter_state(page), page_count(page)

    for mode in ("down", "error"):
        api.mode = mode
        run_live(page)
        message = page.inner_text("#live-status")
        page.click("#live-cancel")
        r[f"api_{mode}"] = {"message": message, "says_failed": message.startswith("No se pudo buscar"), "base_kept": page_count(page) == count_before,
                            "no_live_note": page.locator("#live-note").is_hidden()}
    api.mode = "hang"
    run_live(page, wait=False)
    page.wait_for_timeout(200)
    r["progress_visible"] = page.locator("#live-progress").is_visible() and "Consultando" in page.inner_text("#live-status")
    page.click("#live-cancel")
    page.wait_for_timeout(200)
    r["cancel_keeps_base"] = page.locator("#live-dialog").is_hidden() and page_count(page) == count_before and page.locator("#live-note").is_hidden()

    api.mode = "rows"
    run_live(page)
    note = page.inner_text("#live-note-text")
    live_count = page_count(page)
    r["live"] = {"note": note, "count": live_count, "some": live_count > 0, "says_live": note.startswith("Resultados en vivo"),
                 "dates": "Consulta en vivo" in page.inner_text("#data-dates"), "overflow": horizontal_overflow(page)}
    texts = page.locator("#result-list .result").all_inner_texts()
    r["live_only_matches"] = bool(texts) and all("canal antropico" not in t.lower() for t in texts)
    page.fill("#exclude", "")
    page.set_checked("#deadline_status-no_deadline", True)
    page.wait_for_timeout(SETTLE_MS)
    r["filters_work_on_live"] = page_count(page) >= live_count and "ocultan" not in page.inner_text("#live-note-text")
    all_live = page_count(page)
    page.fill("#q", "hidráulico zzz")
    page.wait_for_timeout(SETTLE_MS)
    r["changed_words_are_warned"] = "Consulte de nuevo" in page.inner_text("#live-note-text")
    page.fill("#q", "hidráulico")
    page.wait_for_timeout(SETTLE_MS)
    page.locator("#result-list .button-docs").first.click()
    page.wait_for_timeout(300)
    r["documents_asked"] = "proceso" in api.queries[-1] and "p6dx-8zbt" not in api.queries[-1]
    with tempfile.TemporaryDirectory() as tmp:
        open_download_menu(page)
        with page.expect_download(timeout=60_000) as info:
            page.click("#download-filtered")
        target = Path(tmp) / "live.xlsx"
        info.value.save_as(target)
        book = openpyxl.load_workbook(target)
        details = {row[0].value: row[1].value for row in book["Información"].iter_rows(min_row=3) if row[0].value}
        r["excel"] = {"rows_match": book["Procesos"].max_row - 1 == all_live, "filters": details["Filtros aplicados"],
                      "says_live": "Consulta en vivo" in details["Filtros aplicados"]}
        book.close()
    page.keyboard.press("Escape")
    page.click("#live-back")
    r["back_restores_filters"] = filter_state(page) == before and page_count(page) == count_before
    r["back_restores_dates"] = page.inner_text("#data-dates").startswith("Datos del")

    api.mode = "empty"
    run_live(page)
    r["zero_rows"] = {"note": page.inner_text("#live-note-text"), "clear": "no se encontró ninguno" in page.inner_text("#live-note-text")}
    page.click("#live-back")

    api.mode = "rows"
    api.rows = [{**api.rows[0], "id_del_portafolio": f"P{i}", "id_del_proceso": f"R{i}", "nombre_del_procedimiento": f"Hidráulico {i}",
                 "descripci_n_del_procedimiento": "x"} for i in range(1200)]
    run_live(page)
    note = page.inner_text("#live-note-text")
    r["over_1000"] = {"warned": "Hay más de 1.000 filas" in note, "shown": "1.000 procesos" in note}
    page.click("#live-back")

    # An own search: the query is made with its words, and its exclusions apply.
    api.rows = fixture_rows()
    page.click("#clear-filters")
    page.click("#create-search")
    fill_form(page, name="Propia", include="acueducto*", exclude="interventoria*")
    submit(page)
    r["own_search_offers_live"] = page.locator("#search-live").is_visible()
    api.queries.clear()
    run_live(page)
    texts = page.locator("#result-list .result").all_inner_texts()
    r["own_search_live"] = {"asked": any("ACUEDUCTO" in q for q in api.queries), "count": page_count(page), "some": page_count(page) > 0,
                            "excluded": all("interventor" not in t.lower() for t in texts)}
    page.click("#live-back")
    page.click("#clear-filters")
    r["base_complete_at_the_end"] = page_count(page) == base
    context.close()
    # Aborted and 400 answers are caused on purpose and logged by the browser.
    r["console_errors"] = [e for e in errors if "Failed to load resource" not in e]
    return r


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, choices=list(VIEWPORTS), required=True)
    parser.add_argument("--prefix", help="save screenshots with this name prefix (with --real)")
    parser.add_argument("--real", action="store_true", help="only make one real query")
    args = parser.parse_args()
    image = (lambda name: IMAGES / f"{args.prefix}-{name}.png") if args.prefix else None
    server, url = serve(SITE)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        result = check_real(browser, url, args.width, image) if args.real else check_width(browser, url, args.width)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        close_quietly(browser)
    server.shutdown()
    print(args.width, "failures:", failures(result))


if __name__ == "__main__":
    main()
