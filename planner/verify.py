"""Checks AI suggestions in code: right weekend, in range, not repeated, and backed by a page that loads."""
from __future__ import annotations

import html
import ipaddress
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.parse import urlparse

import requests

from .config import title_key

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36"
STOPWORDS = {"the", "and", "for", "with", "at", "of", "in", "on", "a", "an", "to"}
MAX_LONG_DRIVES = 2
ROUNDUP = re.compile(r"things-to-do|this-weekend|weekend-guide|do-not-miss|best-of|^(events|calendar|events-calendar)$", re.I)
EXCERPT = 7000


def _date(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _minutes(value: object) -> int:
    try:
        return int(float(str(value)))
    except (ValueError, OverflowError):
        return 0


def safe_url(url: str) -> bool:
    parts = urlparse(url)
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or "." not in host or host.endswith((".local", ".internal")):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


def specific_link(item: dict) -> bool:
    """Rules out list articles and calendar indexes, and home pages offered as an event's page."""
    segments = [s for s in urlparse(str(item.get("url", ""))).path.split("/") if s]
    if not segments:
        return item.get("kind") != "event"
    return not ROUNDUP.search(segments[-1])


def final_weekend(item: dict, friday: date, sunday: date) -> bool:
    """A longer-running event that ends this weekend."""
    start, end = _date(item.get("start_date")), _date(item.get("end_date"))
    return bool(item.get("kind") == "event" and start and end and start < friday <= end <= sunday)


def starting_after(items: list[dict], day: date) -> list[dict]:
    """Events that haven't begun by `day`, so a look-ahead doesn't repeat what's already on."""
    return [i for i in items if i.get("kind") == "event" and (_date(i.get("start_date")) or date.max) > day]


def same_thing(a: dict, b: dict) -> bool:
    """Looser than same_listing, because wording drifts from week to week."""
    towns = title_words(a.get("town", "")), title_words(b.get("town", ""))
    if all(towns) and not towns[0] & towns[1]:
        return False
    x, y = ({w for w in title_words(i["title"]) if not re.fullmatch(r"20\d\d", w)} for i in (a, b))
    shorter = min(len(x), len(y))
    return same_listing(a, b) or (shorter >= 2 and len(x & y) / shorter >= 0.8)


def fits(item: dict, prefs: dict, friday: date, sunday: date, resting: list[dict]) -> bool:
    if not str(item.get("title", "")).strip() or not safe_url(str(item.get("url", ""))) or not specific_link(item):
        return False
    if str(item.get("state", "")).upper() not in prefs["states"]:
        return False
    if _minutes(item.get("drive_minutes")) > prefs["travel"]["maximum"]:
        return False
    if item.get("kind") == "event":
        start = _date(item.get("start_date"))
        end = _date(item.get("end_date")) or start
        # no start means "through <end>"; no dates at all is settled by the source page in check_page
        if end and ((start or friday) > sunday or end < friday):
            return False
    return final_weekend(item, friday, sunday) or not any(same_thing(item, old) for old in resting)


def readable(page: str) -> str:
    """Visible text plus structured event dates, so publish/modified timestamps in markup don't count."""
    event_dates = re.findall(r'"(?:startDate|endDate)"\s*:\s*"(\d{4}-\d{2}-\d{2})', page)
    text = re.sub(r"<(script|style)\b.*?</\1\s*>|<[^>]+>", " ", page, flags=re.DOTALL | re.IGNORECASE)
    return " ".join(html.unescape(text).split() + event_dates)


def mentions_weekend(page: str, friday: date, sunday: date) -> bool:
    for n in range((sunday - friday).days + 1):
        day = friday + timedelta(days=n)
        month, short = day.strftime("%B"), day.strftime("%b")
        pattern = (rf"\b(?:{month}|{short}\.?)\s+0?{day.day}(?!\d)|{day.isoformat()}"
                   rf"|(?<![\d/]){day.month}/{day.day}/(?:{day.year}|{day.year % 100})(?!\d)")
        if re.search(pattern, page, re.IGNORECASE):
            return True
    return False


def title_words(title: str) -> set[str]:
    return {w for w in title_key(title).split() if len(w) > 2 and w not in STOPWORDS}


def same_listing(a: dict, b: dict) -> bool:
    """Same title, or one page described twice. A shared list page alone is not a duplicate."""
    if title_key(a["title"]) == title_key(b["title"]):
        return True
    return a["url"] == b["url"] and len(title_words(a["title"]) & title_words(b["title"])) >= 2


def names_item(page: str, title: str) -> bool:
    words = title_words(title)
    text = set(title_key(page).split())
    return bool(words) and sum(w in text for w in words) / len(words) >= 0.5


def fetch(url: str) -> tuple[int, str]:
    """(HTTP status, page). Status 0 means the request could not be completed."""
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
        return r.status_code, r.text[:2_000_000]
    except requests.RequestException:
        return 0, ""


def excerpt(page: str) -> str:
    """The part of a page that facts are written from, without menus and footers."""
    body = re.sub(r"<(nav|header|footer)\b.*?</\1\s*>", " ", page, flags=re.DOTALL | re.IGNORECASE)
    return readable(body)[:EXCERPT]


def supported_prices(text: str, page: str) -> str:
    """Drops sentences that quote a price the page doesn't show."""

    def prices(value: str) -> set[str]:
        return {p.replace(",", "").replace(".00", "") for p in re.findall(r"\$\s?(\d[\d,]*(?:\.\d\d)?)", value)}

    on_page = prices(page)
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if prices(s) <= on_page)


def check_page(item: dict, friday: date, sunday: date, status: int, page: str) -> dict | None:
    """None unless the linked page loads, names the item and, for events, shows a date that covers this weekend."""
    if status != 200:
        return None
    text = readable(page)
    if not names_item(text, item["title"]):
        return None
    if item.get("kind") == "event":
        start, end = _date(item.get("start_date")), _date(item.get("end_date"))
        # a longer run ("through January 3") is shown by its closing date rather than a day this weekend
        running = end and end >= friday and (not start or start < friday) and mentions_weekend(text, end, end)
        if not (mentions_weekend(text, friday, sunday) or running):
            return None
    return {**item, "page_text": excerpt(page)}


def verify(items: list[dict], prefs: dict, friday: date, sunday: date, resting: list[dict], load=None) -> list[dict]:
    candidates: list[dict] = []
    for item in items:
        if not fits(item, prefs, friday, sunday, resting):
            print(f"[verify] skipped (link, date, place, distance or repeat): {item.get('title')} | "
                  f"{item.get('town')} | {item.get('url')}")
            continue
        if not any(same_thing(item, other) for other in candidates):
            candidates.append({**item, "drive_minutes": _minutes(item.get("drive_minutes")),
                               "last_chance": final_weekend(item, friday, sunday)})

    uses = Counter(c["url"] for c in candidates)
    candidates = [c for c in candidates if uses[c["url"]] == 1]  # one page for several items is a list, not a source

    with ThreadPoolExecutor(max_workers=8) as pool:
        pages = list(pool.map(lambda i: (load or fetch)(i["url"]), candidates))
    checked = []
    for candidate, result in zip(candidates, pages):
        item = check_page(candidate, friday, sunday, *result)
        if item:
            checked.append(item)
        else:
            print(f"[verify] skipped (page does not support it): {candidate['title']} | {candidate['url']}")

    kept: list[dict] = []
    per_section: dict[str, int] = {}
    long_drives = 0
    limit = prefs.get("items_per_section", 3)
    for item in checked:
        far = item["drive_minutes"] > prefs["travel"]["day_trip"]
        if per_section.get(item["section"], 0) >= limit or (far and long_drives >= MAX_LONG_DRIVES):
            continue
        per_section[item["section"]] = per_section.get(item["section"], 0) + 1
        long_drives += far
        kept.append(item)
    print(f"[verify] kept {len(kept)} of {len(items)} suggestions")
    return kept
