from __future__ import annotations

import json

from app.gateway import HttpGateway

LEAD_MARKERS = ("云栈科技", "禾序设计")
ACTION_MARKERS = ("场地租赁报价单", "折扣底线，提交经营会确认")


def walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_keys(child)


def test_source_draft_really_has_internal_fields(sample_drafts):
    draft = sample_drafts["2026-11-members-open-day"]
    assert len(draft.resource_leads) == 2
    assert len(draft.action_items) == 2
    assert "云栈科技" in [lead.company_alias for lead in draft.resource_leads]


def test_request_has_no_internal_field_keys(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    service.create(draft.id)

    keys = set(walk_keys(gateway.requests[0]))
    assert "resource_leads" not in keys
    assert "action_items" not in keys
    kinds = {item["kind"] for item in gateway.requests[0]["payload"]["items"]}
    assert kinds == {"summary_point", "quote"}


def test_request_has_no_internal_text(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    service.create(draft.id)

    request_text = json.dumps(gateway.requests[0], ensure_ascii=False)
    for marker in LEAD_MARKERS + ACTION_MARKERS:
        assert marker not in request_text


def test_http_body_has_no_internal_text(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    service.create(draft.id)
    body_text = json.dumps(
        HttpGateway.build_http_body(gateway.requests[0]), ensure_ascii=False
    )

    for marker in LEAD_MARKERS + ACTION_MARKERS:
        assert marker not in body_text
    assert "resource_leads" not in body_text
    assert "action_items" not in body_text
