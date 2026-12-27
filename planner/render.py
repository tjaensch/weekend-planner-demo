"""Builds the HTML and plain-text email. The AI supplies data only; all markup comes from the template."""
from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import quote_plus

from jinja2 import Environment, FileSystemLoader

from .config import ROOT


def date_range(friday: date, sunday: date) -> str:
    if friday.month == sunday.month:
        return f"{friday:%B} {friday.day}–{sunday.day}"
    return f"{friday:%B} {friday.day} – {sunday:%B} {sunday.day}"


def _with_map(item: dict) -> dict:
    place = f"{item.get('venue') or item['title']}, {item.get('town', '')}, {item.get('state', '')}"
    return {**item, "map": "https://www.google.com/maps/search/?api=1&query=" + quote_plus(place)}


def context(prefs: dict, digest: dict) -> dict:
    friday, sunday = date.fromisoformat(digest["friday"]), date.fromisoformat(digest["sunday"])
    items = [_with_map(i) for i in digest["items"]]
    top = digest["top"]
    sections = [{**s, "entries": [i for n, i in enumerate(items) if i["section"] == s["id"] and n not in top]}
                for group in prefs["research"] for s in group]
    return {
        "dates": date_range(friday, sunday),
        "ahead_dates": date_range(friday + timedelta(days=7), sunday + timedelta(days=7)),
        "ahead": [_with_map(i) for i in digest.get("ahead", [])],
        "home": prefs["home"]["label"],
        "owner": prefs.get("copyright_owner"),
        "year": friday.year,
        "intro": digest["intro"],
        "weather": digest["weather"],
        "top": [items[n] for n in top],
        "sections": [s for s in sections if s["entries"]],
    }


def _plain(item: dict) -> str:
    facts = " | ".join(x for x in (item.get("when"), item.get("town"), f"~{item['drive_minutes']} min", item.get("cost")) if x)
    last = " [Last chance]" if item.get("last_chance") else ""
    return f"- {item['title']}{last}\n  {facts}\n  {item.get('details', '')}\n  {item['url']}"


def render(prefs: dict, digest: dict) -> tuple[str, str, str]:
    """(subject, plain text, HTML)."""
    ctx = context(prefs, digest)
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    body = env.get_template("email.html.j2").render(**ctx)

    lines = [f"Your weekend, {ctx['dates']}", "", ctx["intro"], ""]
    lines += [f"{p['day']}: {p['summary']}, {p['temp']}°F, {p['rain']}% rain" for p in ctx["weather"]]
    lines += ["", "TOP PICKS"] + [_plain(t) for t in ctx["top"]]
    for section in ctx["sections"]:
        lines += ["", section["title"].upper()] + [_plain(i) for i in section["entries"]]
    if ctx["ahead"]:
        lines += ["", f"LOOKING AHEAD: {ctx['ahead_dates']}"] + [_plain(i) for i in ctx["ahead"]]
    if ctx["owner"]:
        lines += ["", f"© {ctx['year']} {ctx['owner']}"]
    return f"Your weekend plan: {ctx['dates']}", "\n".join(lines) + "\n", body
