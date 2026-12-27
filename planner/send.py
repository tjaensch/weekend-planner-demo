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


def send(subject: str, text: str, body_html: str, only_me: bool) -> int:
    user, password = credentials()
    to = recipients(only_me, user)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, f"Weekend Planner <{user}>", ", ".join(to)
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as server:
        server.login(user, password)
        server.send_message(msg)
    return len(to)
