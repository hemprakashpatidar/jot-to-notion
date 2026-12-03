# Contributing

Thanks for helping out. Issues and pull requests are both welcome.

## Getting started

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest          # offline, no API keys needed
ruff check .
```

To try it against real Notion, use a test page and your own Gemini key:

```bash
cp .env.example .env
set -a && source .env && set +a
python -m jot_to_notion --dry-run   # classifies your Inbox and prints, writes nothing
```

CI runs `ruff check` and `pytest` on every pull request.

## Adding an LLM provider

Providers live in `jot_to_notion/llm/`, one module each. Adding OpenAI, Claude, Ollama or another provider takes three steps:

1. Create `jot_to_notion/llm/<name>.py` with `generate(prompt, schema)`. It gets the prompt text and a schema (JSON Schema with lowercase types, plus `nullable`) for the list of actions, and returns the parsed JSON list. See `gemini.py`.
2. Add it to `PROVIDERS` in `jot_to_notion/llm/__init__.py`.
3. Document its env vars (API key, model) in the README's Settings table.

Keep it to plain `requests` calls where you can, so the project keeps a single dependency.

## Other good first contributions

- Route examples for `routes.json` (books, gifts, journal, ...), added to the README
- Phone shortcuts for Android or other platforms
- Tests for anything that isn't covered yet

## Guidelines

- Keep it small and readable. No framework, few dependencies.
- Never commit secrets or real database IDs. `.env` is git-ignored.
- Add or update tests for behaviour changes, and say in the pull request how you tested it.
