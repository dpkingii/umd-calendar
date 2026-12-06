# Terps Games in the Feed Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let students add Maryland games, with real start times, to their calendar feed next to the academic dates.

**Architecture:** The new `athletics.py` parses Maryland Athletics' per-sport `.ics` files into `Game` objects. `app.py` serves them as `/api/games.json`, and `/api/feed.ics` adds the selected games through `build_ics`. The Next.js page gains a Games settings group and shows games in the timeline preview.

**Tech Stack:** Python 3.13, FastAPI, icalendar, requests, pytest; Next.js 16, React 19, TypeScript, Tailwind v4.

**Spec:** `docs/superpowers/specs/2026-12-05-sports-games-design.md`

## Global Constraints

- **Source:** `https://umterps.com/calendar.ashx/calendar.ics?sport_id=<id>` only. Don't scrape other Athletics pages.
- **Sports:** keys and IDs exactly as listed, in this order: `football` 3, `mbb` 5, `wbb` 11, `mlax` 7, `wlax` 15, `msoc` 8, `wsoc` 16, `vb` 38.
- **Defaults:** `sports` is empty, so there are no games. `away` is off, so home games only. With no sports, the feed output must match today's.
- **Reminders for timed games:** N days = N×24 hours before the start, and 0 ("Day of") = 2 hours before the start. Date-only games use the existing rule, N days before at `hour`.
- **Caching:** `/api/games.json` uses `Cache-Control: public, s-maxage=86400`.
- **Event details:**
  - Summary: `Terps: <title>`
  - `UID`: the Athletics UID, unchanged
  - Category: `game`
- **Commits:** don't commit (the user's global rule). After each task, stage its files with `git add`, so the reviewer can see the task as `git diff` (unstaged) on top of the staged earlier work.
- **Python commands:** run Python with `.venv/bin/python`. For Node, first run `export PATH="$HOME/.nvm/versions/node/v24.22.3/bin:$PATH"`.
- **Next.js:** this is Next.js 16. Check `node_modules/next/dist/docs/` before using any Next API you haven't seen in this repo.

## Review Focus

1. **Athletics site down or returning junk while the student picked sports:** the feed still returns the academic dates, and the preview still shows them (Task 2 `test_feed_survives_games_failure`, Task 3 browser check).
2. **One sport's file fails:** the other sports are still served (Task 1 `test_fetch_games_skips_failed_sport`).
3. **Multi-day date-only events such as tournaments:** the source's `DTEND` is exclusive. The `.ics` keeps it exclusive, and the preview shows the last day correctly (Task 1 `test_parse_date_only_game`, Task 2 `test_feed_date_only_game_reminder`, Task 3 `toGames`).
4. **A kickoff time announced or moved later:** the event keeps the same UID, so calendars update it instead of duplicating it (Task 2 `test_feed_game_uses_athletics_uid`).
5. **Old feed links and old page URLs without `sports` or `away`:** feeds behave as before, and the page falls back to the defaults (Task 2 `test_feed_without_sports_never_fetches_games`, Task 3 `parseSettings`).

---

### Task 1: Parse Athletics calendars (suggested model: haiku)

**Files:**
- Create: `athletics.py`
- Create: `tests/athletics_fixture.ics`
- Create: `tests/test_athletics.py`

**Interfaces:**
- Produces:
  - `SPORTS: dict[str, int]`, with keys and IDs as in Global Constraints and insertion order kept
  - `URL = "https://umterps.com/calendar.ashx/calendar.ics?sport_id={}"`
  - `@dataclass(frozen=True) class Game` with these fields:
    - `uid: str`
    - `sport: str`
    - `title: str`
    - `start: datetime | date`
    - `end: datetime | date`
    - `home: bool`
    - `location: str`
    - `links: tuple[str, ...]`
  - `parse_games(ics: str | bytes, sport: str) -> list[Game]`
  - `fetch_games(sports: Iterable[str] = SPORTS) -> list[Game]`, which raises `requests.RequestException` only when every sport fails
  - `game_from_json(d: dict) -> Game`, the inverse of FastAPI's JSON for `Game`

- [ ] **Step 1: Create the fixture `tests/athletics_fixture.ics`** with this exact content, using CRLF line endings or LF; icalendar accepts both:

```
BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//SIDEARM Sports//NONSGML SIDEARM//EN
X-WR-CALNAME:Men's Basketball - admin.umterps.com
BEGIN:VEVENT
UID:vcal_22397-admin.umterps.com
DTSTART:20261018T190000Z
DTEND:20261018T210000Z
LOCATION:College Park\, MD
SUMMARY:[W] Maryland Men's Basketball vs West Virginia (Exh.)
DESCRIPTION:[W] Maryland Men's Basketball vs West Virginia (Exh.)\nW 90-81 (OT)\nTV: B1G+\nStreaming Video: https://www.bigtenplus.com/live/2257677\nTickets: https://umterps.evenue.net/event/MB26/MB01\n
END:VEVENT
BEGIN:VEVENT
UID:vcal_22520-admin.umterps.com
DTSTART:20270110T170000Z
DTEND:20270110T190000Z
LOCATION:Ann Arbor\, MI
SUMMARY:Maryland Men's Basketball at Michigan
DESCRIPTION:Maryland Men's Basketball at Michigan\nRadio: Maryland Sports Radio Network\nStreaming Audio: https://live.amperwave.net/direct/terps\n
END:VEVENT
BEGIN:VEVENT
UID:vcal_22521-admin.umterps.com
DTSTART:20270214T230000Z
DTEND:20270215T010000Z
LOCATION:College Park\, MD
SUMMARY:Maryland Men's Basketball vs Northwestern - Black Out / Senior Night
DESCRIPTION:Maryland Men's Basketball vs Northwestern - Black Out / Senior Night\n
END:VEVENT
BEGIN:VEVENT
UID:vcal_22399-admin.umterps.com
DTSTART;VALUE=DATE:20270303
DTEND;VALUE=DATE:20270307
LOCATION:Las Vegas\, NV\, T-Mobile Arena
SUMMARY:Maryland Men's Basketball vs Big Ten Tournament
DESCRIPTION:Maryland Men's Basketball vs Big Ten Tournament\n
END:VEVENT
END:VCALENDAR
```

- [ ] **Step 2: Write the failing tests** in `tests/test_athletics.py`. Load the fixture once as `ICS = (Path(__file__).parent / "athletics_fixture.ics").read_text()`.

```python
def test_parse_games_titles_and_sides():
    games = parse_games(ICS, "mbb")
    assert [g.title for g in games] == [
        "Men's Basketball vs West Virginia (Exh.)",
        "Men's Basketball at Michigan",
        "Men's Basketball vs Northwestern - Black Out / Senior Night",
        "Men's Basketball vs Big Ten Tournament",
    ]
    assert [g.home for g in games] == [True, False, True, True]
    assert {g.sport for g in games} == {"mbb"}

def test_parse_timed_game():
    g = parse_games(ICS, "mbb")[0]
    assert g.uid == "vcal_22397-admin.umterps.com"
    assert g.start == datetime(2026, 10, 18, 19, 0, tzinfo=timezone.utc)
    assert g.end == datetime(2026, 10, 18, 21, 0, tzinfo=timezone.utc)
    assert g.location == "College Park, MD"

def test_parse_links_drop_score_and_other_lines():
    games = parse_games(ICS, "mbb")
    assert games[0].links == (
        "Streaming Video: https://www.bigtenplus.com/live/2257677",
        "Tickets: https://umterps.evenue.net/event/MB26/MB01",
    )
    assert games[1].links == ("Streaming Audio: https://live.amperwave.net/direct/terps",)
    assert games[2].links == ()

def test_parse_date_only_game():
    g = parse_games(ICS, "mbb")[3]
    assert (g.start, g.end) == (date(2027, 3, 3), date(2027, 3, 7))  # end stays exclusive, as in the source
    assert not isinstance(g.start, datetime)

def test_game_json_round_trip():
    # Mirrors how the API serves Game and how the feed reads it back on Vercel.
    for g in parse_games(ICS, "mbb"):
        assert game_from_json(json.loads(json.dumps(jsonable_encoder(g)))) == g

def test_fetch_games_skips_failed_sport(monkeypatch):
    def fake_get(url, **kw):
        if url == URL.format(SPORTS["football"]):
            raise requests.ConnectionError
        return SimpleNamespace(text=ICS, raise_for_status=lambda: None)
    monkeypatch.setattr(athletics.requests, "get", fake_get)
    games = fetch_games(["football", "mbb"])
    assert len(games) == 4 and {g.sport for g in games} == {"mbb"}

def test_fetch_games_raises_when_all_fail(monkeypatch):
    def fail(url, **kw):
        raise requests.ConnectionError
    monkeypatch.setattr(athletics.requests, "get", fail)
    with pytest.raises(requests.RequestException):
        fetch_games(["football", "mbb"])

def test_sports_ids():
    assert SPORTS == {"football": 3, "mbb": 5, "wbb": 11, "mlax": 7, "wlax": 15, "msoc": 8, "wsoc": 16, "vb": 38}
```

`jsonable_encoder` comes from `fastapi.encoders`.

- [ ] **Step 3: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_athletics.py -q`
Expected: the tests fail with `ModuleNotFoundError: No module named 'athletics'`.

- [ ] **Step 4: Implement `athletics.py`.**
  - **`parse_games`:** use `icalendar.Calendar.from_ical` and walk `VEVENT`s in file order.
    - Title: remove a leading `[X] ` result prefix (regex `^\[[A-Z]\]\s*`), then a leading `Maryland `.
    - `home`: true when `" vs "` is in the title.
    - `links`: description lines (stripped) that start with `Tickets:`, `Streaming Video:` or `Streaming Audio:`, kept in their original order.
    - `start` and `end`: take `.dt` as given, keeping UTC-aware datetimes or dates.
  - **`fetch_games`:** for each sport, `requests.get(URL.format(id), timeout=30)`, then `raise_for_status()`, then `parse_games(resp.text, sport)`. If a sport raises `requests.RequestException` or `ValueError`, log it with `logging.warning` and skip that sport. If no sport succeeded, raise `requests.RequestException("no athletics calendars")`.
  - **`game_from_json`:** dates parse with `date.fromisoformat` when the string has no `T`, and otherwise with `datetime.fromisoformat`. `links` becomes a tuple.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest -q`
Expected: all tests pass, the 30 existing ones plus 8 new.

- [ ] **Step 6: Stage the files**

```bash
git add athletics.py tests/athletics_fixture.ics tests/test_athletics.py
```

---

### Task 2: Serve games and add them to the feed (suggested model: sonnet)

**Files:**
- Modify: `app.py`
- Modify: `build_ics.py`
- Modify: `README.md` (feed parameters table and endpoint list)
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `SPORTS`, `Game`, `fetch_games`, `game_from_json` from Task 1.
- Produces:
  - **`GET /api/games.json`:** a list of `Game` as JSON. Each item has `uid`, `sport`, `title`, `start`, `end`, `home`, `location` and `links`. `start` and `end` are ISO strings: `2026-10-18T19:00:00Z` for timed games, or `2027-03-03` for date-only games.
  - **`GET /api/feed.ics` new parameters:** `sports` (comma-separated `SPORTS` keys, default empty) and `away` (bool, default false).
  - **`build_ics` signature:** `build_ics(events, alert_days=(7, 1), hour=9, games: Sequence[Game] = ()) -> bytes`

- [ ] **Step 1: Write the failing tests** in `tests/test_app.py`.
  - Extend the `client` fixture: `monkeypatch.setattr(app_module, "get_games", lambda: parse_games(ATHLETICS, "mbb"))`, where `ATHLETICS` is the fixture file's text.
  - Helper: `games_in(resp)` returns the VEVENTs whose `categories` is `game`.

```python
def test_games_json(client):
    rows = client.get("/api/games.json").json()
    assert len(rows) == 4
    assert rows[0]["start"] == "2026-10-18T19:00:00Z" and rows[3]["start"] == "2027-03-03"
    assert client.get("/api/games.json").headers["cache-control"] == "public, s-maxage=86400"

def test_feed_without_sports_never_fetches_games(client, monkeypatch):
    monkeypatch.setattr(app_module, "get_games", lambda: pytest.fail("fetched games without sports"))
    resp = client.get("/api/feed.ics")
    assert len(vevents(resp)) == 27 and games_in(resp) == []

def test_feed_home_games_by_default(client):
    resp = client.get("/api/feed.ics", params={"sports": "mbb"})
    assert [str(e.get("summary")) for e in games_in(resp)] == [
        "Terps: Men's Basketball vs West Virginia (Exh.)",
        "Terps: Men's Basketball vs Northwestern - Black Out / Senior Night",
        "Terps: Men's Basketball vs Big Ten Tournament",
    ]

def test_feed_away_games(client):
    assert len(games_in(client.get("/api/feed.ics", params={"sports": "mbb", "away": 1}))) == 4

def test_feed_unselected_sport_has_no_games(client):
    assert games_in(client.get("/api/feed.ics", params={"sports": "football"})) == []

def test_feed_unknown_sport_rejected(client):
    assert client.get("/api/feed.ics", params={"sports": "curling"}).status_code == 422

def test_feed_timed_game(client):
    g = games_in(client.get("/api/feed.ics", params={"sports": "mbb", "alerts": "7,1,0"}))[0]
    assert g.get("dtstart").dt == datetime(2026, 10, 18, 19, 0, tzinfo=timezone.utc)
    assert g.get("dtend").dt == datetime(2026, 10, 18, 21, 0, tzinfo=timezone.utc)
    assert str(g.get("location")) == "College Park, MD"
    assert "Tickets: https://umterps.evenue.net/event/MB26/MB01" in str(g.get("description"))
    assert triggers(g) == [timedelta(days=-7), timedelta(days=-1), timedelta(hours=-2)]

def test_feed_game_uses_athletics_uid(client):
    g = games_in(client.get("/api/feed.ics", params={"sports": "mbb"}))[0]
    assert str(g.get("uid")) == "vcal_22397-admin.umterps.com"

def test_feed_date_only_game_reminder(client):
    g = games_in(client.get("/api/feed.ics", params={"sports": "mbb", "alerts": "1", "hour": 8}))[-1]
    assert (g.get("dtstart").dt, g.get("dtend").dt) == (date(2027, 3, 3), date(2027, 3, 7))
    assert triggers(g) == [timedelta(days=-1, hours=8)]

def test_feed_survives_games_failure(client, monkeypatch):
    def fail():
        raise HTTPException(502, "down")
    monkeypatch.setattr(app_module, "get_games", fail)
    resp = client.get("/api/feed.ics", params={"sports": "mbb"})
    assert resp.status_code == 200 and len(vevents(resp)) == 27

def test_feed_reads_cached_games_json_on_vercel(client, monkeypatch):
    rows = client.get("/api/games.json").json()
    events = client.get("/api/events.json").json()
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(app_module, "get_games", lambda: pytest.fail("fetched games instead of reading games.json"))
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, **kw: FakeResponse(rows if url.endswith("games.json") else events),
    )
    assert len(games_in(client.get("/api/feed.ics", params={"sports": "mbb"}))) == 3
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_app.py -q`
Expected: the new tests fail. `/api/games.json` returns 404, and the feed has no games.

- [ ] **Step 3: Implement the changes in `app.py` and `build_ics.py`.**
  - **`app.py`:**
    - Add `get_games() -> list[Game]`, with its own 24-hour module cache like `get_events`. It raises `HTTPException(502, "could not fetch the athletics calendar")` when `fetch_games` raises `requests.RequestException`.
    - Add `get_feed_games(base_url) -> list[Game]`, mirroring `get_feed_events`. On Vercel it reads `{base_url}api/games.json` with `game_from_json`, and otherwise it uses `get_games()`.
    - Add the `/api/games.json` route with the cache header.
    - In `feed`: `wanted_sports = parse_set(sports, tuple(SPORTS), "sport")`. Fetch games only when `wanted_sports` isn't empty, and catch `HTTPException` as no games. Keep games where `g.sport in wanted_sports and (g.home or away)`, then pass them to `build_ics`.
  - **`build_ics.py`:** for each game, add a VEVENT:
    - `uid` = `game.uid`
    - `summary` = `f"Terps: {game.title}"`
    - `dtstart` and `dtend` from the game, `dtstamp` = now
    - `location` and `categories` = `["game"]`
    - `description` = the links joined with `"\n"`, only when there are links
  - **Game alarms:** a timed game (`isinstance(start, datetime)`) uses trigger `timedelta(days=-d)` when `d` isn't 0, and `timedelta(hours=-2)` when it is. A date-only game uses the existing `timedelta(days=-d, hours=hour)`. Reuse the existing alarm description wording. Factor out an alarm helper only if both paths share it.
  - **`README.md`:** add `sports` (keys listed, default none) and `away` (`1` includes away games, default home only) to the feed parameters table. Add `/api/games.json` to the endpoint list, and add a note that each sport's Athletics file covers the current season only.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest -q`
Expected: all tests pass.

- [ ] **Step 5: Stage the files**

```bash
git add app.py build_ics.py README.md tests/test_app.py
```

---

### Task 3: Games on the page (suggested model: sonnet)

**Files:**
- Modify: `lib/calendar.ts`
- Modify: `components/customizer.tsx`
- Modify: `components/timeline.tsx`
- Modify: `app/page.tsx`

**Interfaces:**
- Consumes: `/api/games.json` from Task 2, and the feed parameters `sports` and `away`.
- Produces, in `lib/calendar.ts`:
  - `Category` gains `"game"`. `CATS` is unchanged, since it drives the Events chips.
  - `CAT_NAME` includes `game: "Game"`.
  - `SPORTS: [string, string][]`, in Global Constraints order: `Football`, `Men's basketball`, `Women's basketball`, `Men's lacrosse`, `Women's lacrosse`, `Men's soccer`, `Women's soccer`, `Volleyball`
  - `type ApiGame = { uid: string; sport: string; title: string; start: string; end: string; home: boolean; location: string; links: string[] }`
  - `CalEvent` gains optional `uid?: string`, `sport?: string`, `home?: boolean` and `at?: Date`. `at` is the start time for timed games only.
  - `Settings` gains `sports: string[]` and `away: boolean`. In `DEFAULTS`: `sports: []`, `away: false`.
  - `toGames(data: ApiGame[]): CalEvent[]`

- [ ] **Step 1: Update `lib/calendar.ts`.**
  - **`toGames`:**
    - Timed (`start` contains `"T"`): `at = new Date(start)`. `s` and `e` are the local calendar days of `start` and `end`.
    - Date-only: `s = parseDay(start)`, and `e = parseDay(end)` minus one day, because the source's end is exclusive.
    - Every game gets `category: "game"`, `term: ""` and `termKey: ""`.
  - **`upcoming`:** academic events keep today's filter. Games pass when `s.sports.includes(e.sport!) && (e.home || s.away) && e.e >= today`.
  - **`reminders`:** for a game with `at`, each alert `d` becomes `at − 2h` when `d === 0`, and otherwise `at − d×24h`. Keep only future times, sorted. Everything else is unchanged.
  - **`parseSettings`:** `sports` uses `keep(list("sports"), SPORTS keys, [])`, and `away` is `q.get("away") === "1"`.
  - **`toParams`:** add `sports: s.sports.join(",")` and `away: s.away ? "1" : "0"`.

- [ ] **Step 2: Add a "Games" group to `components/customizer.tsx`** between "Events" and "Terms".
  - Sport chips: `<Chips options={SPORTS} value={settings.sports} ...>`.
  - Under them, a second `Chips` with the single option `[["away", "Include away games"]]`, with value `settings.away ? ["away"] : []`. Clicking it toggles `away`.
  - Info tooltip text: "Game times come from the Maryland Athletics schedule. Home games only unless you include away games."

- [ ] **Step 3: Update `components/timeline.tsx`.**
  - `DOT.game = "bg-background ring-1 ring-foreground ring-inset"`, a hollow square, so no new brand color.
  - In `Row`, when `e.category === "game"`, add `· 12:00 PM` from `e.at` to the detail line, formatted with `toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })`. Without `at`, show `· Time TBA`. Games show no "Happening now" label.
  - Row `key`: use `e.uid ?? the existing key`.

- [ ] **Step 4: Update `app/page.tsx`.**
  - Fetch `/api/games.json` in the existing effect. If it fails, leave games as `[]`. Don't set `failed`, since that hides the academic dates.
  - Build rows from `[...events, ...games]`.
  - Add a "Games" item with `DOT.game` to the legend under `CATS`.
  - Add this FAQ entry after "Does it update automatically?", with this exact copy:
    - **Question:** "Where do game times come from?"
    - **Answer:** "From the Maryland Athletics schedule, checked daily. A game without a set time shows as an all-day event until Athletics announces one, then the time updates in your calendar."

- [ ] **Step 5: Run lint, type check and build**

Run: `npm run lint && npx tsc --noEmit && npm run build`
Expected: all three succeed. `next build` may stop once on a Next.js security notice. If so, rerun it once and report the notice. Don't run the upgrade.

- [ ] **Step 6: Stage the files**

```bash
git add lib/calendar.ts components/customizer.tsx components/timeline.tsx app/page.tsx
```

---

### Task 4: Verify end to end (run by the controller, not a subagent)

- [ ] **Step 1: Run everything.** Run `.venv/bin/python -m pytest -q`, then `npm run lint && npm run build`. All must pass.
- [ ] **Step 2: Check the real feed.** Start uvicorn on port 8000 and `next dev` bound to 127.0.0.1. Fetch `/api/feed.ics?sports=mbb,wbb&away=1&alerts=1,0`, and confirm that the basketball games have UTC times and that the date-only games are all-day.
- [ ] **Step 3: Check the page in the browser** at desktop and 375px wide:
  - The Games chips work.
  - The preview shows game times or "Time TBA".
  - The Away toggle adds away games.
  - A page URL without `sports` loads with no games selected.
  - Blocking `/api/games.json` still shows the academic dates.
- [ ] **Step 4: Rerun the load test** with `loadtest/run.sh`, which uses the default feeds without games. Compare requests per second with the Dec 1 result of about 385.
