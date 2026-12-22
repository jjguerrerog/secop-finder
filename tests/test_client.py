"""Socrata client without network: a fake session replays responses."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
import requests

from secop.client import (
    RowCountMismatchError,
    SocrataClient,
    SocrataError,
    build_where_clause,
    check_row_count,
)


class FakeResponse:
    def __init__(self, status_code: int, payload: Any = None, headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = str(payload)

    def json(self) -> Any:
        return self._payload


class FakeSession:
    """Returns queued responses (or raises queued exceptions) and records calls."""

    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, str]] = []

    def get(self, url: str, params: dict[str, str], headers: dict[str, str], timeout: float) -> FakeResponse:
        self.calls.append(dict(params))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_client(responses: list[Any], **kwargs: Any) -> tuple[SocrataClient, FakeSession, list[float]]:
    session = FakeSession(responses)
    waits: list[float] = []
    client = SocrataClient(session=session, sleep=waits.append, backoff_seconds=1, **kwargs)
    return client, session, waits


def test_where_clause_matches_spec() -> None:
    where = build_where_clause(
        dt.date(2025, 1, 1),
        ["Contratación régimen especial", "Contratación directa"],
        dt.datetime(2026, 12, 22, 6, 0, 0),
    )
    assert where == (
        "modalidad_de_contratacion not in ('Contratación régimen especial', 'Contratación directa')"
        " AND (fecha_de_publicacion_del >= '2025-01-01T00:00:00'"
        " OR fecha_de_recepcion_de > '2026-12-22T06:00:00')"
    )


def test_where_clause_escapes_quotes() -> None:
    where = build_where_clause(dt.date(2025, 1, 1), ["O'Neil"], dt.datetime(2026, 1, 1))
    assert "'O''Neil'" in where


def test_retries_429_5xx_and_network_errors_with_growing_waits() -> None:
    client, session, waits = make_client(
        [
            FakeResponse(429),
            FakeResponse(503),
            requests.ConnectionError("reset"),
            FakeResponse(200, [{"count": "42"}]),
        ]
    )
    assert client.count_rows("x") == 42
    assert waits == [1, 2, 4]
    assert len(session.calls) == 4


def test_retry_after_header_is_honored() -> None:
    client, _, waits = make_client([FakeResponse(429, headers={"Retry-After": "7"}), FakeResponse(200, [{"count": "1"}])])
    client.count_rows("x")
    assert waits == [7]


def test_gives_up_after_max_retries() -> None:
    client, session, _ = make_client([FakeResponse(500)] * 3, max_retries=2)
    with pytest.raises(SocrataError, match="Giving up after 3 attempts"):
        client.count_rows("x")
    assert len(session.calls) == 3


def test_client_errors_are_not_retried() -> None:
    client, session, _ = make_client([FakeResponse(400, {"message": "bad query"})])
    with pytest.raises(SocrataError, match="HTTP 400"):
        client.count_rows("x")
    assert len(session.calls) == 1


def test_pages_use_stable_order_and_stop_on_short_page() -> None:
    client, session, _ = make_client(
        [
            FakeResponse(200, [{"id": 1}, {"id": 2}]),
            FakeResponse(200, [{"id": 3}, {"id": 4}]),
            FakeResponse(200, [{"id": 5}]),
        ]
    )
    pages = list(client.iter_pages("w", columns=["id"], page_size=2))
    assert pages == [[{"id": 1}, {"id": 2}], [{"id": 3}, {"id": 4}], [{"id": 5}]]
    assert [c["$offset"] for c in session.calls] == ["0", "2", "4"]
    assert all(c["$order"] == ":id" and c["$limit"] == "2" for c in session.calls)


def test_pages_stop_on_empty_page() -> None:
    client, session, _ = make_client([FakeResponse(200, [{"id": 1}]), FakeResponse(200, [])])
    assert list(client.iter_pages("w", columns=["id"], page_size=1)) == [[{"id": 1}]]
    assert len(session.calls) == 2


def test_page_cache_avoids_second_download(tmp_path) -> None:
    client, _, _ = make_client([FakeResponse(200, [{"id": 1}])])
    first = list(client.iter_pages("w", columns=["id"], page_size=5, cache_dir=tmp_path))
    offline, session, _ = make_client([])
    second = list(offline.iter_pages("w", columns=["id"], page_size=5, cache_dir=tmp_path))
    assert first == second == [[{"id": 1}]]
    assert session.calls == []


def test_app_token_header() -> None:
    client, _, _ = make_client([], app_token="abc")
    assert client.headers["X-App-Token"] == "abc"


@pytest.mark.parametrize(("expected", "received"), [(1000, 1000), (1000, 995), (1000, 1005), (0, 0)])
def test_row_count_within_tolerance(expected: int, received: int) -> None:
    check_row_count(expected, received)


@pytest.mark.parametrize(("expected", "received"), [(1000, 994), (1000, 1006), (0, 3)])
def test_row_count_outside_tolerance_fails(expected: int, received: int) -> None:
    with pytest.raises(RowCountMismatchError):
        check_row_count(expected, received)
