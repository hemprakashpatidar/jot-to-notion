from jot_to_notion.llm.gemini import to_gemini_schema
from jot_to_notion.prompt import build_prompt, build_schema


def test_schema_has_every_route_field(routes):
    props = build_schema(routes)["items"]["properties"]
    assert props["kind"]["enum"] == ["expense", "movie", "todo", "unknown"]
    assert props["expense__amount"] == {"type": "number"}
    assert "UPI" in props["expense__payment_method"]["enum"]
    assert props["todo__due"] == {"type": "string"}


def test_prompt_lists_notes_and_rules(routes, note):
    prompt = build_prompt([note], routes, "INR")
    assert "Default currency is INR" in prompt
    assert '"captured": "2026-11-24 Tuesday 18:00"' in prompt
    assert "expense__payment_method (select, one of the allowed values)" in prompt
    assert "send to review when: the amount is in a currency" in prompt


def test_gemini_schema_uppercases_types(routes):
    schema = to_gemini_schema(build_schema(routes))
    assert schema["type"] == "ARRAY"
    assert schema["items"]["properties"]["note"]["type"] == "INTEGER"
    # enum values are left alone
    assert "Food & Dining" in schema["items"]["properties"]["expense__category"]["enum"]
