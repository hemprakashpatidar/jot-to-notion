"""Minimal Notion API client and property helpers."""

import time
from datetime import datetime

import requests

from .config import env

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


def notion(method, path, body=None):
    for attempt in range(5):
        r = requests.request(
            method,
            f"{NOTION_API}{path}",
            headers={
                "Authorization": f"Bearer {env('NOTION_TOKEN')}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
            },
            json=body,
            timeout=30,
        )
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(float(r.headers.get("Retry-After", 2 ** attempt)))
            continue
        if not r.ok:
            raise RuntimeError(f"Notion {method} {path} -> {r.status_code}: {r.text[:500]}")
        return r.json()
    raise RuntimeError(f"Notion {method} {path} kept failing")


def rich_text(text, url=None):
    item = {"text": {"content": str(text)[:2000]}}
    if url:
        item["text"]["link"] = {"url": url}
    return item


def property_value(kind, value):
    """Notion's JSON for one property value of the given type."""
    if kind == "title":
        return {"title": [rich_text(value)]}
    if kind == "rich_text":
        return {"rich_text": [rich_text(value)]}
    if kind == "number":
        return {"number": float(value)}
    if kind == "select":
        return {"select": {"name": str(value)}}
    if kind == "multi_select":
        return {"multi_select": [{"name": str(v)} for v in value]}
    if kind == "date":
        return {"date": {"start": value}}
    if kind == "checkbox":
        return {"checkbox": bool(value)}
    if kind == "url":
        return {"url": str(value)}
    raise ValueError(f"unsupported field type {kind!r}")


def create_page(database_id, properties):
    return notion("POST", "/pages", {"parent": {"database_id": database_id}, "properties": properties})


def fetch_new_notes(inbox_id, tz):
    """Inbox rows whose Status is empty or New, oldest first."""
    body = {
        "filter": {"or": [
            {"property": "Status", "select": {"is_empty": True}},
            {"property": "Status", "select": {"equals": "New"}},
        ]},
        "sorts": [{"timestamp": "created_time", "direction": "ascending"}],
        "page_size": 100,
    }
    notes = []
    while True:
        data = notion("POST", f"/databases/{inbox_id}/query", body)
        for page in data["results"]:
            text = "".join(t["plain_text"] for t in page["properties"]["Text"]["title"]).strip()
            captured = datetime.fromisoformat(page["created_time"].replace("Z", "+00:00")).astimezone(tz)
            notes.append({"id": page["id"], "text": text, "captured": captured})
        if not data.get("has_more"):
            return notes
        body["start_cursor"] = data["next_cursor"]


def mark(page_id, status, summary, links=()):
    """Set an Inbox row's Status and its Routed to text (with links to created rows)."""
    parts = [rich_text(summary)] if summary else []
    for i, (label, url) in enumerate(links):
        parts.append(rich_text(("" if i == 0 and not summary else " · ") + label, url))
    notion("PATCH", f"/pages/{page_id}", {"properties": {
        "Status": {"select": {"name": status}},
        "Routed to": {"rich_text": parts},
    }})
