"""Google Gemini. Env: GEMINI_API_KEY (required), GEMINI_MODEL (default gemini-2.5-flash)."""

import json

import requests

from ..config import env

GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models"


def to_gemini_schema(schema):
    """Gemini's responseSchema uses upper-case type names and, unless told otherwise, sorts fields by name."""
    out = {k: v.upper() if k == "type" else v for k, v in schema.items()}
    if "properties" in schema:
        out["properties"] = {k: to_gemini_schema(v) for k, v in schema["properties"].items()}
        out["propertyOrdering"] = list(schema["properties"])
    if "items" in schema:
        out["items"] = to_gemini_schema(schema["items"])
    if "anyOf" in schema:
        out["anyOf"] = [to_gemini_schema(v) for v in schema["anyOf"]]
    return out


def generate(prompt, schema):
    r = requests.post(
        f"{GEMINI_API}/{env('GEMINI_MODEL', 'gemini-2.5-flash')}:generateContent",
        headers={"x-goog-api-key": env("GEMINI_API_KEY")},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": to_gemini_schema(schema),
            },
        },
        timeout=180,
    )
    if not r.ok:
        raise RuntimeError(f"Gemini -> {r.status_code}: {r.text[:500]}")
    parts = r.json()["candidates"][0]["content"]["parts"]
    return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
