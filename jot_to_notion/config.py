"""Environment variables and the routes.json config."""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELD_TYPES = {"title", "rich_text", "number", "select", "multi_select", "date", "checkbox", "url"}


class ConfigError(Exception):
    pass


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


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def field_key(route, field):
    """Name of a field in the LLM's JSON output, e.g. expense__payment_method."""
    return f"{route['name']}__{slug(field)}"


def title_field(route):
    return next(f for f, spec in route["fields"].items() if spec["type"] == "title")


def validate_routes(routes):
    """Raise ConfigError if the routes list is malformed."""
    if not routes:
        raise ConfigError("no routes defined")
    names = set()
    for r in routes:
        name = r.get("name", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or "__" in name:
            raise ConfigError(f"route name {name!r} must be lowercase letters, digits and single underscores")
        if name in names or name == "unknown":
            raise ConfigError(f"route name {name!r} is used twice or reserved")
        names.add(name)
        for key in ("description", "database", "fields"):
            if not r.get(key):
                raise ConfigError(f"route {name!r} needs {key!r}")
        keys = set()
        for fname, spec in r["fields"].items():
            if spec.get("type") not in FIELD_TYPES:
                raise ConfigError(f"{name}.{fname}: type must be one of {sorted(FIELD_TYPES)}")
            if spec["type"] in ("select", "multi_select") and not spec.get("options"):
                raise ConfigError(f"{name}.{fname}: a {spec['type']} field needs 'options'")
            if slug(fname) in keys:
                raise ConfigError(f"{name}.{fname}: two fields have the same name once simplified")
            keys.add(slug(fname))
        if sum(spec["type"] == "title" for spec in r["fields"].values()) != 1:
            raise ConfigError(f"route {name!r} needs exactly one field of type 'title'")
        for fname, spec in r.get("fixed", {}).items():
            if spec.get("type") not in FIELD_TYPES or "value" not in spec:
                raise ConfigError(f"{name}.{fname}: a fixed property needs a valid 'type' and a 'value'")


def load_routes(path=None):
    path = path or env("ROUTES_FILE", os.path.join(ROOT, "routes.json"))
    with open(path, encoding="utf-8") as f:
        routes = json.load(f).get("routes", [])
    try:
        validate_routes(routes)
    except ConfigError as e:
        sys.exit(f"{path}: {e}")
    return routes


def expand(value, note):
    """Fill {captured}, {note} and ${ENV_VAR} placeholders in a default or fixed value."""
    if not isinstance(value, str):
        return value
    value = value.replace("{captured}", note["captured"].date().isoformat()).replace("{note}", note["text"])
    return re.sub(r"\$\{(\w+)\}", lambda m: env(m.group(1)), value)
