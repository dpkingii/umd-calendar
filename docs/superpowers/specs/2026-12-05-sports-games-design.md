# Terps games in the calendar feed

## Intent

Students should be able to add Maryland games to the same calendar feed as their academic dates, so they know when games are on and can go. Football comes first; other popular sports are offered the same way.

## Goals

- A student picks the sports they want, and those games appear in their feed with the real start time.
- Home games only by default, with an option to include away games.
- When Athletics announces or changes a game time, the event in the student's calendar updates in place.
- Each game's notes include its ticket and streaming links when the source has them.

## Non-goals

- Scores, results or live updates.
- Buying tickets, or choosing individual games.
- Every Maryland sport. The first version offers the list below; adding more later means adding one line.

## Anti-goals (a failure even if it works)

- Changing the feed of anyone who already subscribed. With no sports picked, the feed must be byte-for-byte what it is today, apart from the timestamp.
- Breaking the academic calendar when the Athletics site is down or changes format. For feeds without sports, nothing changes. For feeds with sports, a temporary error is better than a feed that deletes every game from the student's calendar.

## Approaches

| | What it means | Trade-off |
| --- | --- | --- |
| A. Date only | Games are all-day events, like breaks | Least work, but students still have to look up kickoff |
| **B. Game times (chosen)** | Games are timed events with start and end times from Athletics | About one more day of work: time handling in the feed, preview and reminders |

The user chose B, because knowing when to show up is what makes the feature useful for going to games.

## Source

Maryland Athletics' site (SIDEARM) serves an iCalendar file per sport:
`https://umterps.com/calendar.ashx/calendar.ics?sport_id=<id>`

Checked on Dec 5, 2026:

- Events have `DTSTART`/`DTEND` in UTC, a `LOCATION`, a stable `UID` (such as `vcal_22521-admin.umterps.com`) and a `DESCRIPTION` with ticket, radio and streaming links.
- Games without a set time are date-only (`DTSTART;VALUE=DATE`). For example, 8 of 34 women's basketball games.
- Titles look like `Maryland Men's Basketball vs Northwestern - Black Out / Senior Night`. Finished games get a result prefix such as `[W] `, and their description has the score.
- `vs` means home or neutral site, and `at` means away. On Dec 6, 2026, 17 of the 111 "vs" games were off campus (Paris, Brooklyn, Las Vegas, Columbus, Baltimore). Football's home `LOCATION` is `SECU Stadium` with no city.
- Each sport's file covers the current season only. Football's file ends Nov 28, 2026, so it has no upcoming games until next season's schedule is posted.

## Sports offered (my call)

| Key | Sport | `sport_id` |
| --- | --- | --- |
| `football` | Football | 3 |
| `mbb` | Men's Basketball | 5 |
| `wbb` | Women's Basketball | 11 |
| `mlax` | Men's Lacrosse | 7 |
| `wlax` | Women's Lacrosse | 15 |
| `msoc` | Men's Soccer | 8 |
| `wsoc` | Women's Soccer | 16 |
| `vb` | Volleyball | 38 |

These are the sports students most often attend. Others (baseball 1, field hockey 2, softball 9, wrestling 19, gymnastics 30) can be added later with one line each.

## Design

### Backend

- **New `athletics.py`:** `fetch_games(sports)` downloads each sport's file and parses it with `icalendar`, which is already a dependency. It returns `Game(uid, sport, title, start, end, home, location, links)`:
  - `start` and `end` are UTC datetimes, or dates for games without a time.
  - `title` drops the result prefix and the leading "Maryland", for example `Men's Basketball vs Northwestern - Black Out / Senior Night`.
  - `home` is true when the title has ` vs ` **and** the location contains `College Park` or `SECU Stadium`. Neutral-site games count as away, so they appear only with "Include away games". A "vs" game with no location counts as away.
  - `links` keeps only the ticket and streaming lines from the description, not the score.
- **New `/api/games.json`:** all offered sports, cached at the CDN for 24 hours like `events.json`. Each sport is fetched separately. If one fails, the others are still returned and the failure is logged. If all fail, return 502, and the feed leaves games out.
- **`/api/feed.ics` gets two parameters:**
  - `sports`: comma-separated keys. The default is empty, so there are no games and existing feeds are unchanged. An unknown key returns 422, like `cats`.
  - `away`: `1` includes away games. The default is home only.
  - On Vercel, the feed reads `games.json` through the CDN, the same way it already reads `events.json`. If that fails, the feed returns 503 with `Cache-Control: no-store`, so calendar apps keep their last copy instead of deleting every game. Feeds without `sports` never read games, so the academic calendar is unaffected.
- **Game events in the `.ics`:**
  - `UID` is the Athletics UID, so a time change updates the same event instead of adding a duplicate.
  - The summary is `Terps: <title>`. Timed games use UTC `DTSTART`/`DTEND`, and date-only games stay all-day.
  - `LOCATION` comes from the source, and the description has the links.
  - Category: `game`.
- **Reminders for timed games (agreed rule):** "N days before" means N×24 hours before the start. "Day of" (0) means 2 hours before the start, since 0 would fire at kickoff (my call). Date-only games use the existing day-at-`hour` rule.

### Frontend

- **Settings:** add `sports: string[]` (default `[]`) and `away: boolean` (default `false`), stored in the URL like the other settings.
- **Customize panel:** add a "Games" group with sport chips (reusing `Chips`) and an "Include away games" toggle. It goes between "Events" and "Terms".
- **Preview:**
  - Fetch `/api/games.json` alongside `events.json`, and merge games into the upcoming list. Games aren't filtered by term.
  - Game rows show the local start time, for example "Sat · 12:00 PM", or "Time TBA" for date-only games, plus a new "Games" legend dot.
  - If loading games fails, only games disappear from the preview.
- **Copy:** add one FAQ entry saying where game times come from and that times update when Athletics announces them (my call). The hero headline stays the same.

### Tests

- Save trimmed copies of one football file and one basketball file as fixtures. Parser tests:
  - result prefix removed
  - `vs` and `at` set home and away correctly
  - date-only games stay dates
  - UIDs pass through
  - scores dropped from links
- Feed tests:
  - With no `sports`, output matches today's
  - Home-only filtering and `away=1`
  - Timed `DTSTART` is UTC
  - The 24-hour reminder rule, and day-of = 2 hours before
  - An unknown sport returns 422
  - The feed still works when `games.json` fails
- Frontend: lint, type check and build. Check the preview in the browser at desktop and 375px.

## Constraints

- Free tiers only (Vercel Hobby). Fetches stay about once a day per sport because of the CDN cache.
- Use only the public `.ics` endpoint. Don't scrape Athletics pages.

## Risks to check during build

- **Next season's schedule:** whether a sport's file switches to the new season on its own once it's posted. This can't be verified until spring. Add a test-free note to the README.
- **Load test:** each feed request now builds more events. Rerun `loadtest/run.sh` after the change to see whether throughput changes.

## Left to the builder

- Exact parsing of description lines into links.
- Whether `fetch_games` fetches sports one after another or in parallel. With a daily cache, either is fine.
- Layout of the time in timeline rows, matching the existing style.
