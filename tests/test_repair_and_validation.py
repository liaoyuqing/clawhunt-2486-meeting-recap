from __future__ import annotations

import pytest

from app.contracts import (
    SECTION_HEADINGS,
    SECTION_KEYS,
    SUMMARY_MAX,
    TITLE_MAX,
)
from app.errors import GatewayOutputInvalid, RecapOutputLeak
from app.gateway import MockGateway


def _sections(body="本节内容来自公开素材。"):
    return [
        {"key": key, "heading": SECTION_HEADINGS[key], "body": body}
        for key in SECTION_KEYS
    ]


def test_long_title_and_summary_are_capped(build_service, sample_drafts):
    def builder(envelope):
        return {
            "title": "会" * 100,
            "summary": "记" * 200,
            "sections": _sections(),
            "quote_cards": [],
            "photo_suggestions": ["现场全景"],
        }

    service, _ = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    assert len(record.output.title) == TITLE_MAX
    assert len(record.output.summary) == SUMMARY_MAX
    codes = {issue.code for issue in record.lint_issues}
    assert {"TITLE_TRIMMED", "SUMMARY_TRIMMED"}.issubset(codes)


def test_sections_are_canonical_and_empty_ones_are_filled(build_service, sample_drafts):
    def builder(envelope):
        return {
            "title": "2026 秋季会员开放日回顾",
            "summary": "会员企业把合作放到线下谈。",
            "sections": [
                {
                    "key": "activity_review",
                    "heading": "现场情况",
                    "body": "到场会员企业 63 家。",
                }
            ],
            "quote_cards": [],
            "photo_suggestions": ["主会场全景"],
        }

    service, _ = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    assert [section.key for section in record.output.sections] == list(SECTION_KEYS)
    assert [section.heading for section in record.output.sections] == [
        SECTION_HEADINGS[key] for key in SECTION_KEYS
    ]
    codes = {issue.code for issue in record.lint_issues}
    assert {"SECTION_HEADING_FIXED", "SECTION_FILLED"}.issubset(codes)


def test_quote_cards_are_limited_to_three(build_service, sample_drafts):
    def builder(envelope):
        return {
            "title": "2026 秋季会员开放日回顾",
            "summary": "会员企业把合作放到线下谈。",
            "sections": _sections(),
            "quote_cards": [
                {
                    "text": "引述" + str(index),
                    "speaker_id": "spk-01",
                    "speaker_label": "林致远",
                    "attributed": True,
                    "source_segment_id": "seg-01",
                }
                for index in range(5)
            ],
            "photo_suggestions": ["主会场全景"],
        }

    service, _ = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    assert len(record.output.quote_cards) == 3
    assert any(issue.code == "QUOTE_OVERFLOW" for issue in record.lint_issues)


def test_amount_wording_is_removed(build_service, sample_drafts):
    def builder(envelope):
        return {
            "title": "2026 秋季会员开放日回顾",
            "summary": "本次活动总费用 12.8 万元，人均 320 元。",
            "sections": _sections(),
            "quote_cards": [],
            "photo_suggestions": ["主会场全景"],
        }

    service, _ = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    assert "万元" not in record.output.summary
    assert "320 元" not in record.output.summary
    assert "（金额略）" in record.output.summary
    assert any(issue.code == "AMOUNT_TEXT_REMOVED" for issue in record.lint_issues)


def test_confidential_text_in_output_fails_closed(build_service, sample_drafts):
    def builder(envelope):
        return {
            "title": "2026 秋季会员开放日回顾",
            "summary": "闭门圆桌达成一致：联合采购折扣不得低于七二折。",
            "sections": _sections(),
            "quote_cards": [],
            "photo_suggestions": ["主会场全景"],
        }

    service, _ = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    with pytest.raises(RecapOutputLeak):
        service.create(draft.id)
    assert service.recaps.list() == []


def test_non_object_gateway_output_is_rejected(build_service, sample_drafts):
    def builder(envelope):
        return ["not", "an", "object"]

    service, _ = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    with pytest.raises(GatewayOutputInvalid):
        service.create(draft.id)
    assert service.recaps.list() == []
