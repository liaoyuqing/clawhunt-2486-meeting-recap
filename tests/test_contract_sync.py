from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from app import contracts

ROOT = Path(__file__).resolve().parents[1]


def _schema():
    return json.loads((ROOT / contracts.SCHEMA_PATH).read_text(encoding="utf-8"))


def valid_document(title="2026 秋季会员开放日回顾"):
    return {
        "title": title,
        "summary": "会员企业把合作放到线下谈，现场形成可跟进的公开需求。",
        "sections": [
            {
                "key": key,
                "heading": contracts.SECTION_HEADINGS[key],
                "body": "本节内容来自公开素材。",
            }
            for key in contracts.SECTION_KEYS
        ],
        "quote_cards": [
            {
                "text": "园区的价值不在工位，而在隔壁坐着谁",
                "speaker_id": "spk-02",
                "speaker_label": contracts.ANON_LABEL,
                "attributed": False,
                "source_segment_id": "seg-02",
            }
        ],
        "photo_suggestions": ["主会场全景"],
    }


def test_schema_limits_match_contract_constants():
    props = _schema()["properties"]
    card_props = props["quote_cards"]["items"]["properties"]
    assert props["title"]["maxLength"] == contracts.TITLE_MAX
    assert props["summary"]["maxLength"] == contracts.SUMMARY_MAX
    assert props["quote_cards"]["maxItems"] == contracts.QUOTE_MAX_CARDS
    assert card_props["text"]["maxLength"] == contracts.QUOTE_TEXT_MAX
    assert props["photo_suggestions"]["maxItems"] == contracts.PHOTO_MAX_ITEMS
    assert props["photo_suggestions"]["items"]["maxLength"] == contracts.PHOTO_TEXT_MAX


def test_template_declares_metadata_headings_and_slots():
    template = (ROOT / contracts.TEMPLATE_PATH).read_text(encoding="utf-8")
    assert "feature_code: " + contracts.FEATURE_CODE in template
    assert "schema: " + contracts.SCHEMA_PATH in template
    for heading in contracts.SECTION_HEADINGS.values():
        assert heading in template
    for slot in ("{{PAYLOAD_JSON}}", "{{QUOTE_CANDIDATES_JSON}}", "{{SPEAKER_ALIAS_TABLE}}"):
        assert slot in template
    assert "金额" in template
    assert "64" in template and "120" in template and "60" in template


def test_schema_rejects_overlong_title():
    document = valid_document(title="会" * (contracts.TITLE_MAX + 1))
    errors = list(Draft202012Validator(_schema()).iter_errors(document))
    assert errors


def test_schema_rejects_named_label_when_unattributed():
    document = valid_document()
    document["quote_cards"][0]["speaker_label"] = "周敏"
    errors = list(Draft202012Validator(_schema()).iter_errors(document))
    assert errors


def test_schema_accepts_valid_document():
    Draft202012Validator(_schema()).validate(valid_document())
