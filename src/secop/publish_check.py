"""Checks before publishing to GitHub Pages (SPEC section 8).

``refresh.yml`` runs this after the pipeline and before the Pages artifact is
uploaded. If any check fails the command exits with 1, nothing is uploaded and
the version already published stays online.

- The five data files must exist and not be empty.
- ``rows_received`` in the new ``status.json`` must be at least 80% of the
  ``rows_received`` in the ``status.json`` that is published now. Exactly 80%
  passes.
- The published ``status.json`` is read over HTTP. A 404 means this is the
  first publication, so the row check is skipped. Any other error (network,
  another HTTP status, unreadable JSON, a missing count) stops the publication.

    python -m secop.publish_check --output site/data --published-status-url <url>

The network call goes through ``fetch``, so the tests run without network.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger("secop.publish_check")

REQUIRED_FILES = ("processes.json", "processes.xlsx", "processes.csv", "config.json", "status.json")
MIN_ROW_RATIO = 0.8
ROWS_KEY = "rows_received"
TIMEOUT_SECONDS = 60
HTTP_NOT_FOUND = 404
HTTP_OK = 200


class PublishCheckError(Exception):
    """The published status could not be read: do not publish."""


@dataclass(frozen=True)
class HttpResult:
    """What the check needs from an HTTP answer."""

    status_code: int
    text: str


Fetch = Callable[[str], HttpResult]


@dataclass
class CheckResult:
    ok: bool
    messages: list[str] = field(default_factory=list)
    previous_rows: int | None = None
    new_rows: int | None = None
    first_publication: bool = False


def fetch_with_requests(url: str) -> HttpResult:
    """GET ``url`` without cache. Network errors raise :class:`PublishCheckError`."""
    try:
        response = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"Cache-Control": "no-cache"})
    except requests.RequestException as error:
        raise PublishCheckError(f"could not read {url}: {error}") from error
    return HttpResult(response.status_code, response.text)


def missing_files(output_dir: Path) -> list[str]:
    """Names of the required files that are missing or empty."""
    return [
        name
        for name in REQUIRED_FILES
        if not (output_dir / name).is_file() or (output_dir / name).stat().st_size == 0
    ]


def _rows(status: Any, where: str) -> int:
    rows = status.get(ROWS_KEY) if isinstance(status, dict) else None
    if not isinstance(rows, int) or isinstance(rows, bool) or rows < 0:
        raise PublishCheckError(f"{where} has no valid '{ROWS_KEY}'")
    return rows


def published_rows(url: str, fetch: Fetch | None = None) -> int | None:
    """``rows_received`` of the published ``status.json``; ``None`` on a 404
    (first publication). Any other problem raises :class:`PublishCheckError`."""
    answer = (fetch or fetch_with_requests)(url)
    if answer.status_code == HTTP_NOT_FOUND:
        return None
    if answer.status_code != HTTP_OK:
        raise PublishCheckError(f"{url} answered HTTP {answer.status_code}")
    try:
        status = json.loads(answer.text)
    except ValueError as error:
        raise PublishCheckError(f"{url} is not valid JSON: {error}") from error
    return _rows(status, url)


def enough_rows(new_rows: int, previous_rows: int | None, min_ratio: float = MIN_ROW_RATIO) -> bool:
    """At least ``min_ratio`` of the published rows. Exactly the ratio passes.
    Integer arithmetic, so 80% of 10 is exactly 8."""
    if previous_rows is None:
        return True
    # Fraction("0.8") is exactly 4/5; the float 0.8 is not.
    ratio = Fraction(str(min_ratio))
    return new_rows * ratio.denominator >= previous_rows * ratio.numerator


def run_checks(output_dir: Path, status_url: str, fetch: Fetch | None = None) -> CheckResult:
    result = CheckResult(ok=True)
    missing = missing_files(output_dir)
    if missing:
        result.ok = False
        result.messages.append("Missing or empty files: " + ", ".join(missing))
        return result
    try:
        result.new_rows = _rows(json.loads((output_dir / "status.json").read_text(encoding="utf-8")), "new status.json")
    except (ValueError, PublishCheckError) as error:
        result.ok = False
        result.messages.append(f"New status.json is not usable: {error}")
        return result
    try:
        result.previous_rows = published_rows(status_url, fetch)
    except PublishCheckError as error:
        result.ok = False
        result.messages.append(f"Published status.json could not be read, not publishing: {error}")
        return result
    if result.previous_rows is None:
        result.first_publication = True
        result.messages.append("Published status.json answered 404: first publication, row check skipped.")
    elif not enough_rows(result.new_rows, result.previous_rows):
        result.ok = False
        result.messages.append(
            f"Rows received {result.new_rows} are less than {MIN_ROW_RATIO:.0%} of the published "
            f"{result.previous_rows}: not publishing."
        )
    else:
        result.messages.append(
            f"Rows received {result.new_rows}; published {result.previous_rows} "
            f"({result.new_rows / result.previous_rows:.1%})."
        )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="secop.publish_check", description="Comprobaciones antes de publicar")
    parser.add_argument("--output", type=Path, required=True, help="Carpeta con los cinco archivos nuevos")
    parser.add_argument("--published-status-url", required=True, help="status.json publicado ahora")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    result = run_checks(args.output, args.published_status_url)
    for message in result.messages:
        (logger.info if result.ok else logger.error)(message)
    logger.info("Publish checks %s", "passed" if result.ok else "FAILED")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
