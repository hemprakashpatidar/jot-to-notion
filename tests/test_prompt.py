from jot_to_notion.llm.gemini import to_gemini_schema
from jot_to_notion.prompt import build_prompt, build_schema


def test_each_kind_has_its_own_fields(routes):
    kinds = {k["properties"]["kind"]["enum"][0]: k for k in build_schema(routes)["items"]["anyOf"]}
    assert list(kinds) == ["expense", "movie", "todo", "unknown"]
    expense = kinds["expense"]["properties"]
    assert expense["expense__amount"] == {"type": "number"}  # required, so never null
    assert "UPI" in expense["expense__payment_method"]["enum"]
    assert expense["expense__payment_method"]["nullable"]
    assert not any(k.startswith(("movie__", "todo__")) for k in expense)
    for kind in kinds.values():
        assert kind["required"] == list(kind["properties"])


def test_prompt_lists_notes_and_rules(routes, note):
    prompt = build_prompt([note], routes, "INR")
    assert "Default currency is INR" in prompt
    assert '"captured": "2026-11-24 Tuesday 18:00"' in prompt
    assert "expense__payment_method (select, one of the allowed values)" in prompt
    assert "send to review when: the amount is in a currency" in prompt


def test_gemini_schema(routes):
    schema = to_gemini_schema(build_schema(routes))
    assert schema["type"] == "ARRAY"
    expense = schema["items"]["anyOf"][0]
    assert expense["type"] == "OBJECT"
    assert expense["properties"]["note"]["type"] == "INTEGER"
    assert expense["propertyOrdering"][:3] == ["note", "kind", "expense__expense"]
    # enum values are left alone
    assert "Food & Dining" in expense["properties"]["expense__category"]["enum"]
