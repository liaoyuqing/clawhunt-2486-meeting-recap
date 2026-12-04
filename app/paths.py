"""Repository root and contract file locations."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = ROOT / "samples"


def template_path() -> Path:
    override = os.environ.get("RECAP_TEMPLATE_PATH")
    return Path(override) if override else ROOT / "prompts" / "ops" / "meeting_recap" / "v1.md"


def schema_path() -> Path:
    override = os.environ.get("RECAP_SCHEMA_PATH")
    return Path(override) if override else ROOT / "schemas" / "ops" / "meeting_recap.v1.json"
