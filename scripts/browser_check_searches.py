"""Check "Mis búsquedas" and "Compartir" in a real browser (task 6, part B).

Uses Microsoft Edge (Playwright, headless) against ``site/`` served locally,
with the data files already in ``site/data/``. Nothing leaves the computer:
requests to other hosts are blocked. Same setup as ``browser_check.py``.

    PYTHONPATH=src python scripts/browser_check_searches.py --width 1280 --output <results.json>
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, sync_playwright

from browser_check import (
    IMAGES, SETTLE_MS, SITE, VIEWPORTS, check_first_view, horizontal_overflow, new_context, open_filter_panel, page_count, serve, wait_ready,
)

STORAGE_KEY = "secop-finder.my-searches"
SCRIPT_NAME = '<script>window.hacked=1</script> «Vías» 🌊'


def open_page(context, url: str, errors: list[str]) -> Page:
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("dialog", lambda d: d.accept())
    page.goto(url)
    wait_ready(page)
    return page


def fill_form(page: Page, **values: str) -> None:
    advanced = {"exclude", "ignore", "synonyms"} & set(values)
    if advanced and not page.evaluate("document.getElementById('advanced').open"):
        page.click("#advanced > summary")
    for key, value in values.items():
        page.fill(f"#search-{key}", value)


def submit(page: Page) -> bool:
    """True if it was saved and the dialog closed."""
    page.click("#search-form button[type=submit]")
    page.wait_for_timeout(SETTLE_MS)
    return page.locator("#search-dialog").is_hidden()


def options(page: Page) -> list[str]:
    return page.locator("#saved-search optgroup[label='Mis búsquedas'] option").all_text_contents()


def share_link(page: Page) -> str:
    page.click("#share")
    link = page.input_value("#text-dialog-value")
    page.click("#text-dialog-close")
    return link


def check_width(browser: Browser, url: str, width: int, image) -> dict[str, Any]:
    errors: list[str] = []
    r: dict[str, Any] = {}
    # First view with the clock at the time of the local data: with older data
    # the "datos viejos" warning takes its own space above the results.
    generated = json.loads((SITE / "data" / "status.json").read_text(encoding="utf-8"))["generated_at"]
    context = new_context(browser, width)
    page = context.new_page()
    page.clock.set_fixed_time(dt.datetime.fromisoformat(generated) + dt.timedelta(hours=1))
    page.goto(url)
    wait_ready(page)
    r["first_view"] = check_first_view(page, width)
    context.close()
    context = new_context(browser, width)
    page = open_page(context, url, errors)
    r["overflow_on_open"] = horizontal_overflow(page)
    base = page_count(page)

    open_filter_panel(page)
    page.click("#create-search")
    r["empty_not_saved"] = not submit(page)
    fill_form(page, name=SCRIPT_NAME, include="puente*, viaducto*, vía férrea", exclude="interventoria*", synonyms="puente*, pontón")
    page.wait_for_timeout(SETTLE_MS)
    r["preview_total"] = page.inner_text("#preview-total")
    r["preview_terms"] = page.locator("#preview-terms li").all_inner_texts()
    r["overflow_form"] = page.evaluate("(() => { const d = document.getElementById('search-dialog'); return d.scrollWidth - d.clientWidth; })()")
    if image:
        fill_form(page, name="Puentes y viaductos")
        page.evaluate("document.getElementById('search-dialog').scrollTop = 0")
        page.screenshot(path=str(image(f"form-{width}")))
        fill_form(page, name=SCRIPT_NAME)
    fill_form(page, synonyms="puente*, pontón\npuente, pasarela")
    r["two_groups_not_saved"] = not submit(page)
    r["two_groups_message"] = page.inner_text("#error-synonyms")
    fill_form(page, synonyms="puente*, pontón")
    r["created"] = submit(page)
    created_count = page_count(page)
    r["preview_equals_results"] = str(created_count) == r["preview_total"].split()[0].replace(".", "")
    r["filtered"] = 0 < created_count < base
    r["name_shown_as_text"] = SCRIPT_NAME in page.inner_text("#search-note-text") and page.evaluate("window.hacked === undefined")
    r["overflow_in_use"] = horizontal_overflow(page)

    page.click("#duplicate-search")
    duplicate_name = page.input_value("#search-name")
    fill_form(page, include="puente*")
    r["duplicated"] = submit(page) and options(page) == [SCRIPT_NAME, duplicate_name]
    page.click("#edit-search")
    fill_form(page, name="Solo puentes")
    r["edited"] = submit(page) and options(page) == [SCRIPT_NAME, "Solo puentes"]
    if image:
        page.locator("#search-note").scroll_into_view_if_needed()
        page.evaluate("document.getElementById('search-note').scrollIntoView({block: 'center'})")
        page.screenshot(path=str(image(f"own-{width}")))
    page.click("#edit-search")
    fill_form(page, name=SCRIPT_NAME.upper())
    r["repeated_name_not_saved"] = not submit(page) and "Ya hay una búsqueda" in page.inner_text("#error-name")
    page.click("#search-cancel")
    page.click("#export-search")
    r["yaml_shown"] = 'name: "Solo puentes"' in page.input_value("#text-dialog-value")
    page.click("#text-dialog-close")

    page.reload()
    wait_ready(page)
    open_filter_panel(page)
    r["kept_after_reload"] = options(page) == [SCRIPT_NAME, "Solo puentes"]
    page.select_option("#saved-search", label="Solo puentes")
    page.click("#delete-search")
    r["deleted"] = options(page) == [SCRIPT_NAME] and page_count(page) == base

    page.select_option("#saved-search", label=SCRIPT_NAME)
    page.fill("#q", "municipio")
    page.set_checked("#deadline_status-closed", False)
    page.wait_for_timeout(SETTLE_MS)
    shared_count = page_count(page)
    link = share_link(page)
    r["link_length"] = len(link)

    other = new_context(browser, width)
    guest = open_page(other, link, errors)
    r["link_same_results_elsewhere"] = page_count(guest) == shared_count
    r["link_text_kept"] = guest.input_value("#q") == "municipio" and not guest.is_checked("#deadline_status-closed")
    r["link_saves_nothing"] = guest.evaluate(f"localStorage.getItem('{STORAGE_KEY}')") is None
    r["link_name_as_text"] = SCRIPT_NAME in guest.inner_text("#search-note-text") and guest.evaluate("window.hacked === undefined")
    guest.click("#save-shared")
    guest.wait_for_timeout(SETTLE_MS)
    open_filter_panel(guest)
    r["link_saved_on_click"] = options(guest) == [SCRIPT_NAME] and "#" not in guest.url and page_count(guest) == shared_count
    # Open the same link again: the saved one with that name stays as it is.
    stored = guest.evaluate(f"localStorage.getItem('{STORAGE_KEY}')")
    guest.goto(link)
    guest.wait_for_timeout(SETTLE_MS)
    r["same_name_not_replaced_on_open"] = guest.evaluate(f"localStorage.getItem('{STORAGE_KEY}')") == stored
    guest.click("#save-shared")
    r["same_name_saved_with_number"] = options(guest) == [SCRIPT_NAME, SCRIPT_NAME + " (2)"]
    for name, fragment in (("damaged", link.split("#")[1][:-7]), ("version", "s=9.AAAA"), ("too_long", "s=1." + "A" * 13000)):
        broken = open_page(other, url + "#" + fragment, errors)
        r[f"link_{name}"] = {"message": broken.inner_text("#link-problem"), "page_works": page_count(broken) == base}
        broken.close()
    other.close()

    page.evaluate(f"localStorage.setItem('{STORAGE_KEY}', '{{broken')")
    page.reload()
    wait_ready(page)
    r["storage_damaged"] = {"message": page.inner_text("#store-problem"), "page_works": page_count(page) == base}
    context.close()

    for name, script in {
        "blocked": "Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('x', 'SecurityError'); }})",
        "full": "Storage.prototype.setItem = function () { throw new DOMException('x', 'QuotaExceededError'); }",
    }.items():
        context = new_context(browser, width)
        context.add_init_script(script)
        page = open_page(context, url, errors)
        works = page_count(page) == base
        open_filter_panel(page)
        page.click("#create-search")
        fill_form(page, name="Temporal", include="puente*")
        r[f"storage_{name}"] = {"saved_in_memory": submit(page) and options(page) == ["Temporal"], "page_works": works,
                                "message": page.inner_text("#store-problem")}
        context.close()
    r["console_errors"] = errors
    return r


def failures(value: Any, path: str = "") -> list[str]:
    if isinstance(value, dict):
        return [f for k, v in value.items() if k not in ("filters_toggle_visible", "exclude_visible_without_opening", "ver_documentos_in_view")
                for f in failures(v, f"{path}.{k}")]
    if value is False or value == "" or (path.endswith("console_errors") and value) or (".overflow" in path and value > 0):
        return [f"{path}: {value!r}"]
    return []


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, choices=list(VIEWPORTS), required=True)
    parser.add_argument("--prefix", help="save screenshots with this name prefix")
    args = parser.parse_args()
    image = (lambda name: IMAGES / f"{args.prefix}-{name}.png") if args.prefix else None
    server, url = serve(SITE)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        result = check_width(browser, url, args.width, image)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()
    server.shutdown()
    print(args.width, "failures:", failures(result))


if __name__ == "__main__":
    main()
