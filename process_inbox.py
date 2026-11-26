"""Route new notes from a Notion Inbox into your other Notion databases.

What a note can become (expense, todo, watchlist, ... anything you add) is defined in
routes.json. Every Inbox row whose Status is empty or "New" is classified with a single
LLM call, the matching rows are created, and each Inbox row is marked Done / Needs review / Error.

    python process_inbox.py            # process for real
    python process_inbox.py --dry-run  # classify and print, write nothing
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models"
NTFY_API = "https://ntfy.sh"

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_CONFIDENCE = 0.6
BATCH_SIZE = 50  # notes per LLM call; a normal run is one call
FIELD_TYPES = {"title", "rich_text", "number", "select", "multi_select", "date", "checkbox", "url"}


def env(name, default=None):
    value = os.environ.get(name) or default  # GitHub passes unset vars as ""
    if value is None:
        sys.exit(f"Missing environment variable {name}")
    return value


def load_github_env():
    """In Actions, the workflow passes all secrets and variables as JSON so new routes need no workflow edit."""
    for blob in ("SECRETS_JSON", "VARS_JSON"):
        for key, value in json.loads(os.environ.get(blob) or "{}").items():
            if isinstance(value, str) and value and not os.environ.get(key):
                os.environ[key] = value


# ---------- Routes config ----------

def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def field_key(route, field):
    """Name of a field in the LLM's JSON output, e.g. expense__payment_method."""
    return f"{route['name']}__{slug(field)}"


def load_routes(path=None):
    path = path or env("ROUTES_FILE", os.path.join(HERE, "routes.json"))
    with open(path, encoding="utf-8") as f:
        routes = json.load(f)["routes"]

    def fail(msg):
        sys.exit(f"{path}: {msg}")

    names = set()
    for r in routes:
        name = r.get("name", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or "__" in name:
            fail(f"route name {name!r} must be lowercase letters, digits and single underscores")
        if name in names or name == "unknown":
            fail(f"route name {name!r} is used twice or reserved")
        names.add(name)
        for key in ("description", "database", "fields"):
            if not r.get(key):
                fail(f"route {name!r} needs {key!r}")
        titles = [f for f, spec in r["fields"].items() if spec.get("type") == "title"]
        if len(titles) != 1:
            fail(f"route {name!r} needs exactly one field of type 'title'")
        keys = set()
        for fname, spec in {**r["fields"], **r.get("fixed", {})}.items():
            if spec.get("type") not in FIELD_TYPES:
                fail(f"{name}.{fname}: type must be one of {sorted(FIELD_TYPES)}")
            if spec["type"] in ("select", "multi_select") and not spec.get("options") and fname in r["fields"]:
                fail(f"{name}.{fname}: a {spec['type']} field needs 'options'")
            if fname in r["fields"]:
                if slug(fname) in keys:
                    fail(f"{name}.{fname}: two fields have the same name once simplified")
                keys.add(slug(fname))
    if not routes:
        fail("no routes defined")
    return routes


def expand(value, note):
    """Fill {captured}, {note} and ${ENV_VAR} placeholders in a default or fixed value."""
    if not isinstance(value, str):
        return value
    value = value.replace("{captured}", note["captured"].date().isoformat()).replace("{note}", note["text"])
    return re.sub(r"\$\{(\w+)\}", lambda m: env(m.group(1)), value)


# ---------- Notion ----------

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


def notion_value(kind, value):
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


def fetch_new_notes(tz):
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
        data = notion("POST", f"/databases/{env('INBOX_DB_ID')}/query", body)
        for page in data["results"]:
            text = "".join(t["plain_text"] for t in page["properties"]["Text"]["title"]).strip()
            captured = datetime.fromisoformat(page["created_time"].replace("Z", "+00:00")).astimezone(tz)
            notes.append({"id": page["id"], "text": text, "captured": captured})
        if not data.get("has_more"):
            return notes
        body["start_cursor"] = data["next_cursor"]


def mark(page_id, status, summary, links=()):
    parts = [rich_text(summary)] if summary else []
    for i, (label, url) in enumerate(links):
        parts.append(rich_text(("" if i == 0 and not summary else " · ") + label, url))
    notion("PATCH", f"/pages/{page_id}", {"properties": {
        "Status": {"select": {"name": status}},
        "Routed to": {"rich_text": parts},
    }})


# ---------- LLM ----------

PROMPT = """You sort quick notes captured on a phone into actions.
Default currency is {currency}.

Each note has an index, the local date and weekday it was captured, and its text.
Resolve relative dates ("yesterday", "by friday", "next week") against the capture date. Write dates as YYYY-MM-DD.
One note can contain several actions ("paid 300 for lunch, add Dune to watchlist"): return one action per thing, each with that note's index.

Kinds. For each action set "kind" and fill only the fields that start with that kind's name:
{kinds}
- unknown: fits none of the above.

If an action matches its kind's "send to review when" rule, set review_reason to a short explanation.
confidence = 0 to 1, how sure you are about the kind and the fields. Go below 0.6 if the note is ambiguous.

Notes:
{notes}"""

LLM_TYPES = {"title": "STRING", "rich_text": "STRING", "url": "STRING", "date": "STRING",
             "number": "NUMBER", "checkbox": "BOOLEAN", "select": "STRING", "multi_select": "ARRAY"}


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


def build_schema(routes):
    props = {
        "note": {"type": "INTEGER"},
        "kind": {"type": "STRING", "enum": [r["name"] for r in routes] + ["unknown"]},
        "confidence": {"type": "NUMBER"},
        "review_reason": {"type": "STRING"},
    }
    for r in routes:
        for fname, spec in r["fields"].items():
            prop = {"type": LLM_TYPES[spec["type"]]}
            if spec["type"] == "select":
                prop["enum"] = spec["options"]
            if spec["type"] == "multi_select":
                prop["items"] = {"type": "STRING", "enum": spec["options"]}
            props[field_key(r, fname)] = prop
    return {"type": "ARRAY", "items": {"type": "OBJECT", "properties": props,
                                       "required": ["note", "kind", "confidence"]}}


def classify(notes, routes, currency):
    """One LLM call for a batch of notes. Gemini today; other providers would slot in here."""
    listing = "\n".join(
        json.dumps({"i": i, "captured": n["captured"].strftime("%Y-%m-%d %A %H:%M"), "text": n["text"]},
                   ensure_ascii=False)
        for i, n in enumerate(notes)
    )
    prompt = PROMPT.format(currency=currency, kinds=describe_routes(routes), notes=listing)
    r = requests.post(
        f"{GEMINI_API}/{env('GEMINI_MODEL', 'gemini-2.5-flash')}:generateContent",
        headers={"x-goog-api-key": env("GEMINI_API_KEY")},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": build_schema(routes),
            },
        },
        timeout=180,
    )
    if not r.ok:
        raise RuntimeError(f"Gemini -> {r.status_code}: {r.text[:500]}")
    parts = r.json()["candidates"][0]["content"]["parts"]
    return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))


# ---------- Routing ----------

def clean(spec, value):
    """Normalise one LLM value for a field; None when it's missing or unusable."""
    kind = spec["type"]
    if value is None or value == "" or value == []:
        return None
    if kind == "title":
        value = str(value).strip()
        return value[:1].upper() + value[1:] or None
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
        match = {o.lower(): o for o in spec["options"]}.get(str(value).lower())
        return match
    if kind == "multi_select":
        allowed = {o.lower(): o for o in spec["options"]}
        picked = [allowed[str(v).lower()] for v in value if str(v).lower() in allowed]
        return picked or None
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
        props[fname] = notion_value(spec["type"], value)
        values[fname] = value
    for fname, spec in route.get("fixed", {}).items():
        props[fname] = notion_value(spec["type"], expand(spec["value"], note))

    def fmt(m):
        v = values.get(m.group(1), "")
        return f"{v:g}" if isinstance(v, float) else str(v)

    title_field = next(f for f, s in route["fields"].items() if s["type"] == "title")
    label = re.sub(r"\{([^}]+)\}", fmt, route.get("label") or f"{route['name']}: {{{title_field}}}")
    return props, label.strip()


def review_reason(actions, routes_by_name):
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
    routes_by_name = {r["name"]: r for r in routes}
    by_note = {}
    for a in actions:
        by_note.setdefault(a.get("note"), []).append(a)

    counts = {"Done": 0, "Needs review": 0, "Error": 0}
    lines = []  # for the push summary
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
                mark(note["id"], "Needs review", reason)
            continue

        try:
            pages = [(routes_by_name[a["kind"]], *build_page(routes_by_name[a["kind"]], a, note)) for a in mine]
            links = []
            for route, props, label in pages:
                print(f"    -> {label}")
                if dry_run:
                    print("       " + json.dumps(props, ensure_ascii=False))
                    continue
                page = notion("POST", "/pages", {"parent": {"database_id": env(route["database"])},
                                                 "properties": props})
                links.append((label, page["url"]))
            if not dry_run:
                mark(note["id"], "Done", "", links)
            counts["Done"] += 1
            lines.extend(label for _, _, label in pages)
        except Exception as e:  # keep going; one bad note shouldn't stop the run
            print(f"    -> Error: {e}")
            counts["Error"] += 1
            lines.append(f"Error: {note['text']} ({e})")
            if not dry_run:
                mark(note["id"], "Error", str(e)[:500])
    return counts, lines


# ---------- Push summary ----------

def notify(totals, lines):
    """Send a run summary to ntfy.sh. Skipped when NTFY_TOPIC is unset; never fails the run."""
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        return
    problems = totals["Needs review"] + totals["Error"]
    head = f"Filed {totals['Done']} · Needs review {totals['Needs review']} · Error {totals['Error']}"
    body = "\n".join([head, ""] + lines)
    # Headers must be latin-1, so keep them ASCII; the body is UTF-8
    headers = {"Title": f"Inbox: {totals['Done']} filed" + (f", {problems} to check" if problems else "")}
    if os.environ.get("INBOX_DB_ID"):
        headers["Click"] = f"https://www.notion.so/{os.environ['INBOX_DB_ID'].replace('-', '')}"
    if problems:
        headers["Priority"] = "high"
    body = body.encode("utf-8")[:4000].decode("utf-8", "ignore")  # ntfy turns longer bodies into attachments
    try:
        r = requests.post(f"{NTFY_API}/{topic}", data=body.encode("utf-8"), headers=headers, timeout=15)
        r.raise_for_status()
        print("Sent push summary")
    except Exception as e:  # a missed push isn't worth failing the run
        print(f"Push failed: {e}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="classify and print, but write nothing to Notion")
    args = parser.parse_args()

    load_github_env()
    routes = load_routes()
    if not args.dry_run:
        for r in routes:  # fail before touching anything if a database ID is missing
            env(r["database"])
    tz = ZoneInfo(env("TIMEZONE", "Asia/Kolkata"))
    currency = env("DEFAULT_CURRENCY", "INR").upper()

    notes = fetch_new_notes(tz)
    print(f"{len(notes)} new note(s)")
    if not notes:
        return

    totals = {"Done": 0, "Needs review": 0, "Error": 0}
    lines = []
    for start in range(0, len(notes), BATCH_SIZE):
        batch = notes[start:start + BATCH_SIZE]
        counts, batch_lines = process(batch, classify(batch, routes, currency), routes, args.dry_run)
        for k, v in counts.items():
            totals[k] += v
        lines += batch_lines

    print(f"\nDone: {totals['Done']}  Needs review: {totals['Needs review']}  Error: {totals['Error']}"
          + ("  (dry run, nothing written)" if args.dry_run else ""))
    if not args.dry_run:
        notify(totals, lines)


if __name__ == "__main__":
    main()
