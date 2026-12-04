"""External recap contract constants.

The JSON Schema in schemas/ops/meeting_recap.v1.json is the machine
contract; the constants here are used by the deterministic repair and lint
layer. tests/test_contract_sync.py asserts both sides stay identical.
"""

FEATURE_CODE = "ops.meeting.recap"
TEMPLATE_ID = "ops/meeting_recap/v1"
SCHEMA_ID = "ops.meeting_recap.v1"
TEMPLATE_PATH = "prompts/ops/meeting_recap/v1.md"
SCHEMA_PATH = "schemas/ops/meeting_recap.v1.json"

TITLE_MAX = 64
SUMMARY_MAX = 120
SECTION_BODY_MAX = 240

QUOTE_MAX_CARDS = 3
QUOTE_TEXT_MAX = 60
SPEAKER_LABEL_MAX = 24
SPEAKER_ID_PATTERN = r"^spk-[a-z0-9]{2,12}$"

PHOTO_MAX_ITEMS = 6
PHOTO_TEXT_MAX = 80

ANON_LABEL = "一位嘉宾"
SECTION_KEYS = (
    "activity_review",
    "guest_insights",
    "on_site_interaction",
    "next_teaser",
)
SECTION_HEADINGS = {
    "activity_review": "活动回顾",
    "guest_insights": "嘉宾观点",
    "on_site_interaction": "现场互动",
    "next_teaser": "下期预告",
}
