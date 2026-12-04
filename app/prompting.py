"""Prompt assembly.

The template file is the prompt itself; this module only fills the three
input slots and strips the YAML front matter used for loader checks. Speaker
names are replaced by their external labels before the payload is rendered,
so a non-public speaker name never reaches the model.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from app import contracts
from app.models import MeetingDraft

FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)

SYSTEM_PROMPT = (
    "你是会员空间平台的对外内容编辑。"
    "只输出一个符合给定 JSON Schema 的 JSON 对象，不输出解释、Markdown 或代码围栏。"
)


@dataclass(frozen=True)
class PromptBundle:
    system: str
    user: str
    payload: dict
    quote_candidates: list[dict]
    alias_rows: list[dict]


def load_template(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def parse_front_matter(template: str) -> dict[str, str]:
    match = FRONT_MATTER.match(template)
    if not match:
        return {}
    data: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip()
    return data


def strip_front_matter(template: str) -> str:
    return FRONT_MATTER.sub("", template, count=1).lstrip()


def quote_candidates(payload: dict) -> list[dict]:
    labels = {speaker["id"]: speaker["label"] for speaker in payload["speakers"]}
    candidates = []
    for item in payload["items"]:
        if item["kind"] != "quote" or not item["speaker_id"]:
            continue
        if not item["source_segment_ids"]:
            continue
        candidates.append(
            {
                "quote_id": item["id"],
                "speaker_id": item["speaker_id"],
                "speaker_label": labels.get(item["speaker_id"], contracts.ANON_LABEL),
                "text": item["text"],
                "source_segment_id": item["source_segment_ids"][0],
            }
        )
    return candidates


def build_prompt(draft: MeetingDraft, payload: dict, template: str) -> PromptBundle:
    candidates = quote_candidates(payload)
    alias_rows = [
        {"speaker_id": speaker["id"], "label": speaker["label"]}
        for speaker in payload["speakers"]
    ]
    alias_text = "\n".join(
        row["speaker_id"] + " -> " + row["label"] for row in alias_rows
    )
    user = strip_front_matter(template)
    replacements = {
        "{{PAYLOAD_JSON}}": json.dumps(payload, ensure_ascii=False, indent=2),
        "{{QUOTE_CANDIDATES_JSON}}": json.dumps(candidates, ensure_ascii=False, indent=2),
        "{{SPEAKER_ALIAS_TABLE}}": alias_text,
    }
    for token, value in replacements.items():
        user = user.replace(token, value)
    if "{{" in user:
        raise ValueError("unfilled prompt slot remains")
    return PromptBundle(
        system=SYSTEM_PROMPT,
        user=user,
        payload=payload,
        quote_candidates=candidates,
        alias_rows=alias_rows,
    )
