"""Sends the built email through Gmail SMTP with an app password."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


def credentials() -> tuple[str, str]:
    user = os.environ.get("GMAIL_USER", "").strip()
    if user and "@" not in user:
        user += "@gmail.com"
    password = "".join(os.environ.get("GMAIL_APP_PASSWORD", "").split())  # Google displays it in groups of four
    if not (user and password):
        raise RuntimeError("set GMAIL_USER and GMAIL_APP_PASSWORD")
    return user, password


def recipients(only_me: bool, user: str) -> list[str]:
    listed = [a.strip() for a in os.environ.get("DIGEST_TO", "").split(",") if a.strip()]
    return [user] if only_me or not listed else listed


def model_alert(note: dict, repo: str, run_url: str) -> tuple[str, str]:
    """(subject, text) telling the owner the preferred model was unavailable and how to fix it."""
    used = note.get("used") or "<model-name>"
    steps = f"""Your preferred model, {note["wanted"]}, was not available, so this run used Copilot's default ({note.get("used") or "unknown"}).
Nothing is urgent: future runs keep falling back to the default. Credit use and quality may differ.

To fix it, run these in Terminal:

1. Make a current model your preference:
   gh variable set COPILOT_MODEL --body {used} --repo {repo}

2. Send yourself a test (goes only to you):
   gh workflow run weekly.yml --repo {repo}

3. If no new warning arrives, you're done.

Prefer a different model? See https://docs.github.com/en/copilot/reference/ai-models/supported-models
and use its ID in step 1 (lowercase with hyphens, like {used}).
"""
    if run_url:
        steps += f"\nRun log: {run_url}\n"
    return f"Weekend planner: model {note['wanted']} is unavailable", steps


def send(subject: str, text: str, body_html: str | None, only_me: bool) -> int:
    user, password = credentials()
    to = recipients(only_me, user)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, f"Weekend Planner <{user}>", ", ".join(to)
    msg.set_content(text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as server:
        server.login(user, password)
        server.send_message(msg)
    return len(to)
