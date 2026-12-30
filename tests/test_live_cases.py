"""Cleaning, deduplication, status and links on the cases shared with
``site/live-search.js`` (SPEC section 6, "Buscar en todo el SECOP")."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from conftest import FIXTURES_DIR, all_fixture_rows
from secop import client, links
from secop.export import serialize_record
from secop.matching import make_search, match_process
from secop.transform import clean_row, compute_deadline_status, compute_record_type, deduplicate, strip_phase_suffixes


def process(rows: list[dict[str, Any]], data: dict[str, Any]) -> list[dict[str, Any]]:
    """The same steps as the pipeline, up to the "other phase" link."""
    searches = [
        make_search(id=s["id"], name=s["name"], include=s["include"], exclude=s["exclude"],
                    ignore_phrases=s["ignore_phrases"], synonyms=data["synonyms"])
        for s in data["searches"]
    ]
    deduplicator = deduplicate(clean_row(row) for row in rows)
    records = list(deduplicator.records.values())
    strip_phase_suffixes(records, [*data["known_phases"], *deduplicator.phase_names])
    links.apply_own_links(records, deduplicator.other_phase_url)
    for record in records:
        record["deadline_status"] = compute_deadline_status(
            record["status"], record["deadline_at"], dt.datetime.fromisoformat(data["now"]))
        record["record_type"] = compute_record_type(record["modality"], data["record_types"])
        record["matched_searches"] = [
            m.search_id for m in match_process(searches, record["title"], record["description"], record["unspsc_codes"])]
    return [serialize_record(record) for record in records]


def _data() -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / "live_cases.json").read_text(encoding="utf-8"))


def test_shared_live_cases() -> None:
    data = _data()
    by_id = {row["id_del_proceso"]: row for row in all_fixture_rows()}
    failures = []
    for case in data["cases"]:
        got = process([{**by_id[r["id"]], **r.get("set", {})} for r in case["rows"]], data)
        partial = [{key: g[key] for key in e} for g, e in zip(got, case["expected"])]
        if len(got) != len(case["expected"]) or partial != case["expected"]:
            failures.append((case["name"], len(got), partial))
    assert not failures


def test_every_fixture_row_gives_the_saved_result() -> None:
    data = _data()
    assert process(all_fixture_rows(), data) == data["all_rows_expected"]


def test_the_page_asks_for_the_same_columns_as_the_pipeline() -> None:
    source = (FIXTURES_DIR.parents[1] / "site" / "live-search.js").read_text(encoding="utf-8")
    block = source.split("const COLUMNS = [", 1)[1].split("]", 1)[0]
    assert tuple(part.strip().strip('"') for part in block.split(",") if part.strip()) == client.SELECTED_COLUMNS
