# Contributing

Thanks for helping out. Issues and pull requests are both welcome.

## Getting started

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # use a test Notion page and your own Gemini key
set -a && source .env && set +a
python process_inbox.py --dry-run
```

`--dry-run` classifies your Inbox and prints what it would create without writing anything, so use it while you work.

## Good first contributions

- **New LLM providers** (OpenAI, Claude, Ollama, ...). Everything model-specific lives in `classify()` in `process_inbox.py`. A provider takes the prompt and the JSON schema from `build_schema()` and returns the list of actions.
- **Route examples** for `routes.json` (books, gifts, journal, ...), added to the README.
- **Phone shortcuts** for Android or other platforms.

## Guidelines

- Keep it a small script with few dependencies. `requests` is the only one today.
- Never commit secrets or real database IDs. `.env` is git-ignored.
- Describe in the pull request how you tested it (a dry run is fine).
