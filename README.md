# umd-calendar

A subscribable calendar of UMD academic dates (fall break, finals, holidays, term start/end) with reminders you configure.

**Live:** https://umd-calendar-tau.vercel.app

![UMD Calendar](docs/screenshot.png)

- **Frontend:** Next.js + Tailwind + [shadcn/ui](https://ui.shadcn.com) (`app/`, `components/`, `lib/`)
- **Backend:** FastAPI (`app.py`, `scrape.py`, `build_ics.py`), served on Vercel via `api/index.py`

The API scrapes the [UMD Academic Catalog semester calendar](https://academiccatalog.umd.edu/about-university/academic-calendar/semester-calendar/) (cached for a day) and serves:

- `/api/feed.ics` an RFC 5545 feed built from query params
- `/api/events.json` the parsed events
- `/api/games.json` the games from the [Maryland Athletics](https://umterps.com) calendars (cached for a day)

Each sport's Athletics file covers the current season only. If games can't be loaded, a feed with `sports` returns 503 so calendar apps keep their last copy.

## Feed parameters

| param | default | meaning |
|---|---|---|
| `alerts` | `7,1` | days before each event to remind (0 = day of, empty = none, max 6 values, 0-60) |
| `hour` | `9` | hour of day (0-23) the reminder fires |
| `cats` | all | `break,finals,classes,other` |
| `terms` | all | `fall,winter,spring,summer` |
| `sports` | none | games to include: `football,mbb,wbb,mlax,wlax,msoc,wsoc,vb` |
| `away` | `0` | `1` also includes away and neutral-site games, otherwise only games on campus |
| `sub` | none | random per-browser ID the site adds, used only to count active subscribers |

Example: `/api/feed.ics?alerts=14,3,0&hour=8&cats=break,finals`

## Subscribe

Open the site, pick your reminders, and use the buttons. Or paste a feed URL into Google Calendar (**Other calendars → From URL**) or Apple Calendar (**File → New Calendar Subscription**).

## Develop

Run the API and the web app side by side. In development, Next proxies `/api/*` to the API on port 8000.

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm install

.venv/bin/uvicorn app:app --reload --port 8000   # terminal 1
npm run dev                                      # terminal 2, http://localhost:3000
```

Tests and checks:

```
.venv/bin/python -m pytest   # parser, ICS, and API
npm test                     # date math in lib/calendar.ts
npm run lint && npm run build
```

The parser is tested against a saved copy of the page (`tests/catalog_fixture.html`).

### Load test

With [k6](https://k6.io) installed:

```
loadtest/run.sh    # about 6 minutes, results in loadtest/results/
```

It starts the API on port 8001 with the saved catalog page and no database, so it never touches UMD's site or the subscriber counts. It measures this code on your machine, not the deployed site; don't load test the live site ([Vercel's policy](https://vercel.com/kb/guide/what-s-vercel-s-policy-regarding-load-testing-deployments)).

## Backlog

- **Email reminders (opt-in):** signup form reusing the chosen settings, double opt-in confirmation, Supabase/Postgres subscriber table, daily Vercel Cron job that sends on each subscriber's lead-time days via Resend, one-click unsubscribe. Build locally with emails logged to the console first. Open question: lead-time days only, or also a weekly digest.
- Claude API fallback parser if the catalog page layout changes.

## Deploy

Import the repo into Vercel. It builds the Next.js app and runs `api/index.py` as a Python function; `vercel.json` rewrites `/api/*` to it. Deployed at https://umd-calendar-tau.vercel.app; every push to `main` redeploys.

Subscriber counting needs `SUPABASE_URL` and `SUPABASE_KEY` (the publishable key) set in Vercel. Feed fetches write `(sub, day)` rows to a `feed_hits` table, and clicks on the Google, Apple, and Copy link buttons write `(method, sub)` rows to a `subscribe_clicks` table. Both only allow inserts. `/api/stats` reads the number of distinct subscribers through a `subscriber_count()` Postgres function, cached for an hour, and the page shows it once it reaches 50. Without the variables the feed works the same and nothing is recorded.
