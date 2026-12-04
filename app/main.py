"""FastAPI entry point for the S5-OPS-035 recap endpoint."""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import contracts
from app.errors import DomainError, DraftNotFound
from app.fixtures import load_sample_drafts
from app.gateway import Gateway, build_gateway_from_env
from app.repository import DraftRepository, RecapDraftRepository
from app.service import RecapService


def create_app(
    *,
    drafts=None,
    gateway: Optional[Gateway] = None,
) -> FastAPI:
    draft_list = list(drafts) if drafts is not None else list(load_sample_drafts().values())
    app = FastAPI(
        title="Member space ops recap service",
        version="1.0.0",
        description="S5-OPS-035 external meeting recap generator",
    )
    service = RecapService(
        DraftRepository(draft_list),
        RecapDraftRepository(),
        gateway or build_gateway_from_env(),
    )
    app.state.service = service

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details or {},
            },
        )

    @app.get("/healthz")
    def healthz() -> dict:
        return {
            "status": "ok",
            "feature_code": contracts.FEATURE_CODE,
            "template_id": contracts.TEMPLATE_ID,
            "schema_id": contracts.SCHEMA_ID,
        }

    @app.post("/api/ops/meeting-summaries/{draft_id}/recap", status_code=201)
    def create_recap(draft_id: str) -> dict:
        record = service.create(draft_id)
        return record.model_dump(mode="json")

    @app.get("/api/ops/recap-drafts/{recap_id}")
    def get_recap(recap_id: str) -> dict:
        record = service.recaps.get(recap_id)
        if record is None:
            raise DraftNotFound("recap draft not found")
        return record.model_dump(mode="json")

    @app.get("/api/ops/review-queue")
    def review_queue(level: str = "L2") -> dict:
        items = [record.model_dump(mode="json") for record in service.recaps.list(level=level)]
        return {"items": items, "count": len(items)}

    return app


app = create_app()
