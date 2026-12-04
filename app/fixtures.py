"""Load the two fictional sample drafts shipped with the repository."""

from __future__ import annotations

import json
from pathlib import Path

from app.models import MeetingDraft
from app.paths import SAMPLES_DIR


def sample_slugs() -> list[str]:
    return sorted(
        path.name
        for path in SAMPLES_DIR.iterdir()
        if path.is_dir() and (path / "draft.json").is_file()
    )


def load_sample(slug: str) -> MeetingDraft:
    raw = json.loads((SAMPLES_DIR / slug / "draft.json").read_text(encoding="utf-8"))
    return MeetingDraft.model_validate(raw)


def load_sample_drafts() -> dict[str, MeetingDraft]:
    return {slug: load_sample(slug) for slug in sample_slugs()}
