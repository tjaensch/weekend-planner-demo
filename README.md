# weekend-planner-demo

A weekly email with things to do the coming weekend, researched by AI and checked by code. It runs on GitHub Actions:
no server, no database.

📖 **Read the write-up on Medium:** [A Weekly Email That Answers "What Are We Doing This Weekend?"](https://medium.com/@tebugging/a-weekly-email-that-answers-what-are-we-doing-this-weekend-9542db4a07eb)

**The AI finds and words it. Code checks the page.**

![Sample email](docs/images/email-top.png)

Everything here is made up: the family, the towns and the events in the sample.

```
GitHub Actions (Wednesday, or on demand)
  build ─► National Weather Service forecast (US only)
        ─► Copilot CLI web search, per topic group
        ─► code checks: date, state, drive time, repeats, and that the linked page supports the item
        ─► one-line descriptions written from that page (no tools)
        ─► top picks, plus a short look ahead to the following weekend
  send  ─► Gmail SMTP
```

## Try it without any accounts

```bash
git clone https://github.com/tjaensch/weekend-planner-demo.git
cd weekend-planner-demo
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m planner demo      # writes out/email.html
```

The demo runs the real checks and email template. Research and wording are scripted, and it includes three bad
suggestions (wrong date, dead link, list article) so you can see them get rejected. A saved copy is in
[docs/sample-email.html](docs/sample-email.html).

## Run it for your family

You need a GitHub Copilot plan and a Gmail account.

1. Click **Use this template** and make your copy **private**: your preferences describe your family and home.
2. Edit [config/preferences.yml](config/preferences.yml).
3. Add secrets (each command prompts for the value):

   ```bash
   gh secret set COPILOT_GITHUB_TOKEN
   gh secret set GMAIL_USER
   gh secret set GMAIL_APP_PASSWORD
   gh secret set DIGEST_TO      # optional: you@example.com,partner@example.com
   ```

   - `COPILOT_GITHUB_TOKEN`: a [fine-grained token](https://github.com/settings/personal-access-tokens/new) with
     public repository access and the account permission **Copilot Requests**. Note its expiry date. In my testing,
     Actions' built-in token could run Copilot CLI but did not get the `web_search` tool.
   - `GMAIL_APP_PASSWORD`: Google account → Security → 2-Step Verification → App passwords.
   - `DIGEST_TO`: without it the email goes only to `GMAIL_USER`.

4. Send yourself a test: `gh workflow run weekly.yml`. Test runs go only to `GMAIL_USER` and are not logged.
5. Turn on the schedule: add the repository variable `ENABLE_SCHEDULE` with value `true`
   (`gh variable set ENABLE_SCHEDULE --body true`).

The email aims to arrive on Wednesday between about 2pm and 4pm US Eastern. GitHub can start scheduled runs hours late,
so the workflow makes an attempt every hour and the first one that starts at 2pm or later sends. It is not guaranteed.
Change the times and the 2pm cutoff in
[weekly.yml](.github/workflows/weekly.yml).

Runs use Copilot's default model. To prefer one, set the repository variable `COPILOT_MODEL`
(`gh variable set COPILOT_MODEL --body <model-name>`). If that model becomes unavailable, the run falls back to the
default and emails `GMAIL_USER` (nobody else) with the steps to fix it.

## What gets in

Anything its linked page doesn't support is dropped: pages that don't load or don't name it, events without a matching
date (or closing date of a longer run), list articles, one page offered for several items, and home pages offered as an
event page. Prices the page doesn't show are removed. **Times and other wording are not checked by code**, so open the
link before a long drive. Sites that block automated reading are left out.

## Repeats and seasons

- Every email really sent is recorded in `data/history.json`.
- A permanent place sits out 8 weekends and an event 3 (`repeats` in the preferences).
- A longer-running event returns in its final weekend, marked **Last chance**.
- `seasonal` lists what to look for each month.

## Cost

Each email uses AI credits from your Copilot plan. How many depends on the model and on how much you ask for, so send
a test first: the run's log shows the total. Fewer sections or items cost less. See
[Copilot billing](https://docs.github.com/copilot/concepts/billing/usage-based-billing-for-individuals) for current
rates.

## Tests

```bash
pip install pytest && python -m pytest -q
```

MIT licensed.
