"""Deterministic repair, contract validation and output leak checks.

Repair is intentionally boring: it enforces length caps, canonical section
order, speaker attribution and amount removal, and records every change as a
lint issue. Anything that cannot be repaired deterministically fails closed
with a 502 instead of producing a partial external draft.
"""

from __future__ import annotations

import json
import re

from jsonschema import Draft202012Validator

from app import contracts
from app.errors import GatewayOutputInvalid, RecapOutputLeak
from app.models import (
    LintIssue,
    MeetingDraft,
    QuoteCard,
    RecapOutput,
    RecapSection,
)

MONEY_PATTERN = re.compile(
    r"(?:[¥￥$]\s?\d[\d,]*(?:\.\d+)?)"
    r"|(?:\d[\d,]*(?:\.\d+)?\s?(?:万元|亿元|元|美元|美金|块钱))"
)
WHITESPACE = re.compile(r"\s+")
SPEAKER_ID = re.compile(contracts.SPEAKER_ID_PATTERN)


def _clean(value: object) -> str:
    return WHITESPACE.sub(" ", str(value)).strip()


def _issue(issues: list[LintIssue], code: str, field: str, message: str) -> None:
    issues.append(LintIssue(code=code, field=field, message=message[:80]))


def _cap(
    text: str,
    limit: int,
    field: str,
    issues: list[LintIssue],
    code: str,
) -> str:
    if len(text) <= limit:
        return text
    _issue(issues, code, field, "trimmed to the contract length limit")
    return text[:limit]


def _drop_money(
    text: str, field: str, issues: list[LintIssue]
) -> str:
    if not MONEY_PATTERN.search(text):
        return text
    _issue(issues, "AMOUNT_TEXT_REMOVED", field, "amount wording removed")
    return MONEY_PATTERN.sub("（金额略）", text)


def _drop_names(
    text: str,
    names: list[str],
    field: str,
    issues: list[LintIssue],
) -> str:
    result = text
    for name in names:
        if name and name in result:
            result = result.replace(name, contracts.ANON_LABEL)
            _issue(issues, "SPEAKER_ANONYMIZED", field, "speaker name replaced")
    return result


def _normalize_sections(raw_sections: object, issues: list[LintIssue]) -> list[RecapSection]:
    if isinstance(raw_sections, dict):
        rows = [
            {"key": key, "heading": value.get("heading", ""), "body": value.get("body", "")}
            if isinstance(value, dict)
            else {"key": key, "heading": "", "body": value}
            for key, value in raw_sections.items()
        ]
    elif isinstance(raw_sections, list):
        rows = [row for row in raw_sections if isinstance(row, dict)]
    else:
        rows = []

    by_key: dict[str, dict] = {}
    for row in rows:
        key = row.get("key")
        if key in contracts.SECTION_KEYS and key not in by_key:
            by_key[key] = row
        else:
            _issue(issues, "SECTION_DROPPED", "sections", "unknown or duplicate section key")

    sections: list[RecapSection] = []
    for key in contracts.SECTION_KEYS:
        heading = contracts.SECTION_HEADINGS[key]
        row = by_key.get(key, {})
        body = _clean(row.get("body", ""))
        raw_heading = _clean(row.get("heading", ""))
        if raw_heading and raw_heading != heading:
            _issue(issues, "SECTION_HEADING_FIXED", key, "heading forced to the contract value")
        if not body:
            body = "本节暂无对外可发布的内容。"
            _issue(issues, "SECTION_FILLED", key, "empty section filled")
        body = _cap(body, contracts.SECTION_BODY_MAX, key, issues, "SECTION_TRIMMED")
        sections.append(RecapSection(key=key, heading=heading, body=body))
    return sections


def _normalize_quote_cards(
    raw_cards: object,
    draft: MeetingDraft,
    payload: dict,
    issues: list[LintIssue],
) -> list[QuoteCard]:
    segment_ids = {segment["id"] for segment in payload["segments"]}
    allowed = {
        speaker.id: speaker
        for speaker in draft.speakers
        if speaker.public_quote_allowed
    }
    visible_rows = raw_cards if isinstance(raw_cards, list) else []
    cards: list[QuoteCard] = []
    seen: set[str] = set()
    dropped_for_count = 0

    for raw in visible_rows:
        if not isinstance(raw, dict):
            continue
        text = _clean(raw.get("text", ""))
        if not text:
            continue
        if text in seen:
            _issue(issues, "QUOTE_DUPLICATED", "quote_cards", "duplicate quote dropped")
            continue
        if len(cards) >= contracts.QUOTE_MAX_CARDS:
            dropped_for_count += 1
            continue
        source = _clean(raw.get("source_segment_id", ""))
        if source not in segment_ids:
            _issue(issues, "QUOTE_SOURCE_UNKNOWN", "quote_cards", "quote without a visible source dropped")
            continue
        speaker_id = _clean(raw.get("speaker_id", ""))
        if not SPEAKER_ID.match(speaker_id):
            _issue(issues, "QUOTE_SPEAKER_UNKNOWN", "quote_cards", "quote without a resolvable speaker dropped")
            continue
        speaker = allowed.get(speaker_id)
        if speaker is not None:
            label, attributed = speaker.display_name, True
            if _clean(raw.get("speaker_label", "")) != label or raw.get("attributed") is not True:
                _issue(issues, "SPEAKER_LABEL_NORMALIZED", "quote_cards", "attribution taken from speaker policy")
        else:
            label, attributed = contracts.ANON_LABEL, False
            if (
                _clean(raw.get("speaker_label", "")) != contracts.ANON_LABEL
                or raw.get("attributed") is not False
            ):
                _issue(issues, "SPEAKER_ANONYMIZED", "quote_cards", "non-public speaker anonymized")
        text = _cap(text, contracts.QUOTE_TEXT_MAX, "quote_cards", issues, "QUOTE_TRIMMED")
        text = _drop_money(text, "quote_cards", issues)
        cards.append(
            QuoteCard(
                text=text,
                speaker_id=speaker_id,
                speaker_label=label[: contracts.SPEAKER_LABEL_MAX],
                attributed=attributed,
                source_segment_id=source,
            )
        )
        seen.add(text)

    if dropped_for_count:
        _issue(issues, "QUOTE_OVERFLOW", "quote_cards", "more than three quotes submitted")
    return cards


def _normalize_photos(raw_photos: object, issues: list[LintIssue]) -> list[str]:
    rows = raw_photos if isinstance(raw_photos, list) else []
    photos: list[str] = []
    for row in rows:
        if not isinstance(row, str):
            continue
        text = _clean(row)
        if not text or text in photos:
            continue
        if len(photos) >= contracts.PHOTO_MAX_ITEMS:
            _issue(issues, "PHOTO_OVERFLOW", "photo_suggestions", "extra photo suggestions dropped")
            break
        photos.append(_cap(text, contracts.PHOTO_TEXT_MAX, "photo_suggestions", issues, "PHOTO_TRIMMED"))
    if not photos:
        photos = ["活动现场全景"]
        _issue(issues, "PHOTO_FILLED", "photo_suggestions", "empty photo list filled")
    return photos


def repair_and_validate(
    raw: object,
    draft: MeetingDraft,
    payload: dict,
    schema: dict,
) -> tuple[RecapOutput, list[LintIssue]]:
    issues: list[LintIssue] = []
    if not isinstance(raw, dict):
        raise GatewayOutputInvalid("gateway output is not a JSON object")

    names = [
        speaker.display_name
        for speaker in draft.speakers
        if not speaker.public_quote_allowed
    ]

    title = _clean(raw.get("title", ""))
    if not title:
        title = _clean(payload.get("title", "")) + " · 对外回顾"
        _issue(issues, "TITLE_FILLED", "title", "empty title filled from the meeting title")
    title = _drop_names(title, names, "title", issues)
    title = _drop_money(title, "title", issues)
    title = _cap(title, contracts.TITLE_MAX, "title", issues, "TITLE_TRIMMED")

    summary = _clean(raw.get("summary", ""))
    if not summary:
        segments = payload.get("segments", [])
        summary = segments[0]["body"] if segments else title
        _issue(issues, "SUMMARY_FILLED", "summary", "empty summary filled from the first public segment")
    summary = _drop_names(summary, names, "summary", issues)
    summary = _drop_money(summary, "summary", issues)
    summary = _cap(summary, contracts.SUMMARY_MAX, "summary", issues, "SUMMARY_TRIMMED")

    sections = _normalize_sections(raw.get("sections"), issues)
    for section in sections:
        section.body = _drop_names(section.body, names, section.key, issues)
        section.body = _drop_money(section.body, section.key, issues)

    cards = _normalize_quote_cards(raw.get("quote_cards"), draft, payload, issues)
    photos = _normalize_photos(raw.get("photo_suggestions"), issues)
    photos = [_drop_names(photo, names, "photo_suggestions", issues) for photo in photos]

    output = RecapOutput(
        title=title,
        summary=summary,
        sections=sections,
        quote_cards=cards,
        photo_suggestions=photos,
        lint_issues=issues,
    )
    _validate_output(output, schema)
    return output, issues


def _validate_output(output: RecapOutput, schema: dict) -> None:
    validator = Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(json.loads(output.model_dump_json())),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        first = errors[0]
        location = "/".join(str(part) for part in first.absolute_path) or "<root>"
        raise GatewayOutputInvalid(
            "gateway output does not satisfy the recap schema",
            details={"path": location, "reason": first.message[:200], "error_count": len(errors)},
        )


def _normalized(text: str) -> str:
    return WHITESPACE.sub("", text)


FRAGMENT_SIZE = 12


def _fragments(probe: str) -> list[str]:
    if len(probe) < FRAGMENT_SIZE:
        return [probe] if len(probe) >= 6 else []
    return [
        probe[index : index + FRAGMENT_SIZE]
        for index in range(0, len(probe) - FRAGMENT_SIZE + 1)
    ]


def ensure_no_leak(output: RecapOutput, draft: MeetingDraft) -> None:
    """Fail closed when generated text reproduces material never sent out."""

    rendered = _normalized(output.model_dump_json())
    confidential = {segment.id for segment in draft.segments if segment.confidential}
    probes: list[tuple[str, str]] = []

    for segment in draft.segments:
        if segment.id in confidential:
            probes.append((segment.id, _normalized(segment.body)))
            probes.append((segment.id, _normalized(segment.heading)))
    for item in draft.items:
        if item.source_segment_ids and set(item.source_segment_ids) <= confidential:
            probes.append((item.id, _normalized(item.text)))
    for lead in draft.resource_leads:
        probes.append((lead.id, _normalized(lead.company_alias)))
        probes.append((lead.id, _normalized(lead.intent)))
    for action in draft.action_items:
        probes.append((action.id, _normalized(action.text)))

    hits = sorted(
        {
            source_id
            for source_id, probe in probes
            for fragment in _fragments(probe)
            if fragment in rendered
        }
    )
    if hits:
        raise RecapOutputLeak(
            "generated recap reproduces material that must not leave the platform",
            details={"sources": hits[:5]},
        )
