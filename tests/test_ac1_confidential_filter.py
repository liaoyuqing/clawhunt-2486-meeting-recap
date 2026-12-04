from __future__ import annotations

import json

from app.gateway import HttpGateway

CONFIDENTIAL_TEXT = "联合采购折扣不得低于七二折"
CONFIDENTIAL_HEADING = "闭门圆桌：定价与合作底线"
CONFIDENTIAL_ONLY_ITEM = "圆桌形成两条内部底线意见"
MIXED_ITEM = "嘉宾普遍认为会员权益需要分层设计"


def test_source_fixture_really_contains_confidential_material(sample_drafts):
    draft = sample_drafts["2026-11-members-open-day"]
    confidential = [segment for segment in draft.segments if segment.confidential]
    assert len(confidential) == 1
    assert CONFIDENTIAL_TEXT in confidential[0].body
    assert any(CONFIDENTIAL_ONLY_ITEM in item.text for item in draft.items)
    assert draft.resource_leads and draft.action_items


def test_gateway_request_excludes_confidential_segment(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    assert len(gateway.requests) == 1
    request_text = json.dumps(gateway.requests[0], ensure_ascii=False)
    for segment in draft.segments:
        if segment.confidential:
            assert segment.body not in request_text
            assert segment.heading not in request_text
    assert CONFIDENTIAL_TEXT not in request_text
    assert CONFIDENTIAL_HEADING not in request_text
    assert "seg-03" not in request_text
    assert "seg-03" in record.redaction.removed_segment_ids
    assert record.redaction.removed_segments == 1


def test_confidential_only_item_dropped_and_mixed_item_kept(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    request_text = json.dumps(gateway.requests[0], ensure_ascii=False)
    assert CONFIDENTIAL_ONLY_ITEM not in request_text
    assert MIXED_ITEM in request_text
    assert "it-04" not in [item["id"] for item in gateway.requests[0]["payload"]["items"]]
    assert "it-05" in [item["id"] for item in gateway.requests[0]["payload"]["items"]]
    assert "it-04" in record.redaction.dropped_item_ids


def test_http_body_sent_to_the_gateway_is_clean(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    service.create(draft.id)
    body = HttpGateway.build_http_body(gateway.requests[0])
    body_text = json.dumps(body, ensure_ascii=False)

    assert CONFIDENTIAL_TEXT not in body_text
    assert CONFIDENTIAL_HEADING not in body_text
    assert "seg-03" not in body_text
