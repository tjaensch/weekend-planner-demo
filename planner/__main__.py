"""`python -m planner build` researches and renders into out/; `python -m planner send` emails that result;
`python -m planner demo` renders a sample from made-up data."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import config, demo, render, research, send, verify, weather

MIN_ITEMS = 5


def build(skip_if_sent: bool) -> int:
    for name in ("digest.json", "email.html", "email.txt", config.FALLBACK_NOTE):
        (config.OUT_DIR / name).unlink(missing_ok=True)
    prefs = config.load_prefs()
    today = config.today()
    friday, sunday = config.weekend_for(today)
    history = config.load_history()
    if skip_if_sent and friday.isoformat() in history["weekends"]:
        print(f"[build] the weekend of {friday} was already sent; nothing to do")
        return 0

    periods = weather.forecast(prefs["home"]["latitude"], prefs["home"]["longitude"], friday, sunday)
    resting = config.resting(history, friday, prefs["repeats"])
    skip = [f"{i['title']} ({i['town']})" for i in resting]
    found, credits = research.research(prefs, friday, sunday, today, skip, weather.sentence(periods))
    items = verify.verify(found, prefs, friday, sunday, resting)
    items, fact_credits = research.describe(items, friday, sunday)
    credits += fact_credits
    if len(items) < MIN_ITEMS:
        print(f"[build] only {len(items)} usable suggestions; not building an email")
        return 1
    intro, top, curate_credits = research.curate(prefs, items, weather.sentence(periods))
    ahead, ahead_credits = research.look_ahead(prefs, friday, sunday, today, resting + items)
    credits += ahead_credits

    digest = {"friday": friday.isoformat(), "sunday": sunday.isoformat(), "intro": intro, "top": top,
              "weather": periods, "items": items, "ahead": ahead}
    subject, text, body = render.render(prefs, digest)
    config.OUT_DIR.mkdir(exist_ok=True)
    (config.OUT_DIR / "digest.json").write_text(json.dumps({**digest, "subject": subject}, indent=1, ensure_ascii=False))
    (config.OUT_DIR / "email.html").write_text(body)
    (config.OUT_DIR / "email.txt").write_text(text)
    print(f"[build] {subject}: {len(items)} suggestions, {credits + curate_credits:.0f} AI credits, out/email.html")
    return 0


def deliver(only_me: bool) -> int:
    path = config.OUT_DIR / "digest.json"
    if not path.exists():
        print("[send] nothing was built; skipping")
        return 0
    digest = json.loads(path.read_text())
    count = send.send(digest["subject"], (config.OUT_DIR / "email.txt").read_text(),
                      (config.OUT_DIR / "email.html").read_text(), only_me)
    print(f"[send] sent to {count} recipient(s)")
    if not only_me:  # test sends must not count as this weekend's email
        config.record_sent(config.date.fromisoformat(digest["friday"]), digest["items"])
    return 0


def alert() -> int:
    """Emails only the owner if the build had to fall back to another model."""
    path = config.OUT_DIR / config.FALLBACK_NOTE
    if not path.exists():
        return 0
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO")
    run_id = os.environ.get("GITHUB_RUN_ID")
    run_url = f"https://github.com/{repo}/actions/runs/{run_id}" if run_id else ""
    subject, text = send.model_alert(json.loads(path.read_text()), repo, run_url)
    send.send(subject, text, None, only_me=True)
    print("[alert] emailed GMAIL_USER about the model fallback")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="planner")
    parser.add_argument("command", choices=["build", "send", "alert", "demo"])
    parser.add_argument("--skip-if-sent", action="store_true", help="build: do nothing if this weekend already went out")
    parser.add_argument("--only-me", action="store_true", help="send: only to GMAIL_USER, without recording history")
    args = parser.parse_args()
    if args.command == "alert":
        return alert()
    if args.command == "demo":
        demo.build(config.today())
        return 0
    return build(args.skip_if_sent) if args.command == "build" else deliver(args.only_me)


if __name__ == "__main__":
    sys.exit(main())
