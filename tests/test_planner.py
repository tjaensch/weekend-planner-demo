import json
import subprocess
from datetime import date

import pytest

from planner import config, demo, render, research, send, verify

FRI, SUN = date(2027, 1, 1), date(2027, 1, 3)
PREFS = {"states": ["MD", "VA", "WV"], "travel": {"nearby": 45, "day_trip": 120, "maximum": 180}}


def item(**kw):
    return {"title": "Winter Puppet Festival", "section": "family", "kind": "event", "state": "MD",
            "start_date": "2027-01-02", "end_date": "", "drive_minutes": 30,
            "url": "https://example.org/puppets", **kw}


@pytest.mark.parametrize("today, friday", [
    (date(2026, 12, 30), date(2027, 1, 1)),   # Wednesday, across the new year
    (date(2027, 1, 2), date(2027, 1, 1)),     # Saturday still means this weekend
    (date(2027, 1, 3), date(2027, 1, 8)),     # Sunday looks ahead
])
def test_weekend_for(today, friday):
    assert config.weekend_for(today)[0] == friday


@pytest.mark.parametrize("change, ok", [
    ({}, True),
    ({"start_date": "2026-12-01", "end_date": "2027-01-01"}, True),
    ({"start_date": "2026-12-26", "end_date": "2026-12-27"}, False),
    ({"start_date": "", "end_date": "2027-01-10"}, True),  # "through January 10"
    ({"state": "DC"}, False),
    ({"drive_minutes": 240}, False),
    ({"url": "http://169.254.169.254/latest"}, False),
    ({"kind": "place", "title": "The Old Museum of Oddities"}, False),  # reworded repeat
    ({"kind": "place", "title": "Old Museum", "town": "Frederick"}, True),  # same name, another town
    ({"title": "Holiday Train Garden 2027"}, False),
    ({"title": "Holiday Train Garden", "start_date": "2026-11-27", "end_date": "2027-01-03"}, True),  # final weekend
])
def test_fits(change, ok):
    resting = [{"title": "Old Museum", "town": "Springfield", "url": ""},
               {"title": "Holiday Train Garden", "town": "", "url": ""}]
    assert verify.fits(item(**{"town": "Springfield", **change}), PREFS, FRI, SUN, resting) is ok


@pytest.mark.parametrize("change, status, page, kept", [
    ({}, 200, "Winter Puppet Festival, January 2", True),
    ({}, 200, '<script type="application/ld+json">{"startDate":"2027-01-02T10:00"}</script>Winter Puppet Festival', True),
    ({}, 200, '<meta content="2027-01-02"><p>Winter Puppet Festival, January 20</p>', False),
    ({"start_date": "2026-11-27", "end_date": "2027-01-10"}, 200, "Winter Puppet Festival runs to January 10", True),
    ({}, 200, "Something unrelated on January 2", False),
    ({"kind": "place"}, 200, "Winter Puppet Festival", True),
    ({"kind": "place"}, 403, "", False),
    ({}, 404, "", False),
])
def test_only_items_their_page_supports_are_kept(change, status, page, kept):
    assert bool(verify.check_page(item(**change), FRI, SUN, status, page)) is kept


@pytest.mark.parametrize("kind, url, ok", [
    ("event", "https://example.org/events/puppet-festival", True),
    ("event", "https://example.org/", False),
    ("place", "https://example.org/", True),
    ("event", "https://example.org/events/", False),
    ("event", "https://example.org/things-to-do-this-weekend", False),
])
def test_specific_link(kind, url, ok):
    assert verify.specific_link(item(kind=kind, url=url)) is ok


def test_facts_drop_unrelated_pages_and_unsupported_prices(monkeypatch):
    reply = {"items": [{"id": 0, "about": True, "details": "Puppets all day. Entry is $99.", "cost": "$5"},
                       {"id": 1, "about": False, "details": "A list of events."}]}
    monkeypatch.setattr(research, "run_copilot", lambda prompt, web: (reply, 0, 1.0))
    pages = [item(page_text="Puppets. Tickets $5.00"), item(title="Other", page_text="Many things")]
    described, _ = research.describe(pages, FRI, SUN)
    assert [(i["details"], i["cost"]) for i in described] == [("Puppets all day.", "$5")]


def test_duplicates_merge_and_shared_list_pages_are_dropped(monkeypatch):
    monkeypatch.setattr(verify, "fetch", lambda url: (200, "Festival of Lights drive-through, ghost tour, January 2"))
    found = [item(title="Festival of Lights", url="https://example.org/lights"),
             item(title="Festival of Lights drive-through", url="https://example.org/lights"),
             item(title="Ghost tour", url="https://example.org/list"),
             item(title="Night market", url="https://example.org/list")]
    assert [i["title"] for i in verify.verify(found, PREFS, FRI, SUN, [])] == ["Festival of Lights"]


@pytest.mark.parametrize("weeks_later, titles", [
    (0, []),  # rebuilding the same weekend
    (3, ["Old Museum", "Night Market"]),
    (4, ["Old Museum"]),
    (9, []),
])
def test_events_and_places_rest_for_different_periods(tmp_path, weeks_later, titles):
    path = tmp_path / "history.json"
    config.record_sent(FRI, [{"title": "Old Museum", "kind": "place"}, {"title": "Night Market", "kind": "event"}], path)
    friday = date.fromordinal(FRI.toordinal() + 7 * weeks_later)
    rules = {"place_rest_weeks": 8, "event_rest_weeks": 3}
    assert [i["title"] for i in config.resting(config.load_history(path), friday, rules)] == titles


def test_parse_events_counts_searches_and_credits():
    stdout = "\n".join([
        '{"type":"tool.execution_start","data":{"toolName":"web_search"}}',
        '{"type":"assistant.message","data":{"content":"working","toolRequests":[{}]}}',
        '{"type":"assistant.message","data":{"content":"{\\"items\\": []}","toolRequests":[]}}',
        '{"type":"session.usage_checkpoint","data":{"totalNanoAiu":2500000000}}',
        "not json",
    ])
    assert research.parse_events(stdout) == ('{"items": []}', 1, 2.5)


def test_research_discards_answers_that_never_searched(monkeypatch):
    monkeypatch.setattr(research, "research_prompt", lambda *a: "")
    monkeypatch.setattr(research, "run_copilot", lambda prompt, web: ({"items": [item()]}, 0, 1.0))
    with pytest.raises(research.ResearchError):
        research.research({"research": [[{"id": "family"}]]}, FRI, SUN, FRI, [], "")


def test_top_picks_are_not_repeated_in_their_section():
    prefs = {**PREFS, "home": {"label": "Home"}, "research": [[{"id": "family", "title": "Family"}]]}
    digest = {"friday": "2027-01-01", "sunday": "2027-01-03", "intro": "Hi", "weather": [], "top": [0],
              "items": [item(details="Puppets."), item(title="Ghost tour", details="Ghosts.")]}
    _, text, body = render.render(prefs, digest)
    assert text.count("Winter Puppet Festival") == 1 and "Ghost tour" in text
    assert body.count("Winter Puppet Festival") == 1


def test_look_ahead_only_lists_events_that_have_not_started():
    found = [item(title="New", start_date="2027-01-09"), item(title="Running", start_date="2026-12-01"),
             item(title="Museum", kind="place")]
    assert [i["title"] for i in verify.starting_after(found, SUN)] == ["New"]


def test_demo_rejects_the_bad_suggestions(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    demo.build(date(2027, 1, 1))
    text = (tmp_path / "email.txt").read_text()
    assert "Cedar Hollow Lantern Walk" in text and "Birchport Kite Festival" in text
    assert not any(bad in text for bad in ("Harvest Gala", "Balloon Glow", "Winter Fair", "$40"))


@pytest.mark.parametrize("error, falls_back", [
    ('Execution failed: Model "old-model" is not available.', True),
    ("Execution failed: rate limit reached", False),
])
def test_retired_model_falls_back_to_the_default(tmp_path, monkeypatch, error, falls_back):
    calls = []
    monkeypatch.setattr(config, "OUT_DIR", tmp_path)

    def fake_run(args, **kwargs):
        calls.append("--model" in args)
        if "--model" in args:
            line = json.dumps({"type": "session.error", "data": {"message": error}})
            return subprocess.CompletedProcess(args, 1, line, "")
        reply = json.dumps({"type": "assistant.message", "data": {"content": "{}", "model": "new-model"}})
        return subprocess.CompletedProcess(args, 0, reply, "")

    monkeypatch.setenv("COPILOT_BIN", "copilot")
    monkeypatch.setenv("COPILOT_MODEL", "old-model")
    monkeypatch.setattr(research.subprocess, "run", fake_run)
    if falls_back:
        assert research.run_copilot("hi", web=False)[0] == {}
        assert calls == [True, False]
        note = json.loads((tmp_path / config.FALLBACK_NOTE).read_text())
        subject, text = send.model_alert(note, "me/planner", "")
        assert "old-model" in subject and "--body new-model --repo me/planner" in text
    else:
        with pytest.raises(research.ResearchError):
            research.run_copilot("hi", web=False)
        assert calls == [True]
        assert not (tmp_path / config.FALLBACK_NOTE).exists()


def test_only_me_ignores_the_recipient_list(monkeypatch):
    monkeypatch.setenv("DIGEST_TO", "a@example.com, b@example.com")
    assert send.recipients(True, "me@example.com") == ["me@example.com"]
    assert send.recipients(False, "me@example.com") == ["a@example.com", "b@example.com"]
