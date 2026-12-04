from __future__ import annotations

from app.contracts import SECTION_HEADINGS, SECTION_KEYS
from app.gateway import MockGateway

FORBIDDEN_NAME = "周敏"
ALLOWED_NAME = "林致远"
ANON = "一位嘉宾"


def _sections():
    return [
        {"key": key, "heading": SECTION_HEADINGS[key], "body": "本节内容来自公开素材。"}
        for key in SECTION_KEYS
    ]


def test_prompt_hides_forbidden_speaker_name(build_service, sample_drafts):
    service, gateway = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    service.create(draft.id)

    messages = gateway.requests[0]["messages"]
    prompt_text = messages[0]["content"] + messages[1]["content"]
    assert FORBIDDEN_NAME not in prompt_text
    assert ALLOWED_NAME in prompt_text
    assert ANON in prompt_text


def test_system_overrides_model_attribution(build_service, sample_drafts):
    def builder(envelope):
        return {
            "title": "2026 秋季会员开放日回顾",
            "summary": "会员企业把合作放到线下谈，现场形成可跟进的公开需求。",
            "sections": _sections(),
            "quote_cards": [
                {
                    "text": "园区的价值不在工位，而在隔壁坐着谁",
                    "speaker_id": "spk-02",
                    "speaker_label": FORBIDDEN_NAME,
                    "attributed": True,
                    "source_segment_id": "seg-02",
                },
                {
                    "text": "今天来的会员企业比去年多了三成",
                    "speaker_id": "spk-01",
                    "speaker_label": ALLOWED_NAME,
                    "attributed": True,
                    "source_segment_id": "seg-01",
                },
                {
                    "text": "下次想把上下游企业按产业链排座位",
                    "speaker_id": "spk-03",
                    "speaker_label": "陈可",
                    "attributed": True,
                    "source_segment_id": "seg-04",
                },
            ],
            "photo_suggestions": ["主会场全景"],
        }

    service, gateway = build_service(gateway=MockGateway(response_builder=builder))
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    cards = {card.speaker_id: card for card in record.output.quote_cards}
    assert cards["spk-02"].speaker_label == ANON
    assert cards["spk-02"].attributed is False
    assert cards["spk-01"].speaker_label == ALLOWED_NAME
    assert cards["spk-01"].attributed is True
    assert any(issue.code == "SPEAKER_ANONYMIZED" for issue in record.lint_issues)
    assert FORBIDDEN_NAME not in record.output.model_dump_json()


def test_sample_output_uses_anonymous_label(build_service, sample_drafts):
    service, _ = build_service()
    draft = sample_drafts["2026-11-members-open-day"]

    record = service.create(draft.id)

    anonymous = [
        card for card in record.output.quote_cards if card.speaker_label == ANON
    ]
    assert len(anonymous) == 1
    assert anonymous[0].speaker_id == "spk-02"
    assert anonymous[0].attributed is False
    assert len(record.output.quote_cards) <= 3
    assert all(len(card.text) <= 60 for card in record.output.quote_cards)
