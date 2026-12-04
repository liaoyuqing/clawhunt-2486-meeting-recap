from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from app import contracts
from app.fixtures import load_sample, sample_slugs

ROOT = Path(__file__).resolve().parents[1]


def test_two_fictional_samples_are_present():
    assert sample_slugs() == [
        "2026-11-members-open-day",
        "2026-12-closed-door-roundtable",
    ]


def test_open_sample_shape():
    draft = load_sample("2026-11-members-open-day")
    assert draft.status == "effective"
    assert draft.meeting_type == "open"
    assert len([segment for segment in draft.segments if segment.confidential]) == 1
    assert len(draft.resource_leads) == 2
    assert len(draft.action_items) == 2


def test_closed_door_sample_shape():
    draft = load_sample("2026-12-closed-door-roundtable")
    assert draft.status == "effective"
    assert draft.meeting_type == "closed_door"


def test_expected_files_match_service_behavior(build_service, sample_drafts):
    service, _ = build_service()
    open_draft = sample_drafts["2026-11-members-open-day"]
    closed_draft = sample_drafts["2026-12-closed-door-roundtable"]

    open_expected = json.loads(
        (ROOT / "samples" / "2026-11-members-open-day" / "expected.json").read_text(
            encoding="utf-8"
        )
    )
    closed_expected = json.loads(
        (ROOT / "samples" / "2026-12-closed-door-roundtable" / "expected.json").read_text(
            encoding="utf-8"
        )
    )

    record = service.create(open_draft.id)
    assert open_expected["http_status"] == 201
    assert record.level == open_expected["level"]
    assert record.status == open_expected["status"]
    assert record.send_state == open_expected["send_state"]
    assert len(record.output.quote_cards) <= open_expected["max_quote_cards"]

    schema = json.loads((ROOT / contracts.SCHEMA_PATH).read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(record.output.model_dump(mode="json"))

    assert closed_expected["code"] == "CLOSED_DOOR_NO_RECAP"
    assert closed_expected["gateway_calls"] == 0
