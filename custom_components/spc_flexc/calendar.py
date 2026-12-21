"""Panel calendars (CMD_GET_CALENDAR_CONFIG) as read-only calendar entities."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .coordinator import SpcFlexCCoordinator
from .flexc.calendars import (
    SpcCalendar,
    SpcCalendarException,
    format_periods,
    period_times,
)
from .flexc.device import build_panel_device_info

# How far ahead the entity looks for its current or next period.
LOOKAHEAD_DAYS = 7


def calendar_events(
    calendar: SpcCalendar,
    start: datetime,
    end: datetime,
    exceptions: list[SpcCalendarException],
) -> list[CalendarEvent]:
    """Return the calendar's periods that overlap ``start``..``end``.

    On a day covered by an exception of this calendar, the exception's times
    replace the week times (an exception without times means no period).
    """
    timezone = start.tzinfo or dt_util.get_default_time_zone()
    mine = [e for e in exceptions if calendar.calendar_id in e.calendars]
    events: list[CalendarEvent] = []
    # A period of the day before can still be running at ``start``.
    day = (start - timedelta(days=1)).astimezone(timezone).date()
    last = end.astimezone(timezone).date()
    while day <= last:
        exception = next((e for e in mine if e.start <= day <= e.end), None)
        periods = (
            calendar.periods_for(day) if exception is None else list(exception.periods)
        )
        for period in periods:
            period_start, period_end = period_times(day, period, timezone)
            if period_end <= start or period_start >= end:
                continue
            summary = calendar.name or f"Calendar {calendar.calendar_id}"
            if exception is not None:
                summary = f"{summary}: {exception.name}"
            events.append(
                CalendarEvent(
                    start=period_start,
                    end=period_end,
                    summary=summary,
                    description=(
                        None
                        if period.end
                        else "Single time (no end time in the panel calendar)"
                    ),
                )
            )
        day += timedelta(days=1)
    return sorted(events, key=lambda event: event.start)


class SpcCalendarEntity(CoordinatorEntity[SpcFlexCCoordinator], CalendarEntity):
    """One SPC calendar, read-only."""

    _attr_has_entity_name = True
    _attr_translation_key = "calendar"
    # The schedule as the panel keeps it: in the entity, not the recorder.
    _unrecorded_attributes = frozenset(
        {"week_type_now", "week_types", "weeks", "exceptions", "last_read", "stale"}
    )

    def __init__(self, coordinator: SpcFlexCCoordinator, calendar_id: int) -> None:
        super().__init__(coordinator)
        self.calendar_id = calendar_id
        self._attr_unique_id = f"{coordinator.entry.entry_id}_calendar_{calendar_id}"
        self._attr_device_info = build_panel_device_info(coordinator)
        self._attr_translation_placeholders = {"calendar_id": str(calendar_id)}
        calendar = self._calendar()
        if calendar is not None and calendar.name:
            # The panel's own name; the translated "Calendar <id>" otherwise.
            self._attr_name = calendar.name

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The calendars are read again only while one of them is enabled.
        self.async_on_remove(
            self.coordinator.register_configuration_listener("calendars")
        )

    def _calendar(self) -> SpcCalendar | None:
        return self.coordinator.data.calendars.get(self.calendar_id)

    def _exceptions(self) -> list[SpcCalendarException]:
        return list(self.coordinator.data.calendar_exceptions.values())

    @property
    def available(self) -> bool:
        return super().available and self._calendar() is not None

    @property
    def event(self) -> CalendarEvent | None:
        calendar = self._calendar()
        if calendar is None:
            return None
        now = dt_util.now()
        events = calendar_events(
            calendar, now, now + timedelta(days=LOOKAHEAD_DAYS), self._exceptions()
        )
        return events[0] if events else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        calendar = self._calendar()
        if calendar is None:
            return {}
        return {
            **self.coordinator.configuration_freshness("calendars"),
            "calendar_id": self.calendar_id,
            "week_type_now": calendar.week_type_for(dt_util.now().date()),
            # Week type (1-3) of ISO weeks 1-53, as the panel keeps it.
            "week_types": calendar.week_types,
            # Week type -> day -> "HH:MM;HH:MM" periods (end "--:--" = none).
            "weeks": {
                str(week_type): {
                    day.lower(): format_periods(periods)
                    for day, periods in days.items()
                }
                for week_type, days in sorted(calendar.weeks.items())
            },
            "exceptions": [
                {
                    "name": exception.name,
                    "start": exception.start.isoformat(),
                    "end": exception.end.isoformat(),
                    "times": format_periods(exception.periods),
                }
                for exception in sorted(self._exceptions(), key=lambda e: e.start)
                if self.calendar_id in exception.calendars
            ],
        }

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        calendar = self._calendar()
        if calendar is None:
            return []
        return calendar_events(calendar, start_date, end_date, self._exceptions())


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one calendar entity per panel calendar, also ones read later.

    Only while the calendar option is on; with it off, calendar entities
    left from when it was on are removed and the panel is not asked.
    """
    coordinator: SpcFlexCCoordinator = entry.runtime_data
    if not coordinator.calendars_enabled:
        registry = er.async_get(hass)
        for registry_entry in er.async_entries_for_config_entry(
            registry, entry.entry_id
        ):
            if registry_entry.domain == "calendar":
                registry.async_remove(registry_entry.entity_id)
        return
    known: set[int] = set()

    @callback
    def add_calendars() -> None:
        new = sorted(set(coordinator.data.calendars) - known)
        known.update(new)
        if new:
            async_add_entities(
                SpcCalendarEntity(coordinator, calendar_id) for calendar_id in new
            )

    add_calendars()
    entry.async_on_unload(coordinator.async_add_listener(add_calendars))
