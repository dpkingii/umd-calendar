import os
import re
import time
from datetime import date
from typing import Literal

import requests
from fastapi import FastAPI, HTTPException, Query, Request, Response

from athletics import SPORTS, Game, fetch_games, game_from_json
from build_ics import build_ics
from scrape import CATEGORIES, Event, fetch_events

TERMS = ("fall", "winter", "spring", "summer")
CACHE_SECONDS = 24 * 3600
SUB_PATTERN = re.compile(r"[A-Za-z0-9-]{8,40}")

app = FastAPI()
_cache: tuple[float, list[Event]] | None = None
_games_cache: tuple[float, list[Game]] | None = None


def get_events() -> list[Event]:
    global _cache
    if _cache is None or time.time() - _cache[0] > CACHE_SECONDS:
        try:
            _cache = (time.time(), fetch_events())
        except requests.RequestException:
            raise HTTPException(502, "could not fetch the UMD calendar")
    return _cache[1]


def get_feed_events(base_url: str) -> list[Event]:
    # Every subscriber has a unique feed URL, so the CDN can't share cached feeds between them.
    # Reading the one CDN-cached events.json instead keeps scrapes to about one a day.
    if os.environ.get("VERCEL"):
        try:
            resp = requests.get(f"{base_url}api/events.json", timeout=5)
            resp.raise_for_status()
            return [
                Event(e["title"], e["term"], date.fromisoformat(e["start"]), date.fromisoformat(e["end"]), e["category"])
                for e in resp.json()
            ]
        except requests.RequestException:
            pass
    return get_events()


def get_games() -> list[Game]:
    global _games_cache
    if _games_cache is None or time.time() - _games_cache[0] > CACHE_SECONDS:
        try:
            _games_cache = (time.time(), fetch_games())
        except requests.RequestException:
            raise HTTPException(502, "could not fetch the athletics calendar")
    return _games_cache[1]


def get_feed_games(base_url: str) -> list[Game]:
    if os.environ.get("VERCEL"):
        try:
            resp = requests.get(f"{base_url}api/games.json", timeout=5)
            resp.raise_for_status()
            return [game_from_json(g) for g in resp.json()]
        except (requests.RequestException, ValueError, KeyError):
            raise HTTPException(502, "could not read the games list")
    return get_games()


def parse_set(raw: str, allowed: tuple[str, ...], name: str) -> set[str]:
    values = {v for v in raw.split(",") if v}
    unknown = values - set(allowed)
    if unknown:
        raise HTTPException(422, f"unknown {name}: {sorted(unknown)}")
    return values


def parse_alerts(raw: str) -> tuple[int, ...]:
    try:
        days = {int(v) for v in raw.split(",") if v}
    except ValueError:
        raise HTTPException(422, "alerts must be comma-separated whole numbers")
    if len(days) > 6 or any(d < 0 or d > 60 for d in days):
        raise HTTPException(422, "alerts: at most 6 values, each 0-60 days")
    return tuple(sorted(days, reverse=True))


def supabase_post(path: str, **kwargs) -> requests.Response | None:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not url:
        return None
    return requests.post(
        f"{url}/rest/v1/{path}",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=2,
        **kwargs,
    )


def insert_row(table: str, row: dict) -> None:
    # Counting is best-effort, a database problem must never break someone's calendar.
    try:
        supabase_post(table, json=row)
    except requests.RequestException:
        pass


def subscriber_count() -> int | None:
    try:
        resp = supabase_post("rpc/subscriber_count")
        return resp.json() if resp is not None and resp.ok else None
    except (requests.RequestException, ValueError):
        return None


def record_hit(sub: str) -> None:
    # A repeat hit on the same day gets a 409 from the primary key, which is fine.
    if SUB_PATTERN.fullmatch(sub):
        insert_row("feed_hits", {"sub": sub})


@app.post("/api/click")
def click(method: Literal["google", "apple", "copy"], sub: str = "") -> Response:
    insert_row("subscribe_clicks", {"method": method, "sub": sub if SUB_PATTERN.fullmatch(sub) else None})
    return Response(status_code=204)


@app.get("/api/stats")
def stats(response: Response) -> dict[str, int | None]:
    response.headers["Cache-Control"] = "public, s-maxage=3600"
    return {"subscribers": subscriber_count()}


@app.get("/api/events.json")
def events(response: Response) -> list[Event]:
    response.headers["Cache-Control"] = "public, s-maxage=86400"
    return get_events()


@app.get("/api/games.json")
def games(response: Response) -> list[Game]:
    response.headers["Cache-Control"] = "public, s-maxage=86400"
    return get_games()


@app.get("/api/feed.ics")
def feed(
    request: Request,
    alerts: str = "7,1",
    hour: int = Query(9, ge=0, le=23),
    cats: str = ",".join(CATEGORIES),
    terms: str = ",".join(TERMS),
    sub: str = "",
    sports: str = "",
    away: bool = False,
) -> Response:
    record_hit(sub)
    alert_days = parse_alerts(alerts)
    wanted_cats = parse_set(cats, CATEGORIES, "category")
    wanted_terms = parse_set(terms, TERMS, "term")
    selected = [
        e
        for e in get_feed_events(str(request.base_url))
        if e.category in wanted_cats and e.term.split()[0].lower() in wanted_terms
    ]
    wanted_sports = parse_set(sports, tuple(SPORTS), "sport")
    selected_games = []
    if wanted_sports:
        try:
            all_games = get_feed_games(str(request.base_url))
        except HTTPException:
            # A feed without its games makes calendar apps delete them; an error keeps their last copy.
            raise HTTPException(503, "games are unavailable, try again later", headers={"Cache-Control": "no-store"})
        selected_games = [g for g in all_games if g.sport in wanted_sports and (g.home or away)]
    return Response(
        build_ics(selected, alert_days, hour, selected_games),
        media_type="text/calendar",
        headers={"Cache-Control": "public, s-maxage=86400"},
    )

