"""One-time setup: create the Inbox and one database per route in routes.json."""

import re
import sys

from .notion import notion

COLORS = ["blue", "green", "yellow", "orange", "red", "purple", "pink", "brown", "gray", "default"]

INBOX = {
    "Text": {"title": {}},
    "Captured": {"created_time": {}},
    "Status": {"select": {"options": [
        {"name": "New", "color": "blue"},
        {"name": "Done", "color": "green"},
        {"name": "Needs review", "color": "yellow"},
        {"name": "Error", "color": "red"},
    ]}},
    "Routed to": {"rich_text": {}},
}


def property_schema(spec):
    kind = spec["type"]
    if kind in ("select", "multi_select"):
        names = spec.get("options") or [spec["value"]]
        return {kind: {"options": [{"name": n, "color": COLORS[i % len(COLORS)]} for i, n in enumerate(names)]}}
    if kind == "number":
        return {"number": {"format": "number"}}
    return {kind: {}}


def route_properties(route):
    props = {name: property_schema(spec) for name, spec in {**route["fields"], **route.get("fixed", {})}.items()}
    props.update(route.get("setup_only", {}))
    return props


def page_id(link):
    ids = re.findall(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}",
                     link.split("?")[0].lower())
    if not ids:
        sys.exit("Couldn't find a page id in that link")
    return ids[-1].replace("-", "")


def create_database(parent, name, properties):
    db = notion("POST", "/databases", {
        "parent": {"type": "page_id", "page_id": parent},
        "title": [{"text": {"content": name}}],
        "properties": properties,
    })
    return db["id"].replace("-", "")


def run(routes, page, skip=(), inbox=True):
    unknown = set(skip) - {r["name"] for r in routes}
    if unknown:
        sys.exit(f"No such route: {', '.join(sorted(unknown))}")
    parent = page_id(page)

    print("Add these to .env and to your GitHub repo secrets:\n")
    if inbox:
        print(f"INBOX_DB_ID={create_database(parent, 'Inbox', INBOX)}")
    for route in routes:
        if route["name"] in skip:
            print(f"# {route['database']}: skipped, use your existing database's ID")
            continue
        name = route.get("title") or route["name"].replace("_", " ").title()
        print(f"{route['database']}={create_database(parent, name, route_properties(route))}")
