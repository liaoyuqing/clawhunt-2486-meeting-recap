from __future__ import annotations

from fastapi.testclient import TestClient

from app.gateway import MockGateway
from app.main import create_app


def test_closed_door_returns_409(client, sample_drafts):
    draft = sample_drafts["2026-12-closed-door-roundtable"]

    response = client.post("/api/ops/meeting-summaries/" + draft.id + "/recap")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CLOSED_DOOR_NO_RECAP"
    assert body["details"]["meeting_type"] == "closed_door"
    assert client.app.state.service.gateway.requests == []


def test_non_effective_draft_returns_409(sample_drafts):
    draft = sample_drafts["2026-11-members-open-day"].model_copy(deep=True)
    draft.status = "draft"
    gateway = MockGateway()
    app = create_app(drafts=[draft], gateway=gateway)

    with TestClient(app) as test_client:
        response = test_client.post("/api/ops/meeting-summaries/" + draft.id + "/recap")

    assert response.status_code == 409
    assert response.json()["code"] == "DRAFT_NOT_EFFECTIVE"
    assert gateway.requests == []


def test_unknown_draft_returns_404(client):
    response = client.post("/api/ops/meeting-summaries/8a4f0c22-unknown/recap")
    assert response.status_code == 404
    assert response.json()["code"] == "DRAFT_NOT_FOUND"


def test_open_day_creates_l2_review_draft(client, sample_drafts):
    draft = sample_drafts["2026-11-members-open-day"]

    response = client.post("/api/ops/meeting-summaries/" + draft.id + "/recap")

    assert response.status_code == 201
    body = response.json()
    assert body["level"] == "L2"
    assert body["status"] == "pending_review"
    assert body["send_state"] == "not_sent"
    assert body["source_draft_id"] == draft.id

    stored = client.get("/api/ops/recap-drafts/" + body["id"])
    assert stored.status_code == 200
    assert stored.json()["output"]["title"]

    queue = client.get("/api/ops/review-queue", params={"level": "L2"})
    assert queue.status_code == 200
    assert queue.json()["count"] == 1
