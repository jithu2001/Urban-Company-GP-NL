# Urban Company discovery engine

Collects public Urban Company reviews, tags each one with Google Gemini (`gemini-2.5-flash-lite`, the cheapest model; the weekly report uses `gemini-3.8-flash`), writes a dated report answering the eight discovery questions in `engine.py` (`QUESTIONS`), and rebuilds a local dashboard: open `reports/dashboard.html` in a browser.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# .env must contain GEMINI=<your Gemini API key>; engine.py loads it automatically
# optional .env settings:
#   REPORT_MODEL=...                   model for the report step (default gemini-3.8-flash)
#   LLM_MODEL=...                      model for every step
#   YOUTUBE=...                        YouTube Data API key; without it the YouTube source is skipped
#   LLM_PROVIDER=openrouter            use OpenRouter instead (key in OPENROUTER)
.venv/bin/python engine.py selftest
```

## Run

| Command | What it does |
|---|---|
| `engine.py collect` | Fetches new reviews into `data/reviews.db` and downloads the investor PDFs once |
| `engine.py tag [N]` | Tags untagged reviews (at most N) |
| `engine.py report` | Writes `reports/YYYY-MM-DD.md` |
| `engine.py dashboard` | Rebuilds `reports/dashboard.html` from the database and the latest report (no API calls) |
| `engine.py run` | All four. Safe to re-run: only new reviews are tagged |

Try `tag 30` first and read the tags before the full backfill.

## Golden set (hand labels)

Your hand-labelled set is `data/Golden Set*.csv` (any `data/Golden*.csv`). `engine.py golden` has the current engine label each item's pasted "Verbatim text" from scratch (well under $0.01 for 20) and fills only the `Engine:` and `Match:` columns. It never looks at the collected reviews, so the set doesn't age as new reviews arrive. Re-run it after changing the tagging prompt or model to see whether the change helped. Items with no verbatim text are skipped. It is not part of the weekly `run`. The "How we know" tab then shows agreement per field and every miss.

- The engine's labels are translated into the sheet's words (`CAT_MAP`, `SIGNAL_MAP` in `engine.py`). Pest control counts as Cleaning.
- Primary theme is lenient: it matches when your one main problem is among the engine's keyword themes (`THEME_MAP`). "Other" isn't scored.
- Booking outcome isn't scored: the engine has no such field.

## Scope

InstaHelp (quick-service housekeeping) and Urban Company's own products (Native water purifiers, smart locks) are out of scope. They are still tagged so they can be recognised, then left out of the report and dashboard (`OUT_OF_SCOPE` in `engine.py`).

## Sources

| Source | How | Notes |
|---|---|---|
| Play Store | `google-play-scraper`, India, newest first | Up to 2,000 per run; stops at already-stored reviews |
| App Store | Apple's public RSS feed | The feed only serves the latest 500 |
| ConsumerComplaints.in | Brand listing pages, 1.5 s between requests | Includes partner (service-provider) complaints; the tagger marks them and the report leaves them out |
| YouTube | Official YouTube Data API (key in `.env` as `YOUTUBE`); comments on the top 15 videos for each phrase in `YT_QUERIES` | About 1,000–1,500 of the 10,000 free daily quota units per run. Top-level comments only, newest first, stops at already-stored comments. Author names are not stored and @handles are masked. Comments that only react to a video are tagged `onlooker` and left out of the report |
| Trustpilot, Reddit | **Manual only**: save CSVs to `data/manual/` | Trustpilot's robots.txt disallows all bots. Reddit is limited to a hand-collected sample |
| Investor relations | PDFs listed in `INVESTOR_DOCS` | Reported separately as "Company's own account", never mixed with what customers said |

Manual CSV columns: `source,id,text` are required; `date,rating,title,url` are optional. Example: `trustpilot,tp-001,2026-11-20,2,"Cleaner never showed…",https://…`

## Safeguards

- Emails, phone numbers and ConsumerComplaints address fields are removed before anything is stored.
- Review text is passed to the model as delimited, untrusted data.
- Fields not stated in a review stay empty, and the report must write "insufficient evidence (n=…)" instead of guessing.
- Every quote is checked against the stored review text. Tag quotes that don't match are dropped.
- Rebooking labels need the customer's own words (`rebooking_evidence`). If those words aren't in the review, the label falls back to "not stated".
- The report model only cites review ids. The code inserts each review's verified quote itself. Invented ids, and any other text in quote marks, are listed under "Quote check failures".

## Schedule (weekly, Monday 07:00)

```cron
0 7 * * 1 cd /home/jithu/Development/Urban-Company-GP-NL/discovery-engine && .venv/bin/python engine.py run >> data/run.log 2>&1
```

Install with `crontab -e`.

## Models and cost (measured on 50 reviews, 2026-12-01)

| Step | Model | Price per 1M tokens (in / out) | Result |
|---|---|---|---|
| Tagging (default) | `gemini-2.5-flash-lite` | $0.10 / $0.40 | About $0.005 per 50 reviews, so about $0.13 for the ~1,300 backfill. Categories are good. Rebooking is over-labelled without the evidence rule |
| Tagging (option) | `gemini-3.1-flash-lite` | $0.25 / $1.50 | About $0.017 per 50. Rebooking labels are nearly all evidence-backed |
| Report (option) | `gemini-2.5-flash-lite` | $0.10 / $0.40 | About $0.01 per report, but it puts its own paraphrases in quote marks (73 flags) |
| Report (default) | `gemini-3.8-flash` | $0.75 / $3.75 (doubles 2027-01-01) | About $0.07 per report on 50 reviews, 0 flags. Expect roughly $0.20–0.30 once all reviews are tagged |

- "Medium" reasoning effort made tagging worse, so tagging runs at "low".
- If your key is on the Gemini free tier, calls cost $0 within its limits, but Google may use free-tier data to improve its products. Here that data is only public review text.
- OpenRouter's free ERNIE model is still available with `LLM_PROVIDER=openrouter`.
