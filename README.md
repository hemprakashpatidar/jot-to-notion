# jot-to-notion

**Jot it down now, have it filed in Notion later.**

Type or dictate a quick note on your phone: an expense, a movie someone recommended, a thing to do. On a schedule you choose, a GitHub Action reads your Notion Inbox, has an LLM work out what each note is, and files it in the right Notion database with the fields filled in.

| You type | It becomes |
|---|---|
| `spent 450 on swiggy via upi` | **Expenses** → Swiggy · ₹450 · Food & Dining · UPI · today |
| `got 2000 from rahul for the trip` | **Expenses** → Rahul trip share · ₹2000 · Income |
| `watch Past Lives, Priya recommended` | **Watchlist** → Past Lives · Movie · note "Priya recommended" |
| `call dentist by friday` | **Todos** → Call dentist · due Friday |
| `paid 300 for lunch, add Dune to watchlist` | both an expense and a watchlist entry |

Expenses, Watchlist and Todos are only the defaults. **What a note can become is defined in [`routes.json`](routes.json)**, so you can add books to read, gift ideas, journal entries, contacts, or anything else that fits a Notion database, without touching the code.

```
Phone shortcut ──▶ Notion Inbox ──(scheduled GitHub Action + LLM)──▶ your Notion databases
```

- **Free to run.** It uses GitHub Actions and the Gemini API's free tier, with no server to host. Each run sends all its notes in **one** LLM call.
- **Safe by default.** If the model is unsure about any part of a note, nothing is created and the note is flagged for you to review.
- **Built for India, works anywhere.** Defaults are INR and IST with UPI-style payment methods. Change them with two settings.

> **Status:** live and in active use. Gemini is supported today; **support for other models (OpenAI, Claude, local models through Ollama, and more) is on the roadmap.** Contributions are welcome. See [Roadmap](#roadmap) and [Contributing](CONTRIBUTING.md).

## Contents

- [How the Inbox works](#how-the-inbox-works)
- [Setup](#setup-about-15-minutes)
- [Adding your own routes](#adding-your-own-routes)
- [Settings](#settings)
- [Roadmap](#roadmap)
- [Contributing](#contributing)

## How the Inbox works

| Status | Meaning |
|---|---|
| *(empty)* / **New** | Gets picked up on the next run |
| **Done** | Filed. *Routed to* links to the created row(s) |
| **Needs review** | The model wasn't sure, so nothing was created. Edit the text and set Status to **New** to retry |
| **Error** | Something failed (the message is in *Routed to*). Fix it, then set Status to **New** |

A note is handled all-or-nothing: if any part of it is doubtful, nothing from it is created, so a retry can't create duplicates.

After a run that processed notes you can get a push notification (optional, see step 5):

```
Filed 2 · Needs review 1 · Error 0

Expense: Swiggy dinner 450
Watchlist: Dune
Needs review: paid 20 dollars for hosting (amount is in USD)
```

## Setup (about 15 minutes)

You need a Notion account, a GitHub account and a free [Gemini API key](https://aistudio.google.com/apikey).

### 1. Get the code
Click **Use this template → Create a new repository** at the top of this page and set it to **Private**.

> **Keep your copy private, and don't fork.** Each run prints your notes in the Actions log, and anyone can read the logs of a public repository. Forks of a public repository are always public. Fork only to contribute code.

Then clone your copy:

```bash
git clone https://github.com/<you>/jot-to-notion.git
cd jot-to-notion
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Notion
1. Create an integration at <https://www.notion.so/profile/integrations>. Choose **Internal**, then copy the token (`ntn_...`).
2. Create an empty page, e.g. "Life Inbox". Open its **··· → Connections**, then add your integration.
3. Create the Inbox and one database per route on that page:
   ```bash
   NOTION_TOKEN=ntn_xxx python -m jot_to_notion setup "https://www.notion.so/Life-Inbox-<page id>"
   ```
   It prints `INBOX_DB_ID=...` plus one ID per route.

> **Already have an Expenses or Todos database you like?** Skip creating it with `--skip expense` (repeatable), share that database with your integration, and use its ID. Then edit that route in `routes.json` so its field names, types and options match your database. See [Adding your own routes](#adding-your-own-routes).

### 3. Try it locally
```bash
cp .env.example .env   # fill in the token, Gemini key and IDs
set -a && source .env && set +a
python -m jot_to_notion --dry-run   # shows what it would do, writes nothing
python -m jot_to_notion
```
Add a few rows to the Inbox by hand first so there is something to process.

### 4. GitHub Actions
1. In your private repository, go to **Settings → Secrets and variables → Actions**.
2. Under **Secrets**, add `NOTION_TOKEN`, `GEMINI_API_KEY`, `INBOX_DB_ID` and each route's database ID (`EXPENSES_DB_ID`, `WATCHLIST_DB_ID`, `TODOS_DB_ID`). Add `NTFY_TOPIC` too if you set up step 6.
3. Under **Variables**, optionally set `RUN_HOURS`, `TIMEZONE`, `DEFAULT_CURRENCY` (see [Settings](#settings)).
4. Go to **Actions → Process inbox → Run workflow** to test it now. Tick *dry run* first if you like.

By default it runs **once a day at 23:00** in your timezone. To run more often, set the `RUN_HOURS` variable, e.g. `9,14,19,23`. No need to edit the workflow. Scheduled runs fail until the secrets are set.

To check the time, the workflow wakes up every hour. That uses roughly 750 of the 2,000 free Actions minutes a private repository gets each month on GitHub Free.

> GitHub pauses scheduled workflows in repositories with no activity for 60 days. If yours stops, re-enable it on the Actions tab.

### 5. Phone shortcut

**iPhone:** create a Shortcut called **Note** with these actions:

1. **Ask for Input**: Text, prompt "Note?"
2. **Get Contents of URL**
   - URL: `https://api.notion.com/v1/pages`
   - Method: **POST**
   - Headers:
     - `Authorization`: `Bearer ntn_xxx`
     - `Notion-Version`: `2022-06-28`
     - `Content-Type`: `application/json`
   - Request Body: **JSON**
     - `parent` (Dictionary)
       - `database_id` (Text): *your INBOX_DB_ID*
     - `properties` (Dictionary)
       - `Text` (Dictionary)
         - `title` (Array)
           - Item 1 (Dictionary)
             - `text` (Dictionary)
               - `content` (Text): **Provided Input**
3. *(optional)* **Show Notification**: "Saved ✓"

Then say "Hey Siri, Note", put it on the Action Button or Back Tap, or turn on **Show in Share Sheet** to share an IMDb link or a text straight into it.

**Android or anything else:** send the same POST request with HTTP Shortcuts, Tasker or `curl`. You can also type straight into the Inbox in the Notion app.

### 6. Push summary (optional)
Each run that processed notes can send a summary through [ntfy.sh](https://ntfy.sh) (free, no account).

1. Install the **ntfy** app (iOS or Android).
2. Pick a long random topic name: `python3 -c "import secrets; print('inbox-' + secrets.token_hex(8))"`. Anyone who knows the topic can read your notifications, so don't use something guessable.
3. In the app, subscribe to that topic on `ntfy.sh` and allow notifications.
4. Add it as the `NTFY_TOPIC` secret (and to `.env` for local runs).

Test it with `curl -d "hello" https://ntfy.sh/<your topic>`. Pushes are high priority when something needs review or failed. Dry runs never send one, and a failed push never fails the run.

## Adding your own routes

Each entry in [`routes.json`](routes.json) is one thing a note can become. For example, a reading list:

```json
{
  "name": "book",
  "title": "Reading list",
  "description": "A book to read.",
  "database": "BOOKS_DB_ID",
  "label": "Book: {Title}",
  "fields": {
    "Title":  {"type": "title", "describe": "the book's title"},
    "Author": {"type": "rich_text", "describe": "only if mentioned or you are sure"},
    "Genre":  {"type": "select", "options": ["Fiction", "Non-fiction", "Other"], "default": "Other"}
  },
  "fixed": {
    "Status": {"type": "select", "value": "To read", "options": ["To read", "Reading", "Read"]}
  }
}
```

Then:
1. Create the database: run `python -m jot_to_notion setup <page> --no-inbox --skip expense --skip movie --skip todo` (skip every route you already have), or create it by hand with matching properties.
2. Add its ID as a secret named after `database` (here `BOOKS_DB_ID`). The workflow passes every secret through, so you don't need to edit it.

| Key | Meaning |
|---|---|
| `name` | Lowercase id, used in the prompt (`book`) |
| `title` | Name of the database `setup` creates |
| `description` | Tells the model what belongs here. Be specific |
| `database` | Name of the env var / secret holding the database ID |
| `label` | Text for *Routed to* and the push, with `{Field}` placeholders |
| `review_when` | Optional rule. When it holds, the note goes to **Needs review** instead |
| `fields` | Properties the model fills. `type` is `title` (exactly one), `rich_text`, `number`, `select`, `multi_select`, `date`, `checkbox` or `url`. Optional: `describe`, `options` (for selects), `default`, `required` |
| `fixed` | Properties set to the same `value` on every row, e.g. a Status |
| `setup_only` | Raw Notion property schemas only `setup` uses, e.g. `{"Added": {"created_time": {}}}` |

Defaults and fixed values can use `{captured}` (the note's date), `{note}` (its text) and `${ENV_VAR}`. For example, an expense app that needs a user id on each row could use `"fixed": {"userId": {"type": "rich_text", "value": "${EXPENSE_USER_ID}"}}`.

## Settings

Set these in `.env` for local runs, or as GitHub **Variables** (or Secrets) for Actions.

| Variable | Default | |
|---|---|---|
| `RUN_HOURS` | `23` | Local hours to run at, comma-separated, e.g. `9,14,19,23` (Actions only) |
| `TIMEZONE` | `Asia/Kolkata` | Used for run hours and to read dates like "yesterday" or "friday" |
| `DEFAULT_CURRENCY` | `INR` | Currency the model assumes |
| `LLM_PROVIDER` | `gemini` | Which model provider to use. Only `gemini` today, more coming |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Any Gemini model with JSON output |
| `NTFY_TOPIC` | *(none)* | ntfy.sh topic for push summaries |
| `ROUTES_FILE` | `routes.json` | Use a different routes file |

## Roadmap

- [ ] **More LLM providers**: OpenAI, Anthropic Claude, OpenRouter and local models through Ollama, picked with one setting
- [ ] Inbox sources beyond Notion (Telegram bot, email)
- [ ] Attach links and images (an IMDb link becomes a watchlist entry with poster and year)
- [ ] A one-command setup for new routes

Have an idea? [Open an issue](../../issues).

## Project structure

```
jot_to_notion/
├── __main__.py      # command line: run, --dry-run, setup
├── config.py        # env vars, loading and checking routes.json
├── notion.py        # Notion API client
├── prompt.py        # prompt and JSON schema built from the routes
├── router.py        # turns model output into Notion rows; review rules
├── notify.py        # ntfy push summary
├── setup_notion.py  # creates the Notion databases
└── llm/             # one module per model provider (gemini.py today)
tests/               # offline tests, no API keys needed
routes.json          # what a note can become
```

## Contributing

Bug reports, new route examples and provider integrations are all welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
