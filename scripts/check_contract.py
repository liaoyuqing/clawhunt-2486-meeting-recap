"""Static contract checks: template metadata, schema dialect, limit sync."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jsonschema import Draft202012Validator

from app import contracts
from app.fixtures import load_sample, sample_slugs
from app.gateway import MockGateway
from app.prompting import load_template, parse_front_matter
from app.repository import DraftRepository, RecapDraftRepository
from app.service import RecapService


def main() -> int:
    failures = 0

    template = load_template(ROOT / contracts.TEMPLATE_PATH)
    meta = parse_front_matter(template)
    template_checks = {
        "feature_code": meta.get("feature_code") == contracts.FEATURE_CODE,
        "schema_ref": meta.get("schema") == contracts.SCHEMA_PATH,
        "sections": all(heading in template for heading in contracts.SECTION_HEADINGS.values()),
        "slots": all(
            token in template
            for token in ("{{PAYLOAD_JSON}}", "{{QUOTE_CANDIDATES_JSON}}", "{{SPEAKER_ALIAS_TABLE}}")
        ),
    }
    print(
        "template=" + contracts.TEMPLATE_PATH + " feature_code=" + str(meta.get("feature_code"))
        + " version=" + str(meta.get("version"))
        + " sections=4 slots=3 checks=" + str(sum(template_checks.values())) + "/4"
    )
    failures += sum(1 for ok in template_checks.values() if not ok)

    schema = json.loads((ROOT / contracts.SCHEMA_PATH).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    props = schema["properties"]
    card_props = props["quote_cards"]["items"]["properties"]
    schema_checks = {
        "title_max": props["title"]["maxLength"] == contracts.TITLE_MAX,
        "summary_max": props["summary"]["maxLength"] == contracts.SUMMARY_MAX,
        "section_body_max": props["sections"]["items"]["oneOf"][0]["properties"]["body"]["maxLength"]
        == contracts.SECTION_BODY_MAX,
        "quote_max": props["quote_cards"]["maxItems"] == contracts.QUOTE_MAX_CARDS,
        "quote_text_max": card_props["text"]["maxLength"] == contracts.QUOTE_TEXT_MAX,
        "photo_max": props["photo_suggestions"]["maxItems"] == contracts.PHOTO_MAX_ITEMS,
        "anon_const": contracts.ANON_LABEL in json.dumps(schema, ensure_ascii=False),
    }
    print(
        "schema=" + contracts.SCHEMA_PATH + " dialect=2020-12"
        + " title_max=" + str(props["title"]["maxLength"])
        + " summary_max=" + str(props["summary"]["maxLength"])
        + " quote_max=" + str(props["quote_cards"]["maxItems"])
        + " quote_text_max=" + str(card_props["text"]["maxLength"])
        + " checks=" + str(sum(schema_checks.values())) + "/7"
    )
    failures += sum(1 for ok in schema_checks.values() if not ok)

    draft = load_sample(sample_slugs()[0])
    service = RecapService(DraftRepository([draft]), RecapDraftRepository(), MockGateway())
    record = service.create(draft.id)
    Draft202012Validator(schema).validate(record.output.model_dump(mode="json"))
    print(
        "sample=" + sample_slugs()[0] + " output_schema_valid=true"
        + " sections=" + str(len(record.output.sections))
        + " quotes=" + str(len(record.output.quote_cards))
    )

    verdict = "PASS" if failures == 0 else "FAIL"
    print("RESULT=" + verdict + " checks=3 failures=" + str(failures))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
