"""Weekend forecast from the free US National Weather Service API."""
from __future__ import annotations

from datetime import date

import requests

HEADERS = {"User-Agent": "weekend-planner (personal project)", "Accept": "application/geo+json"}


def forecast(latitude: float, longitude: float, friday: date, sunday: date) -> list[dict]:
    """Daytime periods for the weekend (Friday evening included); empty when unavailable."""
    try:
        point = requests.get(f"https://api.weather.gov/points/{latitude},{longitude}", headers=HEADERS, timeout=30)
        point.raise_for_status()
        reply = requests.get(point.json()["properties"]["forecast"], headers=HEADERS, timeout=30)
        reply.raise_for_status()
        periods = reply.json()["properties"]["periods"]
    except (requests.RequestException, KeyError, ValueError) as e:
        print(f"[weather] unavailable: {e}")
        return []
    out = []
    for p in periods:
        day = date.fromisoformat(p["startTime"][:10])
        wanted = not p["isDaytime"] if day == friday else p["isDaytime"]
        if friday <= day <= sunday and wanted:
            rain = (p.get("probabilityOfPrecipitation") or {}).get("value") or 0
            out.append({"day": "Fri night" if day == friday else day.strftime("%A"), "temp": p["temperature"],
                        "summary": p["shortForecast"], "rain": rain})
    return out


def sentence(periods: list[dict]) -> str:
    return "; ".join(f"{p['day']}: {p['summary']}, {p['temp']}°F, {p['rain']}% rain" for p in periods)
