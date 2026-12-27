"""`python -m planner demo`: a sample email from made-up events, with no tokens, network or mail account.

The candidates go through the same checks and renderer as a real run. Only the AI's part (research, one-line
descriptions, top picks) is scripted, and each "linked page" is a small string built here.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import config, render, verify

PREFS = {
    "home": {"label": "Maple Falls (a made-up town)"},
    "states": ["OH"],
    "copyright_owner": "",
    "items_per_section": 3,
    "travel": {"nearby": 45, "day_trip": 120, "maximum": 180},
    "research": [[
        {"id": "seasonal", "title": "In season now"},
        {"id": "outdoors", "title": "Outdoors & nature"},
        {"id": "quirky", "title": "Quirky & off the beaten path"},
        {"id": "food", "title": "Food & markets"},
        {"id": "rainy", "title": "Rainy-day backups"},
    ]],
}

# (section, kind, title, town, drive minutes, when, cost, description)
SAMPLES = [
    ("seasonal", "event", "Cedar Hollow Lantern Walk", "Cedar Hollow", 25, "Sat 5–8 pm", "$8",
     "Carry a paper lantern along a lit woodland trail that ends with cocoa by the fire."),
    ("outdoors", "event", "Owl Prowl at Birchport Preserve", "Birchport", 40, "Sat 6–7:30 pm", "Free",
     "A naturalist leads a twilight walk to listen for owls, with a short talk for young listeners."),
    ("quirky", "place", "Museum of Unusual Clocks", "Willow Creek", 55, "Sat–Sun 11–4", "$6",
     "Hundreds of odd timepieces, including one that runs on water. A full winding tour costs $40."),
    ("outdoors", "place", "Tamarack Quarry Trail", "Cedar Hollow", 30, "Dawn to dusk", "Free",
     "An easy loop around a flooded quarry with lookout points and fossil hunting along the shore."),
    ("food", "place", "Willow Creek Farm Table", "Willow Creek", 50, "Sat–Sun brunch 10–2", "",
     "Seasonal brunch cooked with produce from the farm next door, with a porch overlooking the fields."),
    ("food", "place", "Noodle House Tamsin", "Maple Falls", 10, "Daily 11–9", "",
     "Family-run hand-pulled noodles; you can watch them being stretched from the counter."),
    ("rainy", "event", "Glass Studio Open House", "Birchport", 45, "Sun 12–4 pm", "Free",
     "Watch glassblowers at work and help choose the colors for a demonstration piece."),
    ("quirky", "event", "Cardboard Arcade Day", "Maple Falls", 12, "Sat 1–4 pm", "$3",
     "Kids play, and help repair, arcade games built entirely from cardboard by local students."),
]
AHEAD = [
    ("ahead", "event", "Birchport Kite Festival", "Birchport", 45, "Sat 11–3", "Free",
     "Giant kites, a kite-building tent and a kids' launch hour."),
    ("ahead", "event", "Cedar Hollow Chili Cook-Off", "Cedar Hollow", 25, "Sun 12–3 pm", "$10",
     "Taste chili from local cooks and vote for a favorite."),
]
TOP = ("Cedar Hollow Lantern Walk", "Noodle House Tamsin", "Cardboard Arcade Day")


def _candidate(sample: tuple, friday: date) -> tuple[dict, str]:
    """The suggestion and the text of its "linked page"."""
    section, kind, title, town, minutes, when, cost, details = sample
    slug = config.title_key(title).replace(" ", "-")
    item = {"section": section, "kind": kind, "title": title, "town": town, "state": "OH", "drive_minutes": minutes,
            "when": when, "cost": cost, "details": details, "url": f"https://example.org/{slug}",
            "start_date": friday.isoformat() if kind == "event" else "",
            "end_date": (friday + timedelta(days=2)).isoformat() if kind == "event" else ""}
    saturday = friday + timedelta(days=1)
    day = f"{saturday:%B} {saturday.day}" if kind == "event" else ""
    return item, f"{title} {day} {cost}"


def _bad_suggestions(friday: date) -> list[tuple[dict, tuple[int, str]]]:
    """Plausible-looking suggestions that the checks should reject, each with its (status, page)."""

    def event(title: str, slug: str) -> dict:
        item, _ = _candidate(("seasonal", "event", title, "Maple Falls", 15, "Sat", "", ""), friday)
        return {**item, "url": f"https://example.org/{slug}"}

    later = friday + timedelta(days=40)
    return [
        (event("Harvest Gala", "harvest-gala"), (200, f"Harvest Gala {later:%B} {later.day}")),  # another date
        (event("Balloon Glow", "balloon-glow"), (404, "")),                                      # dead link
        (event("Winter Fair", "things-to-do-this-weekend"), (200, "Winter Fair")),               # list article
    ]


def _checked(samples: list[tuple], friday: date, extra: list[tuple[dict, tuple[int, str]]]) -> list[dict]:
    candidates = [(item, (200, page)) for item, page in (_candidate(s, friday) for s in samples)] + extra
    pages = {item["url"]: result for item, result in candidates}
    kept = verify.verify([item for item, _ in candidates], PREFS, friday, friday + timedelta(days=2), [],
                         load=pages.__getitem__)
    for item in kept:
        item["details"] = verify.supported_prices(item["details"], item.pop("page_text"))
    return kept


def build(day: date) -> None:
    friday, sunday = config.weekend_for(day)
    items = _checked(SAMPLES, friday, _bad_suggestions(friday))
    digest = {
        "friday": friday.isoformat(), "sunday": sunday.isoformat(), "items": items,
        "ahead": _checked(AHEAD, friday + timedelta(days=7), []),
        "intro": "A crisp weekend: lanterns in the woods, hand-pulled noodles and an arcade made of cardboard.",
        "top": [n for n, i in enumerate(items) if i["title"] in TOP],
        "weather": [{"day": "Fri night", "temp": 34, "summary": "Clear", "rain": 0},
                    {"day": "Saturday", "temp": 48, "summary": "Sunny", "rain": 5},
                    {"day": "Sunday", "temp": 45, "summary": "Showers", "rain": 60}],
    }
    subject, text, body = render.render(PREFS, digest)
    config.OUT_DIR.mkdir(exist_ok=True)
    (config.OUT_DIR / "email.html").write_text(body)
    (config.OUT_DIR / "email.txt").write_text(text)
    print(f"[demo] {subject}: {len(items)} suggestions, open out/email.html")
