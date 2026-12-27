"""Paths, preferences, weekend dates and the record of what has already been sent."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parent.parent
PREFS_PATH = ROOT / "config" / "preferences.yml"
HISTORY_PATH = ROOT / "data" / "history.json"
OUT_DIR = ROOT / "out"
FALLBACK_NOTE = "model-fallback.json"  # written when the preferred model was unavailable
TZ = ZoneInfo("America/New_York")
KEEP_WEEKENDS = 26  # must cover the longest rest period in preferences.yml


def load_prefs(path: Path = PREFS_PATH) -> dict:
    return yaml.safe_load(path.read_text())


def today() -> date:
    return datetime.now(TZ).date()


def weekend_for(day: date) -> tuple[date, date]:
    """(Friday, Sunday) of the coming weekend; on a Friday or Saturday, the current one."""
    saturday = day + timedelta(days=(5 - day.weekday()) % 7)
    return saturday - timedelta(days=1), saturday + timedelta(days=1)


def title_key(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", title.lower()))


def load_history(path: Path = HISTORY_PATH) -> dict:
    return json.loads(path.read_text()) if path.exists() else {"weekends": {}}


def resting(history: dict, friday: date, rules: dict) -> list[dict]:
    """Suggestions from earlier weekends that are still too recent to show again."""
    return [
        item
        for weekend, items in history["weekends"].items()
        for item in items
        if 0 < (friday - date.fromisoformat(weekend)).days // 7 <= rules[f"{item['kind']}_rest_weeks"]
    ]


def record_sent(friday: date, items: list[dict], path: Path = HISTORY_PATH) -> None:
    history = load_history(path)
    history["weekends"][friday.isoformat()] = [
        {"title": i["title"], "kind": "event" if i.get("kind") == "event" else "place",
         "town": i.get("town", ""), "url": i.get("url", "")}
        for i in items
    ]
    history["weekends"] = dict(sorted(history["weekends"].items())[-KEEP_WEEKENDS:])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, indent=1, ensure_ascii=False) + "\n")
