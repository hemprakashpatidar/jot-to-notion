"""One-time setup: create the Inbox and one database per route in routes.json.

    NOTION_TOKEN=ntn_... python setup_notion.py <link or id of a Notion page>
    NOTION_TOKEN=ntn_... python setup_notion.py <page> --skip expense   # you already have that database

The page must be shared with your integration (page ··· menu -> Connections).
Prints the database IDs to put in your .env and GitHub secrets.
"""

import argparse
import re
import sys

from process_inbox import load_routes, notion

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


def create(parent, name, properties):
    db = notion("POST", "/databases", {
        "parent": {"type": "page_id", "page_id": parent},
        "title": [{"text": {"content": name}}],
        "properties": properties,
    })
    return db["id"].replace("-", "")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("page", help="link or id of the Notion page to create the databases on")
    parser.add_argument("--skip", action="append", default=[], metavar="ROUTE",
                        help="don't create this route's database (use your existing one); repeatable")
    args = parser.parse_args()

    routes = load_routes()
    unknown = set(args.skip) - {r["name"] for r in routes}
    if unknown:
        sys.exit(f"No such route: {', '.join(sorted(unknown))}")
    parent = page_id(args.page)

    print("Add these to .env and to your GitHub repo secrets:\n")
    print(f"INBOX_DB_ID={create(parent, 'Inbox', INBOX)}")
    for route in routes:
        if route["name"] in args.skip:
            print(f"# {route['database']}: skipped, use your existing database's ID")
            continue
        name = route.get("title") or route["name"].replace("_", " ").title()
        print(f"{route['database']}={create(parent, name, route_properties(route))}")


if __name__ == "__main__":
    main()
