"""Read-only panel calendars: CMD_GET_CALENDAR_CONFIG.

Reply shape seen on an SPC4300 (firmware 3.14.1)::

    <CALENDARS>
      <CALENDAR ID="2" GID="0" NAME="..." WEEK_TYPES="111...1" />
      <CALENDAR_WEEK CALENDAR="2" WEEK="1" SUN="06:00;23:00" MON="..." ... />
      <CALENDAR_WEEK CALENDAR="2" WEEK="2" SUN="" ... />
      <CALENDAR_EXCEPT ID="1" GID="0" NAME="..." START="241226" END="261226"
                       TIMES="08:00;12:00" CALENDARS="0D00000000000000" />
    </CALENDARS>

- ``WEEK_TYPES`` has one digit per ISO week of the year (53): the week type
  (1-3) that applies that week.
- Each ``CALENDAR_WEEK`` holds, per week type and day, space-separated
  periods ``start;end``. An end of ``--:--`` means the period has no end time
  on that day (the panel shows such entries as a single time); it is treated
  as a one-minute event. ``24:00`` is the end of the day; an end before the
  start is taken as the next day.
- ``CALENDAR_EXCEPT`` is an exception day or period shared by one or more
  calendars. ``START`` and ``END`` are ``DDMMYY``. ``TIMES`` replaces the
  week times on those days (empty = no period). In ``CALENDARS`` byte
  ``n-1`` from the left holds calendars ``8(n-1)+1..8n``, lowest bit first:
  ``0D00...`` = calendars 1, 3 and 4.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from xml.etree.ElementTree import Element

from .flexml import (
    FlexMLError,
    _build_command_envelope,
    _parse_reply_root,
    _validate_reply,
)

DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
NO_TIME = "--:--"
NAME_MAX = 100


@dataclass(frozen=True)
class CalendarPeriod:
    """One period of a calendar day; ``end`` is None for a single time."""

    start: str
    end: str | None


@dataclass
class SpcCalendar:
    """One panel calendar."""

    calendar_id: int
    name: str
    week_types: str
    # week type -> day (MON..SUN) -> periods
    weeks: dict[int, dict[str, list[CalendarPeriod]]] = field(default_factory=dict)

    def week_type_for(self, day: date) -> int | None:
        """Return the week type (1-3) that applies to ``day``."""
        week = day.isocalendar().week
        if week > len(self.week_types):
            return None
        try:
            return int(self.week_types[week - 1])
        except ValueError:
            return None

    def periods_for(self, day: date) -> list[CalendarPeriod]:
        """Return the week periods of ``day`` (exceptions not applied)."""
        week_type = self.week_type_for(day)
        if week_type is None:
            return []
        return self.weeks.get(week_type, {}).get(DAYS[day.weekday()], [])


@dataclass(frozen=True)
class SpcCalendarException:
    """One exception day or period, shared by one or more calendars."""

    exception_id: int
    name: str
    start: date
    end: date
    periods: tuple[CalendarPeriod, ...]
    calendars: tuple[int, ...]


def build_calendar_config_command(username: str, password: str) -> str:
    """Build CMD_GET_CALENDAR_CONFIG (all calendars and exceptions)."""
    return _build_command_envelope("<CMD_GET_CALENDAR_CONFIG />", username, password)


def _valid_time(value: str) -> bool:
    if value == NO_TIME or len(value) != 5 or value[2] != ":":
        return False
    hours, minutes = value[:2], value[3:]
    return (
        hours.isdigit()
        and minutes.isdigit()
        and (int(hours) < 24 or value == "24:00")
        and int(minutes) < 60
    )


def parse_periods(value: str) -> list[CalendarPeriod]:
    """Parse ``"06:00;23:00 09:00;--:--"`` into periods; skip malformed ones."""
    periods: list[CalendarPeriod] = []
    for item in value.split():
        start, _, end = item.partition(";")
        if not _valid_time(start):
            continue
        periods.append(CalendarPeriod(start, end if _valid_time(end) else None))
    return periods


def format_periods(periods: list[CalendarPeriod] | tuple[CalendarPeriod, ...]) -> str:
    """Format periods the way the panel sends them."""
    return " ".join(f"{p.start};{p.end or NO_TIME}" for p in periods)


def _wall_time(day: date, value: str, timezone: tzinfo) -> datetime:
    """Return ``HH:MM`` on ``day`` as an existing moment in ``timezone``.

    A time skipped when the clocks go forward (02:30 in a 02:00-03:00 gap)
    never occurs; it becomes the first minute after the gap, when a clock
    shows a time at or after it. A time that occurs twice when the clocks go
    back is the first occurrence.
    """
    if value == "24:00":
        moment = datetime.combine(day + timedelta(days=1), time(0, 0), timezone)
    else:
        moment = datetime.combine(day, time(int(value[:2]), int(value[3:])), timezone)
    wall = moment.replace(tzinfo=None)
    # Gaps are at most a few hours; HH:MM times move a minute at a time.
    for _ in range(24 * 60):
        if moment.astimezone(UTC).astimezone(timezone).replace(tzinfo=None) == wall:
            return moment
        moment += timedelta(minutes=1)
        wall = moment.replace(tzinfo=None)
    return moment  # pragma: no cover - no time zone has a gap this long


def period_times(
    day: date, period: CalendarPeriod, timezone: tzinfo
) -> tuple[datetime, datetime]:
    """Return start and end of a period on ``day``, the end after the start.

    The times are compared as moments (in UTC), so a period that crosses a
    daylight saving change keeps its real length, and an end in a skipped
    hour never comes before the start.
    """
    start = _wall_time(day, period.start, timezone)
    if period.end is None:
        return start, start + timedelta(minutes=1)
    end = _wall_time(day, period.end, timezone)
    if period.end < period.start and period.end != "24:00":
        # An end before the start is read as the next day (an overnight
        # period). Not seen on a panel; the safer reading than dropping it.
        end = _wall_time(day + timedelta(days=1), period.end, timezone)
    if end.astimezone(UTC) <= start.astimezone(UTC):
        # Equal times, or both inside the hour skipped by the clock change.
        end = start + timedelta(minutes=1)
    return start, end


def calendars_from_mask(mask: str) -> tuple[int, ...]:
    """Return the calendar IDs in a CALENDARS mask."""
    ids: list[int] = []
    for index in range(0, len(mask) - 1, 2):
        try:
            byte = int(mask[index : index + 2], 16)
        except ValueError:
            return ()
        ids += [index // 2 * 8 + bit + 1 for bit in range(8) if byte & (1 << bit)]
    return tuple(ids)


def _panel_date(value: str) -> date | None:
    try:
        return datetime.strptime(value.strip(), "%d%m%y").date()
    except ValueError:
        return None


def _reply(response: str) -> Element:
    root = _parse_reply_root(response)
    reply = root.find("REPLY_GET_CALENDAR_CONFIG")
    if reply is None:
        raise FlexMLError("REPLY_GET_CALENDAR_CONFIG not found")
    _validate_reply(reply, "REPLY_GET_CALENDAR_CONFIG")
    return reply


def parse_calendar_config(
    response: str,
) -> tuple[dict[int, SpcCalendar], dict[int, SpcCalendarException]]:
    """Parse REPLY_GET_CALENDAR_CONFIG into calendars and exceptions by ID."""
    reply = _reply(response)
    calendars: dict[int, SpcCalendar] = {}
    for element in reply.iter("CALENDAR"):
        try:
            calendar_id = int(element.get("ID", ""))
        except ValueError:
            continue
        calendars[calendar_id] = SpcCalendar(
            calendar_id=calendar_id,
            name=element.get("NAME", "").strip()[:NAME_MAX],
            week_types=element.get("WEEK_TYPES", ""),
        )
    for element in reply.iter("CALENDAR_WEEK"):
        try:
            calendar_id = int(element.get("CALENDAR", ""))
            week_type = int(element.get("WEEK", ""))
        except ValueError:
            continue
        calendar = calendars.get(calendar_id)
        if calendar is None:
            continue
        calendar.weeks[week_type] = {
            day: parse_periods(element.get(day, "")) for day in DAYS
        }
    exceptions: dict[int, SpcCalendarException] = {}
    for element in reply.iter("CALENDAR_EXCEPT"):
        try:
            exception_id = int(element.get("ID", ""))
        except ValueError:
            continue
        start = _panel_date(element.get("START", ""))
        end = _panel_date(element.get("END", ""))
        if start is None or end is None or end < start:
            continue
        exceptions[exception_id] = SpcCalendarException(
            exception_id=exception_id,
            name=element.get("NAME", "").strip()[:NAME_MAX],
            start=start,
            end=end,
            periods=tuple(parse_periods(element.get("TIMES", ""))),
            calendars=calendars_from_mask(element.get("CALENDARS", "")),
        )
    return calendars, exceptions
