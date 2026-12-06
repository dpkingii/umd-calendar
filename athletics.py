import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

import requests
from icalendar import Calendar

SPORTS = {"football": 3, "mbb": 5, "wbb": 11, "mlax": 7, "wlax": 15, "msoc": 8, "wsoc": 16, "vb": 38}

URL = "https://umterps.com/calendar.ashx/calendar.ics?sport_id={}"

RESULT_RE = re.compile(r"^\[[A-Z]\]\s*")

LINK_PREFIXES = ("Tickets:", "Streaming Video:", "Streaming Audio:")

HEADERS = {"User-Agent": "umd-calendar/1.0"}

# Athletics labels neutral-site games "vs" too (tournaments, Barclays Center, Paris), so the venue decides.
CAMPUS = ("College Park", "SECU Stadium")


@dataclass(frozen=True)
class Game:
    uid: str
    sport: str
    title: str
    start: datetime | date
    end: datetime | date
    home: bool
    location: str
    links: tuple[str, ...]


def parse_games(ics: str | bytes, sport: str) -> list[Game]:
    games = []
    for event in Calendar.from_ical(ics).walk("VEVENT"):
        title = RESULT_RE.sub("", str(event["SUMMARY"])).removeprefix("Maryland ")
        description = str(event.get("DESCRIPTION", ""))
        links = tuple(
            line.strip()
            for line in description.splitlines()
            if line.strip().startswith(LINK_PREFIXES)
        )
        location = str(event.get("LOCATION", ""))
        games.append(
            Game(
                uid=str(event["UID"]),
                sport=sport,
                title=title,
                start=event["DTSTART"].dt,
                end=event["DTEND"].dt,
                home=" vs " in title and any(place in location for place in CAMPUS),
                location=location,
                links=links,
            )
        )
    return games


def fetch_games(sports: Iterable[str] = SPORTS) -> list[Game]:
    games = []
    fetched = False
    for sport in sports:
        try:
            resp = requests.get(URL.format(SPORTS[sport]), headers=HEADERS, timeout=10)
            resp.raise_for_status()
            found = parse_games(resp.text, sport)
        except (requests.RequestException, ValueError, KeyError) as exc:
            logging.warning("skipping %s athletics calendar: %s", sport, exc)
            continue
        games.extend(found)
        fetched = True
    if not fetched:
        raise requests.RequestException("no athletics calendars")
    return games


def _when(value: str) -> date | datetime:
    if "T" in value:
        return datetime.fromisoformat(value)
    return date.fromisoformat(value)


def game_from_json(d: dict) -> Game:
    return Game(
        uid=d["uid"],
        sport=d["sport"],
        title=d["title"],
        start=_when(d["start"]),
        end=_when(d["end"]),
        home=d["home"],
        location=d["location"],
        links=tuple(d["links"]),
    )
