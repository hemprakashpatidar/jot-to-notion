"""Command line.

    python -m jot_to_notion                  # process new Inbox notes
    python -m jot_to_notion --dry-run        # classify and print, write nothing
    python -m jot_to_notion setup <page>     # create the Inbox and route databases on a Notion page
"""

import argparse
from zoneinfo import ZoneInfo

from . import __version__, llm, notion, router
from .config import env, load_github_env, load_routes
from .notify import notify
from .setup_notion import run as run_setup

BATCH_SIZE = 50  # notes per LLM call; a normal run is one call


def run(dry_run):
    routes = load_routes()
    if not dry_run:
        for r in routes:  # fail before touching anything if a database ID is missing
            env(r["database"])
    tz = ZoneInfo(env("TIMEZONE", "Asia/Kolkata"))
    currency = env("DEFAULT_CURRENCY", "INR").upper()

    notes = notion.fetch_new_notes(env("INBOX_DB_ID"), tz)
    print(f"{len(notes)} new note(s)")
    if not notes:
        return

    totals = {"Done": 0, "Needs review": 0, "Error": 0}
    lines = []
    for start in range(0, len(notes), BATCH_SIZE):
        batch = notes[start:start + BATCH_SIZE]
        counts, batch_lines = router.process(batch, llm.classify(batch, routes, currency), routes, dry_run)
        for k, v in counts.items():
            totals[k] += v
        lines += batch_lines

    print(f"\nDone: {totals['Done']}  Needs review: {totals['Needs review']}  Error: {totals['Error']}"
          + ("  (dry run, nothing written)" if dry_run else ""))
    if not dry_run:
        notify(totals, lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="jot_to_notion", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"jot-to-notion {__version__}")
    parser.add_argument("--dry-run", action="store_true", help="classify and print, but write nothing to Notion")
    sub = parser.add_subparsers(dest="command")
    setup = sub.add_parser("setup", help="create the Inbox and one database per route on a Notion page")
    setup.add_argument("page", help="link or id of a Notion page shared with your integration")
    setup.add_argument("--skip", action="append", default=[], metavar="ROUTE",
                       help="don't create this route's database (use your existing one); repeatable")
    setup.add_argument("--no-inbox", action="store_true", help="don't create an Inbox (you already have one)")
    args = parser.parse_args(argv)

    load_github_env()
    if args.command == "setup":
        run_setup(load_routes(), args.page, args.skip, inbox=not args.no_inbox)
    else:
        run(args.dry_run)


if __name__ == "__main__":
    main()
