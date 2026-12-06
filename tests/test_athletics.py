import json
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from fastapi.encoders import jsonable_encoder

import athletics
from athletics import SPORTS, URL, fetch_games, game_from_json, parse_games

ICS = (Path(__file__).parent / "athletics_fixture.ics").read_text()


def test_parse_games_titles_and_sides():
    games = parse_games(ICS, "mbb")
    assert [g.title for g in games] == [
        "Men's Basketball vs West Virginia (Exh.)",
        "Men's Basketball at Michigan",
        "Men's Basketball vs Northwestern - Black Out / Senior Night",
        "Men's Basketball vs Big Ten Tournament",
    ]
    assert [g.home for g in games] == [True, False, True, False]  # the tournament is "vs" but off campus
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
    assert (g.start, g.end) == (date(2027, 3, 3), date(2027, 3, 7))
    assert not isinstance(g.start, datetime)


def test_game_json_round_trip():
    for g in parse_games(ICS, "mbb"):
        assert game_from_json(json.loads(json.dumps(jsonable_encoder(g)))) == g


def test_home_needs_campus_venue():
    def home(title, location):
        ics = (
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:x\nDTSTART:20270101T170000Z\nDTEND:20270101T190000Z\n"
            f"LOCATION:{location}\nSUMMARY:{title}\nEND:VEVENT\nEND:VCALENDAR\n"
        )
        return parse_games(ics, "football")[0].home

    assert home("Maryland Football vs Wisconsin", "SECU Stadium, SECU Stadium")
    assert home("Maryland Volleyball vs USC", "College Park\\, MD\\, XFINITY Center")
    assert not home("Maryland Women's Basketball vs Duke", "Brooklyn\\, NY\\, Barclays Center")
    assert not home("Maryland Football at Purdue", "College Park\\, MD")
    assert not home("Maryland Football vs Navy", "")


def test_fetch_games_skips_failed_sport(monkeypatch):
    def fake_get(url, **kw):
        if url == URL.format(SPORTS["football"]):
            raise requests.ConnectionError
        return SimpleNamespace(text=ICS, raise_for_status=lambda: None)

    monkeypatch.setattr(athletics.requests, "get", fake_get)
    games = fetch_games(["football", "mbb"])
    assert len(games) == 4 and {g.sport for g in games} == {"mbb"}


def test_fetch_games_sends_user_agent(monkeypatch):
    seen = []

    def fake_get(url, **kw):
        seen.append(kw["headers"]["User-Agent"])
        return SimpleNamespace(text=ICS, raise_for_status=lambda: None)

    monkeypatch.setattr(athletics.requests, "get", fake_get)
    fetch_games(["mbb"])
    assert seen == ["umd-calendar/1.0"]


def test_fetch_games_skips_malformed_sport(monkeypatch):
    malformed = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:x\r\n"
        "DTSTART:20261018T190000Z\r\nSUMMARY:Maryland Men's Basketball vs Test\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )

    def fake_get(url, **kw):
        text = malformed if url == URL.format(SPORTS["football"]) else ICS
        return SimpleNamespace(text=text, raise_for_status=lambda: None)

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
