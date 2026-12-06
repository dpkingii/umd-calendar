import re
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from icalendar import Alarm, Calendar, Event as IcsEvent

from athletics import Game
from scrape import Event


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def add_alarm(item: IcsEvent, title: str, days: int, trigger: timedelta) -> None:
    alarm = Alarm()
    alarm.add("action", "DISPLAY")
    alarm.add("description", f"{title} starts in {days} day{'s' if days != 1 else ''}" if days else f"{title} is today")
    alarm.add("trigger", trigger)
    item.add_component(alarm)


def build_ics(
    events: list[Event], alert_days: tuple[int, ...] = (7, 1), hour: int = 9, games: Sequence[Game] = ()
) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//umd-calendar//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", "UMD Academic Calendar")
    now = datetime.now(timezone.utc)
    for e in events:
        item = IcsEvent()
        item.add("uid", f"{slug(e.term)}-{slug(e.title)}-{e.start.isoformat()}@umd-calendar")
        item.add("summary", f"UMD: {e.title}")
        item.add("dtstart", e.start)
        item.add("dtend", e.end + timedelta(days=1))
        item.add("dtstamp", now)
        item.add("categories", [e.category])
        for days in alert_days:
            add_alarm(item, e.title, days, timedelta(days=-days, hours=hour))
        cal.add_component(item)
    for g in games:
        item = IcsEvent()
        item.add("uid", g.uid)
        item.add("summary", f"Terps: {g.title}")
        item.add("dtstart", g.start)
        item.add("dtend", g.end)
        item.add("dtstamp", now)
        item.add("location", g.location)
        item.add("categories", ["game"])
        if g.links:
            item.add("description", "\n".join(g.links))
        for days in alert_days:
            if isinstance(g.start, datetime):
                trigger = timedelta(days=-days) if days else timedelta(hours=-2)
            else:
                trigger = timedelta(days=-days, hours=hour)
            add_alarm(item, g.title, days, trigger)
        cal.add_component(item)
    return cal.to_ical()
