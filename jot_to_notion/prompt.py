"""The prompt and JSON schema sent to the LLM, built from the routes. Shared by every provider."""

import json

from .config import field_key

PROMPT = """You sort quick notes captured on a phone into actions.
Default currency is {currency}.

Each note has an index, the local date and weekday it was captured, and its text.
Resolve relative dates ("yesterday", "by friday", "next week") against the capture date. Write dates as YYYY-MM-DD.
One note can contain several actions ("paid 300 for lunch, add Dune to watchlist"): return one action per thing, \
each with that note's index.

Kinds. For each action set "kind" and fill \
only the fields that start with that kind's name (null if the note doesn't say):
{kinds}
- unknown: fits none of the above.

If an action matches its kind's "send to review when" rule, set review_reason to a short explanation.
confidence = 0 to 1, how sure you are about the kind and the fields. Go below 0.6 if the note is ambiguous.

Notes:
{notes}"""

# Notion property type -> JSON Schema type
JSON_TYPES = {"title": "string", "rich_text": "string", "url": "string", "date": "string",
              "number": "number", "checkbox": "boolean", "select": "string", "multi_select": "array"}


def describe_routes(routes):
    lines = []
    for r in routes:
        lines.append(f"- {r['name']}: {r['description']}")
        for fname, spec in r["fields"].items():
            bits = [spec["type"]]
            if spec.get("options"):
                bits.append("one of the allowed values" if spec["type"] == "select" else "any of the allowed values")
            if spec.get("required") or spec["type"] == "title":
                bits.append("required")
            line = f"    {field_key(r, fname)} ({', '.join(bits)})"
            lines.append(line + (f": {spec['describe']}" if spec.get("describe") else ""))
        if r.get("review_when"):
            lines.append(f"    send to review when: {r['review_when']}")
    return "\n".join(lines)


def build_prompt(notes, routes, currency):
    listing = "\n".join(
        json.dumps({"i": i, "captured": n["captured"].strftime("%Y-%m-%d %A %H:%M"), "text": n["text"]},
                   ensure_ascii=False)
        for i, n in enumerate(notes)
    )
    return PROMPT.format(currency=currency, kinds=describe_routes(routes), notes=listing)


def field_schema(spec):
    prop = {"type": JSON_TYPES[spec["type"]]}
    if spec["type"] == "select":
        prop["enum"] = list(spec["options"])
    if spec["type"] == "multi_select":
        prop["items"] = {"type": "string", "enum": list(spec["options"])}
    if spec["type"] != "title" and not spec.get("required"):
        prop["nullable"] = True
    return prop


def build_schema(routes):
    """Schema (lowercase types, "nullable" for empty values) for the list of actions the model must return.

    Each kind is its own object with every field required (but nullable). With one flat object of
    optional fields, models skip fields and fill in ones that belong to other kinds.
    """
    def action(kind, fields):
        props = {
            "note": {"type": "integer"},
            "kind": {"type": "string", "enum": [kind]},
            **fields,
            "review_reason": {"type": "string", "nullable": True},
            "confidence": {"type": "number"},
        }
        return {"type": "object", "properties": props, "required": list(props)}

    kinds = [action(r["name"], {field_key(r, f): field_schema(spec) for f, spec in r["fields"].items()})
             for r in routes]
    return {"type": "array", "items": {"anyOf": kinds + [action("unknown", {})]}}
