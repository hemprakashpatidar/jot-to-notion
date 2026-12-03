"""Push a run summary to ntfy.sh."""

import os

import requests

NTFY_API = "https://ntfy.sh"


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
