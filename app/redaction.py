"""Pre-model redaction.

Everything the model can see is produced here. The rule is fail-closed and
structural: confidential segments never enter the payload, items that cite
only confidential segments are dropped with them, and the commercial fields
(resource leads, internal action items) are removed wholesale regardless of
their provenance.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.contracts import ANON_LABEL
from app.models import DraftItem, MeetingDraft

INTERNAL_ITEM_KINDS = frozenset({"resource_lead", "action_item"})


@dataclass(frozen=True)
class RedactionReport:
    removed_segment_ids: tuple[str, ...] = ()
    removed_item_ids: tuple[str, ...] = ()
    dropped_resource_lead_ids: tuple[str, ...] = ()
    dropped_action_item_ids: tuple[str, ...] = ()
    kept_segment_ids: tuple[str, ...] = ()
    kept_item_ids: tuple[str, ...] = ()

    def as_summary(self) -> dict:
        return {
            "removed_segments": len(self.removed_segment_ids),
            "removed_items": len(self.removed_item_ids),
            "dropped_resource_leads": len(self.dropped_resource_lead_ids),
            "dropped_action_items": len(self.dropped_action_item_ids),
            "kept_segments": len(self.kept_segment_ids),
            "kept_items": len(self.kept_item_ids),
            "removed_segment_ids": list(self.removed_segment_ids),
            "dropped_item_ids": list(self.removed_item_ids),
        }


def confidential_segment_ids(draft: MeetingDraft) -> set[str]:
    return {segment.id for segment in draft.segments if segment.confidential}


def cites_only_confidential(item: DraftItem, confidential: set[str]) -> bool:
    """True when every cited segment is confidential.

    An item that cites confidential and public segments is kept: it still
    carries public provenance. An item that cites nothing is kept as well.
    """

    if not item.source_segment_ids:
        return False
    return set(item.source_segment_ids) <= confidential


def visible_segments(draft: MeetingDraft, confidential: set[str]):
    return [segment for segment in draft.segments if segment.id not in confidential]


def redact_draft(draft: MeetingDraft) -> tuple[dict, RedactionReport]:
    confidential = confidential_segment_ids(draft)
    segments = [segment for segment in draft.segments if segment.id not in confidential]
    kept_ids = {segment.id for segment in segments}

    kept_items: list[DraftItem] = []
    removed_item_ids: list[str] = []
    for item in draft.items:
        if item.kind in INTERNAL_ITEM_KINDS or cites_only_confidential(item, confidential):
            removed_item_ids.append(item.id)
            continue
        kept_items.append(item)

    removed_segment_ids = tuple(
        segment.id for segment in draft.segments if segment.id in confidential
    )

    aliased_speakers = [
        {
            "id": speaker.id,
            "label": speaker.display_name if speaker.public_quote_allowed else ANON_LABEL,
            "public_quote_allowed": speaker.public_quote_allowed,
        }
        for speaker in draft.speakers
    ]

    payload = {
        "draft_id": draft.id,
        "org_id": draft.org_id,
        "site_id": draft.site_id,
        "meeting_type": draft.meeting_type,
        "title": draft.title,
        "held_at": draft.held_at,
        "visibility": "external",
        "segments": [
            {"id": segment.id, "heading": segment.heading, "body": segment.body}
            for segment in segments
        ],
        "items": [
            {
                "id": item.id,
                "kind": item.kind,
                "text": item.text,
                "speaker_id": item.speaker_id,
                "source_segment_ids": [
                    segment_id
                    for segment_id in item.source_segment_ids
                    if segment_id in kept_ids
                ],
            }
            for item in kept_items
        ],
        "speakers": aliased_speakers,
    }

    report = RedactionReport(
        removed_segment_ids=removed_segment_ids,
        removed_item_ids=tuple(removed_item_ids),
        dropped_resource_lead_ids=tuple(lead.id for lead in draft.resource_leads),
        dropped_action_item_ids=tuple(action.id for action in draft.action_items),
        kept_segment_ids=tuple(segment.id for segment in segments),
        kept_item_ids=tuple(item.id for item in kept_items),
    )
    return payload, report
