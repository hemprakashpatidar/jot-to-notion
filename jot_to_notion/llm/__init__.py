"""LLM providers. Each provider module exposes generate(prompt, schema) -> parsed JSON.

To add one: create llm/<name>.py with a generate() function, add it to PROVIDERS,
and document its env vars in the README.
"""

import importlib

from ..config import env
from ..prompt import build_prompt, build_schema

PROVIDERS = {"gemini": "gemini"}  # LLM_PROVIDER value -> module name


def get_provider(name=None):
    name = (name or env("LLM_PROVIDER", "gemini")).lower()
    if name not in PROVIDERS:
        raise SystemExit(f"Unknown LLM_PROVIDER {name!r}. Available: {', '.join(sorted(PROVIDERS))}")
    return importlib.import_module(f".{PROVIDERS[name]}", __name__)


def classify(notes, routes, currency):
    """One LLM call for a batch of notes. Returns a list of action dicts."""
    actions = get_provider().generate(build_prompt(notes, routes, currency), build_schema(routes))
    if not isinstance(actions, list):
        raise RuntimeError(f"Model returned {type(actions).__name__}, expected a list of actions")
    return [a for a in actions if isinstance(a, dict)]
