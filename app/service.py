"""Recap orchestration: gate, redact, prompt, call, repair, queue."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional
from uuid import uuid4

from app import contracts
from app.errors import ClosedDoorNoRecap, DraftNotEffective, DraftNotFound
from app.gateway import Gateway
from app.linter import ensure_no_leak, repair_and_validate
from app.models import RecapDraftRecord, GatewayTrace, RedactionSummary
from app.paths import schema_path, template_path
from app.prompting import build_prompt, load_template
from app.redaction import redact_draft
from app.repository import DraftRepository, RecapDraftRepository


class RecapService:
    def __init__(
        self,
        drafts: DraftRepository,
        recaps: RecapDraftRepository,
        gateway: Gateway,
        *,
        template_file: Optional[str | Path] = None,
        schema_file: Optional[str | Path] = None,
        now: Optional[Callable[[], datetime]] = None,
        actor: str = "ai-recap-worker",
    ) -> None:
        self.drafts = drafts
        self.recaps = recaps
        self.gateway = gateway
        self.template_text = load_template(template_file or template_path())
        self.schema = json.loads(
            Path(schema_file or schema_path()).read_text(encoding="utf-8")
        )
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.actor = actor
        self.model_name = getattr(gateway, "model", "gateway-model")

    def create(self, draft_id: str, *, actor: Optional[str] = None) -> RecapDraftRecord:
        draft = self.drafts.get(draft_id)
        if draft is None or draft.deleted_at is not None:
            raise DraftNotFound("meeting summary draft not found")
        if draft.status != "effective":
            raise DraftNotEffective(
                "source summary draft is not effective",
                details={"status": draft.status},
            )
        if draft.meeting_type == "closed_door":
            raise ClosedDoorNoRecap(
                "closed-door meetings cannot produce an external recap",
                details={"meeting_type": draft.meeting_type},
            )

        payload, report = redact_draft(draft)
        bundle = build_prompt(draft, payload, self.template_text)
        request_id = "req-" + uuid4().hex[:16]
        envelope = {
            "request_id": request_id,
            "feature_code": contracts.FEATURE_CODE,
            "template_id": contracts.TEMPLATE_ID,
            "schema_id": contracts.SCHEMA_ID,
            "model": self.model_name,
            "draft_id": draft.id,
            "visibility": "external",
            "amount_policy": "no_calculation",
            "messages": [
                {"role": "system", "content": bundle.system},
                {"role": "user", "content": bundle.user},
            ],
            "payload": bundle.payload,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": contracts.SCHEMA_ID, "strict": True},
            },
            "metadata": {
                "org_id": draft.org_id,
                "site_id": draft.site_id,
                "level": "L2",
                "channel": "review_queue",
            },
        }

        raw = self.gateway.complete(envelope)
        output, issues = repair_and_validate(raw, draft, bundle.payload, self.schema)
        ensure_no_leak(output, draft)

        record = RecapDraftRecord(
            id="rcp-" + uuid4().hex[:12],
            source_draft_id=draft.id,
            output=output,
            lint_issues=issues,
            redaction=RedactionSummary.model_validate(report.as_summary()),
            gateway=GatewayTrace(
                request_id=request_id,
                feature_code=contracts.FEATURE_CODE,
                template_id=contracts.TEMPLATE_ID,
                schema_id=contracts.SCHEMA_ID,
                model=self.model_name,
            ),
            created_at=self.now().isoformat(),
            created_by=actor or self.actor,
        )
        self.recaps.add(record)
        return record
