from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.fixtures import load_sample_drafts
from app.gateway import MockGateway
from app.repository import DraftRepository, RecapDraftRepository
from app.service import RecapService

OPEN_SLUG = "2026-11-members-open-day"
CLOSED_SLUG = "2026-12-closed-door-roundtable"


@pytest.fixture()
def sample_drafts():
    return load_sample_drafts()


@pytest.fixture()
def build_service(sample_drafts):
    def _build(slug=OPEN_SLUG, gateway=None, drafts=None):
        gateway = gateway or MockGateway()
        selected = drafts if drafts is not None else [sample_drafts[slug]]
        service = RecapService(DraftRepository(selected), RecapDraftRepository(), gateway)
        return service, gateway

    return _build


@pytest.fixture()
def client(sample_drafts):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(drafts=list(sample_drafts.values()), gateway=MockGateway())
    with TestClient(app) as test_client:
        yield test_client
