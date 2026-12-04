"""Model gateway client and the deterministic mock used by tests."""

from __future__ import annotations

import json
import os
import re
from typing import Callable, Optional, Protocol

from app import contracts

SPEAKER_ID = re.compile(contracts.SPEAKER_ID_PATTERN)


class Gateway(Protocol):
    model: str

    def complete(self, envelope: dict) -> dict:
        ...


def _copy(value: dict) -> dict:
    return json.loads(json.dumps(value, ensure_ascii=False))


def _clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text[:limit]


def build_deterministic_recap(envelope: dict) -> dict:
    payload = envelope["payload"]
    segments = payload.get("segments", [])
    by_heading = {segment["heading"]: segment["body"] for segment in segments}
    labels = {speaker["id"]: speaker["label"] for speaker in payload.get("speakers", [])}
    allowed = {
        speaker["id"]
        for speaker in payload.get("speakers", [])
        if speaker["public_quote_allowed"]
    }

    sections = []
    for key in contracts.SECTION_KEYS:
        heading = contracts.SECTION_HEADINGS[key]
        body = by_heading.get(heading) or (segments[0]["body"] if segments else heading)
        sections.append(
            {
                "key": key,
                "heading": heading,
                "body": _clip(body, contracts.SECTION_BODY_MAX),
            }
        )

    cards = []
    for item in payload.get("items", []):
        if item.get("kind") != "quote" or len(cards) >= contracts.QUOTE_MAX_CARDS:
            continue
        sources = item.get("source_segment_ids") or []
        speaker_id = item.get("speaker_id") or ""
        if not sources or not SPEAKER_ID.match(speaker_id):
            continue
        cards.append(
            {
                "text": _clip(item["text"], contracts.QUOTE_TEXT_MAX),
                "speaker_id": speaker_id,
                "speaker_label": labels.get(speaker_id, contracts.ANON_LABEL),
                "attributed": speaker_id in allowed,
                "source_segment_id": sources[0],
            }
        )

    default_summary = segments[0]["body"] if segments else payload.get("title", "")
    return {
        "title": _clip(payload.get("title", "") + " · 对外回顾", contracts.TITLE_MAX),
        "summary": _clip(default_summary, contracts.SUMMARY_MAX),
        "sections": sections,
        "quote_cards": cards,
        "photo_suggestions": [
            "主会场全景，签到台与活动主题板同框",
            "嘉宾圆桌交流的中景，保留桌面物料",
        ],
        "lint_issues": [],
    }


class MockGateway:
    """Records every envelope and answers deterministically."""

    def __init__(
        self,
        response_builder: Optional[Callable[[dict], dict]] = None,
        model: str = "mock-gateway-v1",
    ) -> None:
        self.requests: list[dict] = []
        self.response_builder = response_builder
        self.model = model

    @property
    def last_request(self) -> Optional[dict]:
        return self.requests[-1] if self.requests else None

    def complete(self, envelope: dict) -> dict:
        snapshot = _copy(envelope)
        self.requests.append(snapshot)
        if self.response_builder is not None:
            return self.response_builder(snapshot)
        return build_deterministic_recap(snapshot)


class HttpGateway:
    """Minimal OpenAI-compatible chat completions client."""

    def __init__(
        self,
        base_url: str,
        token: str,
        model: str,
        *,
        chat_path: str = "/v1/chat/completions",
        timeout: float = 30.0,
        client: object | None = None,
    ) -> None:
        self.base_url = base_url
        self.token = token
        self.model = model
        self.chat_path = chat_path
        self.timeout = timeout
        self._client = client

    @staticmethod
    def build_http_body(envelope: dict) -> dict:
        return {
            "model": envelope["model"],
            "messages": envelope["messages"],
            "response_format": envelope["response_format"],
            "metadata": {
                key: envelope[key]
                for key in (
                    "request_id",
                    "feature_code",
                    "template_id",
                    "schema_id",
                    "draft_id",
                    "visibility",
                    "amount_policy",
                )
            },
        }

    def complete(self, envelope: dict) -> dict:
        import httpx

        from app.errors import GatewayUnavailable

        client = self._client or httpx.Client()
        url = self.base_url.rstrip("/") + self.chat_path
        try:
            response = client.post(
                url,
                json=self.build_http_body(envelope),
                headers={
                    "Authorization": "Bearer " + self.token,
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise GatewayUnavailable(
                "gateway call failed: " + exc.__class__.__name__
            ) from exc


def build_gateway_from_env() -> Gateway:
    base_url = os.environ.get("MODEL_GATEWAY_BASE_URL", "").strip()
    if base_url:
        return HttpGateway(
            base_url=base_url,
            token=os.environ.get("MODEL_GATEWAY_TOKEN", ""),
            model=os.environ.get("MODEL_GATEWAY_MODEL", "gateway-model"),
            chat_path=os.environ.get("MODEL_GATEWAY_CHAT_PATH", "/v1/chat/completions"),
            timeout=float(os.environ.get("MODEL_GATEWAY_TIMEOUT_SECONDS", "30")),
        )
    mode = os.environ.get("RECAP_GATEWAY_MODE", "").strip().lower()
    if mode in ("", "mock"):
        return MockGateway()
    raise RuntimeError(
        "MODEL_GATEWAY_BASE_URL is required when RECAP_GATEWAY_MODE is not mock"
    )
