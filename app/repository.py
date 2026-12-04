"""In-memory repositories.

The production system replaces these with PostgreSQL repositories behind the
same method surface; the L2 review queue keeps the same record shape.
"""

from __future__ import annotations

from typing import Optional

from app.models import MeetingDraft, RecapDraftRecord


class DraftRepository:
    def __init__(self, drafts: list[MeetingDraft]) -> None:
        self._drafts = {draft.id: draft for draft in drafts}

    def get(self, draft_id: str) -> Optional[MeetingDraft]:
        return self._drafts.get(draft_id)

    def all(self) -> list[MeetingDraft]:
        return list(self._drafts.values())


class RecapDraftRepository:
    def __init__(self) -> None:
        self._records: dict[str, RecapDraftRecord] = {}

    def add(self, record: RecapDraftRecord) -> RecapDraftRecord:
        self._records[record.id] = record
        return record

    def get(self, recap_id: str) -> Optional[RecapDraftRecord]:
        return self._records.get(recap_id)

    def list(self, level: Optional[str] = None) -> list[RecapDraftRecord]:
        records = list(self._records.values())
        if level is not None:
            records = [record for record in records if record.level == level]
        return records
