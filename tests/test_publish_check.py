"""Checks before publishing (SPEC section 8), without network."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import requests

from secop import publish_check
from secop.publish_check import (
    REQUIRED_FILES,
    HttpResult,
    PublishCheckError,
    enough_rows,
    main,
    published_rows,
    run_checks,
)

URL = "https://example.invalid/secop/data/status.json"


def write_output(folder: Path, rows: int = 1000, skip: str | None = None) -> Path:
    for name in REQUIRED_FILES:
        if name == skip:
            continue
        content = json.dumps({"rows_received": rows}) if name == "status.json" else "x"
        (folder / name).write_text(content, encoding="utf-8")
    return folder


def answer(status_code: int, body: object = None):
    text = body if isinstance(body, str) else json.dumps(body)
    calls: list[str] = []

    def fetch(url: str) -> HttpResult:
        calls.append(url)
        return HttpResult(status_code, text)

    fetch.calls = calls
    return fetch


def failing_fetch(url: str) -> HttpResult:
    raise PublishCheckError(f"could not read {url}: connection refused")


def test_first_publication_404_skips_row_check(tmp_path: Path) -> None:
    result = run_checks(write_output(tmp_path, rows=1), URL, answer(404, "Not Found"))
    assert result.ok
    assert result.first_publication
    assert result.previous_rows is None
    assert "404" in result.messages[0]


@pytest.mark.parametrize("status_code", [500, 503, 403, 301])
def test_other_http_error_does_not_publish(tmp_path: Path, status_code: int) -> None:
    result = run_checks(write_output(tmp_path), URL, answer(status_code, "error"))
    assert not result.ok
    assert f"HTTP {status_code}" in result.messages[0]


def test_network_error_does_not_publish(tmp_path: Path) -> None:
    result = run_checks(write_output(tmp_path), URL, failing_fetch)
    assert not result.ok
    assert "could not be read" in result.messages[0]


def test_requests_exception_becomes_publish_check_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise requests.ConnectionError("no route to host")

    monkeypatch.setattr(publish_check.requests, "get", boom)
    with pytest.raises(PublishCheckError):
        publish_check.fetch_with_requests(URL)


@pytest.mark.parametrize("body", ["<html>not json</html>", {"other": 1}, {"rows_received": "339955"}, {"rows_received": -1}])
def test_unusable_published_status_does_not_publish(tmp_path: Path, body: object) -> None:
    result = run_checks(write_output(tmp_path), URL, answer(200, body))
    assert not result.ok


def test_fewer_than_80_percent_does_not_publish(tmp_path: Path) -> None:
    result = run_checks(write_output(tmp_path, rows=799), URL, answer(200, {"rows_received": 1000}))
    assert not result.ok
    assert result.new_rows == 799 and result.previous_rows == 1000
    assert "less than 80%" in result.messages[0]


def test_exactly_80_percent_publishes(tmp_path: Path) -> None:
    result = run_checks(write_output(tmp_path, rows=800), URL, answer(200, {"rows_received": 1000}))
    assert result.ok
    assert not result.first_publication


def test_more_rows_than_before_publishes(tmp_path: Path) -> None:
    assert run_checks(write_output(tmp_path, rows=340_000), URL, answer(200, {"rows_received": 339_955})).ok


@pytest.mark.parametrize(
    ("new", "previous", "expected"),
    [(8, 10, True), (7, 10, False), (271_964, 339_955, True), (271_963, 339_955, False), (0, 0, True), (5, None, True)],
)
def test_enough_rows_boundary(new: int, previous: int | None, expected: bool) -> None:
    # 80% of 339.955 is 271.964: that exact number passes, one less does not.
    assert enough_rows(new, previous) is expected


@pytest.mark.parametrize("name", REQUIRED_FILES)
def test_missing_file_does_not_publish(tmp_path: Path, name: str) -> None:
    fetch = answer(200, {"rows_received": 1000})
    result = run_checks(write_output(tmp_path, skip=name), URL, fetch)
    assert not result.ok
    assert name in result.messages[0]
    assert fetch.calls == []  # stops before reading the published status


def test_empty_file_counts_as_missing(tmp_path: Path) -> None:
    write_output(tmp_path)
    (tmp_path / "processes.csv").write_text("", encoding="utf-8")
    result = run_checks(tmp_path, URL, answer(200, {"rows_received": 1000}))
    assert not result.ok
    assert "processes.csv" in result.messages[0]


def test_published_rows_reads_the_count() -> None:
    assert published_rows(URL, answer(200, {"rows_received": 339_955})) == 339_955
    assert published_rows(URL, answer(404, "")) is None


def test_main_exit_codes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_output(tmp_path, rows=100)
    monkeypatch.setattr(publish_check, "fetch_with_requests", answer(200, {"rows_received": 1000}))
    assert main(["--output", str(tmp_path), "--published-status-url", URL]) == 1
    monkeypatch.setattr(publish_check, "fetch_with_requests", answer(404, ""))
    assert main(["--output", str(tmp_path), "--published-status-url", URL]) == 0
