"""Domain and contract models."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

DraftStatus = Literal["draft", "effective", "archived"]
MeetingType = Literal["open", "closed_door"]
ItemKind = Literal["summary_point", "quote", "resource_lead", "action_item"]
SectionKey = Literal[
    "activity_review",
    "guest_insights",
    "on_site_interaction",
    "next_teaser",
]


class Segment(BaseModel):
    id: str
    heading: str
    body: str
    confidential: bool = False


class DraftItem(BaseModel):
    id: str
    kind: ItemKind
    text: str
    speaker_id: Optional[str] = None
    source_segment_ids: list[str] = Field(default_factory=list)


class ResourceLead(BaseModel):
    id: str
    company_alias: str
    intent: str
    owner: str


class ActionItem(BaseModel):
    id: str
    text: str
    owner: str
    due: str


class Speaker(BaseModel):
    id: str
    display_name: str
    public_quote_allowed: bool = False


class MeetingDraft(BaseModel):
    id: str
    org_id: str
    site_id: str
    status: DraftStatus
    meeting_type: MeetingType
    title: str
    held_at: str
    speakers: list[Speaker] = Field(default_factory=list)
    segments: list[Segment] = Field(default_factory=list)
    items: list[DraftItem] = Field(default_factory=list)
    resource_leads: list[ResourceLead] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    created_at: str
    created_by: str
    updated_at: str
    deleted_at: Optional[str] = None


class LintIssue(BaseModel):
    code: str
    field: str
    message: str


class RecapSection(BaseModel):
    key: SectionKey
    heading: str
    body: str


class QuoteCard(BaseModel):
    text: str
    speaker_id: str
    speaker_label: str
    attributed: bool
    source_segment_id: str


class RecapOutput(BaseModel):
    title: str
    summary: str
    sections: list[RecapSection]
    quote_cards: list[QuoteCard] = Field(default_factory=list)
    photo_suggestions: list[str] = Field(default_factory=list)
    lint_issues: list[LintIssue] = Field(default_factory=list)


class RedactionSummary(BaseModel):
    removed_segments: int
    removed_items: int
    dropped_resource_leads: int
    dropped_action_items: int
    kept_segments: int
    kept_items: int
    removed_segment_ids: list[str] = Field(default_factory=list)
    dropped_item_ids: list[str] = Field(default_factory=list)


class GatewayTrace(BaseModel):
    request_id: str
    feature_code: str
    template_id: str
    schema_id: str
    model: str


class RecapDraftRecord(BaseModel):
    id: str
    source_draft_id: str
    level: Literal["L2"] = "L2"
    status: Literal["pending_review"] = "pending_review"
    send_state: Literal["not_sent"] = "not_sent"
    output: RecapOutput
    lint_issues: list[LintIssue] = Field(default_factory=list)
    redaction: RedactionSummary
    gateway: GatewayTrace
    created_at: str
    created_by: str
