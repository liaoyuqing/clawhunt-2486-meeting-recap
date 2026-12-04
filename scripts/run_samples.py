"""Run both fictional samples through the service and write check artifacts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.errors import DomainError
from app.fixtures import load_sample, sample_slugs
from app.gateway import MockGateway
from app.repository import DraftRepository, RecapDraftRepository
from app.service import RecapService

OUT_DIR = ROOT / "docs" / "checks" / "samples"


def walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_keys(child)


def run_sample(slug: str) -> dict:
    draft = load_sample(slug)
    expected = json.loads(
        (ROOT / "samples" / slug / "expected.json").read_text(encoding="utf-8")
    )
    gateway = MockGateway()
    service = RecapService(DraftRepository([draft]), RecapDraftRepository(), gateway)
    result = {"slug": slug}
    checks = {}
    try:
        record = service.create(draft.id)
        request_text = json.dumps(gateway.requests[0], ensure_ascii=False)
        marker_hits = [
            marker
            for marker in expected.get("gateway_request_must_not_contain", [])
            if marker in request_text
        ]
        keys = set(walk_keys(gateway.requests[0]))
        internal_keys = sorted(keys & {"resource_leads", "action_items"})
        checks = {
            "http_status": expected["http_status"] == 201,
            "level": record.level == expected.get("level"),
            "review_status": record.status == expected.get("status"),
            "send_state": record.send_state == expected.get("send_state"),
            "quote_limit": len(record.output.quote_cards) <= expected.get("max_quote_cards", 3),
            "leak_markers": not marker_hits,
            "internal_fields": not internal_keys,
        }
        (OUT_DIR / (slug + ".gateway-request.json")).write_text(
            json.dumps(gateway.requests[0], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (OUT_DIR / (slug + ".recap.json")).write_text(
            json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        result.update(
            {
                "http_status": 201,
                "code": "-",
                "level": record.level,
                "review": record.status,
                "quotes": len(record.output.quote_cards),
                "leak_hits": len(marker_hits),
                "internal_fields": len(internal_keys),
                "gateway_calls": len(gateway.requests),
            }
        )
    except DomainError as exc:
        checks = {
            "http_status": exc.status_code == expected["http_status"],
            "code": exc.code == expected.get("code"),
            "gateway_calls": len(gateway.requests) == expected.get("gateway_calls", 0),
        }
        result.update(
            {
                "http_status": exc.status_code,
                "code": exc.code,
                "level": "-",
                "review": "-",
                "quotes": 0,
                "leak_hits": 0,
                "internal_fields": 0,
                "gateway_calls": len(gateway.requests),
            }
        )
    result["checks"] = checks
    result["ok"] = all(checks.values())
    return result


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [run_sample(slug) for slug in sample_slugs()]
    for row in results:
        print(
            "sample={slug} http_status={http_status} code={code} level={level} "
            "review={review} quotes={quotes} leak_hits={leak_hits} "
            "internal_fields={internal_fields} gateway_calls={gateway_calls} "
            "expected={ok}".format(**row)
        )
    failures = sum(1 for row in results if not row["ok"])
    verdict = "PASS" if failures == 0 else "FAIL"
    print("RESULT=" + verdict + " samples=" + str(len(results)) + " failures=" + str(failures))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
