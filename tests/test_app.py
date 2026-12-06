from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from icalendar import Calendar

import app as app_module
from athletics import parse_games
from scrape import parse_calendar

HTML = (Path(__file__).parent / "catalog_fixture.html").read_text()
ATHLETICS = (Path(__file__).parent / "athletics_fixture.ics").read_text()


@pytest.fixture
def client(monkeypatch):
    events = parse_calendar(HTML)
    monkeypatch.setattr(app_module, "get_events", lambda: events)
    monkeypatch.setattr(app_module, "get_games", lambda: parse_games(ATHLETICS, "mbb"))
    return TestClient(app_module.app)


def vevents(resp):
    return list(Calendar.from_ical(resp.content).walk("VEVENT"))


def games_in(resp):
    return [e for e in vevents(resp) if str(e.get("categories").cats[0]) == "game"]


def triggers(event):
    return sorted(a.get("trigger").dt for a in event.walk("VALARM"))


def fall_break(resp):
    return next(e for e in vevents(resp) if e.get("summary") == "UMD: Fall Break")


def test_default_feed(client):
    resp = client.get("/api/feed.ics")
    assert resp.headers["content-type"].startswith("text/calendar")
    assert len(vevents(resp)) == 27
    assert triggers(fall_break(resp)) == [timedelta(days=-7, hours=9), timedelta(days=-1, hours=9)]


def test_custom_alerts_and_hour(client):
    resp = client.get("/api/feed.ics", params={"alerts": "14,0", "hour": 8})
    assert triggers(fall_break(resp)) == [timedelta(days=-14, hours=8), timedelta(hours=8)]


def test_no_alerts(client):
    resp = client.get("/api/feed.ics", params={"alerts": ""})
    assert triggers(fall_break(resp)) == []


def test_category_filter(client):
    resp = client.get("/api/feed.ics", params={"cats": "finals"})
    assert {str(e.get("categories").cats[0]) for e in vevents(resp)} == {"finals"}


def test_term_filter(client):
    resp = client.get("/api/feed.ics", params={"terms": "winter"})
    assert len(vevents(resp)) == 3


@pytest.mark.parametrize(
    "params",
    [{"alerts": "abc"}, {"alerts": "61"}, {"alerts": "1,2,3,4,5,6,7"}, {"hour": 24}, {"cats": "nope"}, {"terms": "nope"}],
)
def test_invalid_params_rejected(client, params):
    assert client.get("/api/feed.ics", params=params).status_code == 422


@pytest.fixture
def posts(monkeypatch):
    calls = []
    monkeypatch.setenv("SUPABASE_URL", "https://db.example")
    monkeypatch.setenv("SUPABASE_KEY", "key")
    monkeypatch.setattr(app_module.requests, "post", lambda url, **kw: calls.append((url, kw["json"])))
    return calls


def test_feed_records_subscriber(client, posts):
    client.get("/api/feed.ics", params={"sub": "3f2b9c1e-0a4d-4e8f-9b7a-1c2d3e4f5a6b"})
    assert posts == [("https://db.example/rest/v1/feed_hits", {"sub": "3f2b9c1e-0a4d-4e8f-9b7a-1c2d3e4f5a6b"})]


@pytest.mark.parametrize("sub", ["", "short", "not valid!"])
def test_feed_skips_missing_or_bad_subscriber(client, posts, sub):
    client.get("/api/feed.ics", params={"sub": sub})
    assert posts == []


def test_feed_survives_database_errors(client, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://db.example")

    def fail(*args, **kwargs):
        raise app_module.requests.ConnectionError

    monkeypatch.setattr(app_module.requests, "post", fail)
    resp = client.get("/api/feed.ics", params={"sub": "3f2b9c1e-0a4d-4e8f-9b7a-1c2d3e4f5a6b"})
    assert resp.status_code == 200


def test_click_records_method_and_subscriber(client, posts):
    resp = client.post("/api/click", params={"method": "google", "sub": "3f2b9c1e-0a4d-4e8f-9b7a-1c2d3e4f5a6b"})
    assert resp.status_code == 204
    assert posts == [
        ("https://db.example/rest/v1/subscribe_clicks", {"method": "google", "sub": "3f2b9c1e-0a4d-4e8f-9b7a-1c2d3e4f5a6b"})
    ]


def test_click_counts_without_valid_subscriber(client, posts):
    client.post("/api/click", params={"method": "copy", "sub": "not valid!"})
    assert posts == [("https://db.example/rest/v1/subscribe_clicks", {"method": "copy", "sub": None})]


def test_click_rejects_unknown_method(client, posts):
    assert client.post("/api/click", params={"method": "outlook"}).status_code == 422
    assert posts == []


class FakeResponse:
    ok = True

    def __init__(self, rows):
        self.rows = rows

    def raise_for_status(self):
        pass

    def json(self):
        return self.rows


def test_stats_reports_subscriber_count(client, monkeypatch):
    urls = []
    monkeypatch.setenv("SUPABASE_URL", "https://db.example")
    monkeypatch.setattr(app_module.requests, "post", lambda url, **kw: urls.append(url) or FakeResponse(312))
    assert client.get("/api/stats").json() == {"subscribers": 312}
    assert urls == ["https://db.example/rest/v1/rpc/subscriber_count"]


def test_stats_survives_database_errors(client, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://db.example")

    def fail(*args, **kwargs):
        raise app_module.requests.ConnectionError

    monkeypatch.setattr(app_module.requests, "post", fail)
    assert client.get("/api/stats").json() == {"subscribers": None}


def test_feed_reads_cached_events_json_on_vercel(client, monkeypatch):
    rows = client.get("/api/events.json").json()
    urls = []
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(app_module, "get_events", lambda: pytest.fail("feed scraped instead of reading events.json"))
    monkeypatch.setattr(app_module.requests, "get", lambda url, **kw: urls.append(url) or FakeResponse(rows))
    resp = client.get("/api/feed.ics")
    assert urls == ["http://testserver/api/events.json"]
    assert len(vevents(resp)) == 27


def test_feed_falls_back_to_scraping_when_events_json_fails(client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")

    def fail(*args, **kwargs):
        raise app_module.requests.ConnectionError

    monkeypatch.setattr(app_module.requests, "get", fail)
    assert len(vevents(client.get("/api/feed.ics"))) == 27


def test_events_json(client):
    rows = client.get("/api/events.json").json()
    assert len(rows) == 27
    assert {
        "title": "Fall Break",
        "term": "Fall Semester",
        "start": "2026-10-12",
        "end": "2026-10-13",
        "category": "break",
    } in rows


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
    assert resp.headers["cache-control"] == "public, s-maxage=600"
    assert client.get("/api/feed.ics").headers["cache-control"] == "public, s-maxage=86400"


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


def test_feed_without_games_when_games_json_malformed(client, monkeypatch):
    events = client.get("/api/events.json").json()
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(app_module, "get_games", lambda: pytest.fail("fetched games inline"))
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, **kw: FakeResponse([{"nope": 1}] if url.endswith("games.json") else events),
    )
    resp = client.get("/api/feed.ics", params={"sports": "mbb"})
    assert resp.status_code == 200
    assert len(vevents(resp)) == 27
    assert len(games_in(resp)) == 0
    assert resp.headers["cache-control"] == "public, s-maxage=600"
