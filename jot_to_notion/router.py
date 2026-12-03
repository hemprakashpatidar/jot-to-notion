"""Turn classified actions into Notion rows and Inbox statuses."""

import json
import re
from datetime import date

from . import notion
from .config import env, expand, field_key, title_field

MIN_CONFIDENCE = 0.6


def clean(spec, value):
    """Normalise one LLM value for a field; None when it's missing or unusable."""
    kind = spec["type"]
    if value is None or value == "" or value == []:
        return None
    if kind == "title":
        value = str(value).strip()
        return (value[:1].upper() + value[1:]) or None
    if kind == "date":
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError:
            return None
    if kind == "number":
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    if kind == "select":
        return {o.lower(): o for o in spec["options"]}.get(str(value).lower())
    if kind == "multi_select":
        allowed = {o.lower(): o for o in spec["options"]}
        return [allowed[str(v).lower()] for v in value if str(v).lower() in allowed] or None
    return value


def build_page(route, action, note):
    """Return (Notion properties, short label) for one action."""
    props, values = {}, {}
    for fname, spec in route["fields"].items():
        value = clean(spec, action.get(field_key(route, fname)))
        if value is None and "default" in spec:
            value = clean(spec, expand(spec["default"], note))
        if value is None and spec["type"] == "title":
            value = clean(spec, note["text"])
        if value is None:
            if spec.get("required") or spec["type"] == "title":
                raise ValueError(f"{route['name']} without {fname}")
            continue
        props[fname] = notion.property_value(spec["type"], value)
        values[fname] = value
    for fname, spec in route.get("fixed", {}).items():
        props[fname] = notion.property_value(spec["type"], expand(spec["value"], note))

    def fmt(m):
        v = values.get(m.group(1), "")
        return f"{v:g}" if isinstance(v, float) else str(v)

    template = route.get("label") or f"{route['name']}: {{{title_field(route)}}}"
    return props, re.sub(r"\{([^}]+)\}", fmt, template).strip()


def review_reason(actions, routes_by_name):
    """Why a note's actions shouldn't be filed, or None if they're fine."""
    if not actions:
        return "The model returned nothing for this note"
    for a in actions:
        if a.get("kind") not in routes_by_name:
            return "Couldn't tell what this is"
        if a.get("review_reason"):
            return a["review_reason"]
        if a.get("confidence", 0) < MIN_CONFIDENCE:
            return f"Unsure ({a['kind']}, confidence {a.get('confidence', 0):.2f})"
    return None


def process(notes, actions, routes, dry_run):
    """File each note's actions. Returns (counts by status, summary lines for the push)."""
    routes_by_name = {r["name"]: r for r in routes}
    by_note = {}
    for a in actions:
        by_note.setdefault(a.get("note"), []).append(a)

    counts = {"Done": 0, "Needs review": 0, "Error": 0}
    lines = []
    for i, note in enumerate(notes):
        mine = by_note.get(i, [])
        print(f"\n[{i}] {note['text']!r}")

        # All-or-nothing per note: if any part is doubtful, create nothing so a retry can't duplicate.
        reason = "Empty note" if not note["text"] else review_reason(mine, routes_by_name)
        if reason:
            print(f"    -> Needs review: {reason}")
            counts["Needs review"] += 1
            lines.append(f"Needs review: {note['text']} ({reason})")
            if not dry_run:
                notion.mark(note["id"], "Needs review", reason)
            continue

        try:
            pages = [(routes_by_name[a["kind"]], *build_page(routes_by_name[a["kind"]], a, note)) for a in mine]
            links = []
            for route, props, label in pages:
                print(f"    -> {label}")
                if dry_run:
                    print("       " + json.dumps(props, ensure_ascii=False))
                    continue
                page = notion.create_page(env(route["database"]), props)
                links.append((label, page["url"]))
            if not dry_run:
                notion.mark(note["id"], "Done", "", links)
            counts["Done"] += 1
            lines.extend(label for _, _, label in pages)
        except Exception as e:  # keep going; one bad note shouldn't stop the run
            print(f"    -> Error: {e}")
            counts["Error"] += 1
            lines.append(f"Error: {note['text']} ({e})")
            if not dry_run:
                notion.mark(note["id"], "Error", str(e)[:500])
    return counts, lines
