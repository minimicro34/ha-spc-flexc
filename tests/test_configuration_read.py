"""Read-only users, user profiles and calendars (CMD_GET_*_CONFIG)."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.const import EntityCategory

from custom_components.spc_flexc.calendar import (
    SpcCalendarEntity,
    calendar_events,
)
from custom_components.spc_flexc.calendar import (
    async_setup_entry as calendar_setup_entry,
)
from custom_components.spc_flexc.const import (
    CONFIGURATION_MAX_AGE,
    CONFIGURATION_PARTS,
    CONFIGURATION_RETRY_AFTER,
)
from custom_components.spc_flexc.coordinator import SpcFlexCCoordinator
from custom_components.spc_flexc.flexc.calendars import (
    CalendarPeriod,
    build_calendar_config_command,
    calendars_from_mask,
    parse_calendar_config,
    parse_periods,
    period_times,
)
from custom_components.spc_flexc.flexc.connection import (
    FlexCCommandError,
    FlexCCommandTimeout,
    FlexCConnectionError,
)
from custom_components.spc_flexc.flexc.flexml import FlexMLError, FlexMLReplyError
from custom_components.spc_flexc.flexc.profiles import (
    areas_from_mask,
    build_all_user_profiles_command,
    parse_user_profiles,
)
from custom_components.spc_flexc.flexc.users import (
    SpcUser,
    build_all_users_command,
    parse_users,
    spc_date,
)
from custom_components.spc_flexc.models import AreaState, SpcState
from custom_components.spc_flexc.sensor import SpcUserProfilesSensor, SpcUsersSensor

TZ = ZoneInfo("Europe/Stockholm")

# Shape of real SPC4300 (firmware 3.14.1) replies; names, PINs and card
# numbers are placeholders.
USERS_REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_USER_CONFIG RESULT="0" CMD_RESULT="OK">'
    '<USER_CONFIG USER_ID="1" GID="0" NAME="Installer" PIN="0BADF00D" '
    'CARD_NO="0" CARD_ATTRIB="00" USER_ATTRIB="00000000" START_DATE="0" '
    'END_DATE="0" LANGUAGE="0" USER_PROFILE_1="1" USER_PROFILE_2="0" '
    'USER_PROFILE_3="0" USER_PROFILE_4="0" USER_PROFILE_5="0" '
    'WEBPASS_DATA="DEADBEEFDEADBEEF" />'
    '<USER_CONFIG USER_ID="15" GID="0" NAME=" Guest " PIN="12345678" '
    'CARD_NO="000004D2" CARD_ATTRIB="02" USER_ATTRIB="00000000" START_DATE="9832" '
    'END_DATE="9855" LANGUAGE="3" USER_PROFILE_1="6" USER_PROFILE_2="7" '
    'USER_PROFILE_3="0" USER_PROFILE_4="x" USER_PROFILE_5="0" WEBPASS_DATA="" />'
    '<USER_CONFIG USER_ID="abc" NAME="Broken" />'
    "</REPLY_GET_USER_CONFIG></FLEXML_REPLY>"
)
PROFILES_REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_USER_PROFILE_CONFIG RESULT="0" '
    'CMD_RESULT="OK">'
    '<USER_PROFILE_CONFIG USER_PROFILE_ID="1" GID="0" NAME="Manager" '
    'AREAS="000000000000000F" USER_RIGHTS="FFFFFFFF" USER_RIGHTS2="00000000" '
    'CALENDAR="0" SITE_CODE="0" />'
    '<USER_PROFILE_CONFIG USER_PROFILE_ID="6" GID="0" NAME="Guests" '
    'AREAS="0000000000000002" USER_RIGHTS="00000001" USER_RIGHTS2="00000000" '
    'CALENDAR="2" SITE_CODE="0" DOOR3="2" DOOR1="0" />'
    "</REPLY_GET_USER_PROFILE_CONFIG></FLEXML_REPLY>"
)
WEEK_TYPES = "1" * 10 + "2" + "1" * 42
CALENDAR_REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_CALENDAR_CONFIG RESULT="0" CMD_RESULT="OK">'
    "<CALENDARS>"
    f'<CALENDAR ID="2" GID="0" NAME="Daytime" WEEK_TYPES="{WEEK_TYPES}" />'
    '<CALENDAR ID="3" GID="0" NAME="" WEEK_TYPES="" />'
    '<CALENDAR_WEEK CALENDAR="2" WEEK="1" SUN="06:00;23:00" MON="06:00;23:00" '
    'TUE="12:00;23:59 05:45;12:00" WED="" THU="" FRI="22:00;24:00" '
    'SAT="23:00;--:-- 25:00;26:00" />'
    '<CALENDAR_WEEK CALENDAR="2" WEEK="2" SUN="" MON="08:00;09:00" TUE="" WED="" '
    'THU="" FRI="" SAT="" />'
    '<CALENDAR_WEEK CALENDAR="9" WEEK="1" MON="08:00;09:00" />'
    '<CALENDAR_EXCEPT ID="1" GID="0" NAME="Holiday" START="291226" END="301226" '
    'TIMES="13:00;14:00" CALENDARS="0200000000000000" />'
    '<CALENDAR_EXCEPT ID="2" GID="0" NAME="Closed" START="311226" END="311226" '
    'TIMES="" CALENDARS="0200000000000000" />'
    '<CALENDAR_EXCEPT ID="3" GID="0" NAME="Bad" START="320126" END="010227" '
    'TIMES="" CALENDARS="0200000000000000" />'
    "</CALENDARS></REPLY_GET_CALENDAR_CONFIG></FLEXML_REPLY>"
)
REFUSED = '<FLEXML_REPLY VER="1.0"><REPLY_GET_USER_CONFIG RESULT="65" /></FLEXML_REPLY>'


# --- Parsing -----------------------------------------------------------------


def test_commands_ask_for_everything() -> None:
    assert '<CMD_GET_USER_CONFIG USER_ID="0" />' in build_all_users_command("u", "p")
    assert '<CMD_GET_USER_PROFILE_CONFIG USER_PROFILE_ID="0" />' in (
        build_all_user_profiles_command("u", "p")
    )
    assert "<CMD_GET_CALENDAR_CONFIG />" in build_calendar_config_command("u", "p")


def test_users_keep_no_secrets() -> None:
    users = parse_users(USERS_REPLY)
    assert users == {
        1: SpcUser(user_id=1, name="Installer", profiles=(1,), language=0),
        15: SpcUser(
            user_id=15,
            name="Guest",
            profiles=(6, 7),
            valid_from=date(2026, 12, 1),
            valid_until=date(2026, 12, 24),
            has_card=True,
            language=3,
        ),
    }
    text = repr(users)
    for secret in ("0BADF00D", "12345678", "4D2", "1234", "DEADBEEF"):
        assert secret not in text


def test_user_dates() -> None:
    assert spc_date("0") is None
    assert spc_date("") is None
    assert spc_date("x") is None
    assert spc_date("1") == date(2000, 1, 1)
    assert spc_date("99999999999") is None


def test_refused_users_raise_with_the_code() -> None:
    with pytest.raises(FlexMLReplyError) as err:
        parse_users(REFUSED)
    assert err.value.code == "65"
    with pytest.raises(FlexMLError):
        parse_users('<FLEXML_REPLY VER="1.0"></FLEXML_REPLY>')


def test_user_profiles() -> None:
    profiles = parse_user_profiles(PROFILES_REPLY)
    assert profiles[1].name == "Manager"
    assert profiles[1].areas == (1, 2, 3, 4)
    assert profiles[1].calendar == 0
    assert profiles[1].doors == ()
    assert profiles[6].areas == (2,)
    assert profiles[6].calendar == 2
    assert profiles[6].doors == (1, 3)
    assert areas_from_mask("zz") == ()
    assert areas_from_mask("8000000000000000") == (64,)


def test_calendars_and_exceptions() -> None:
    calendars, exceptions = parse_calendar_config(CALENDAR_REPLY)
    assert set(calendars) == {2, 3}
    daytime = calendars[2]
    assert daytime.name == "Daytime"
    assert daytime.weeks[1]["TUE"] == [
        CalendarPeriod("12:00", "23:59"),
        CalendarPeriod("05:45", "12:00"),
    ]
    # A single time is kept without an end; an impossible time is dropped.
    assert daytime.weeks[1]["SAT"] == [CalendarPeriod("23:00", None)]
    # ISO week 11 is week type 2.
    assert daytime.week_type_for(date(2026, 3, 9)) == 2
    assert daytime.periods_for(date(2026, 3, 9)) == [CalendarPeriod("08:00", "09:00")]
    assert calendars[3].week_type_for(date(2026, 3, 9)) is None
    assert calendars[3].periods_for(date(2026, 3, 9)) == []
    # The exception with an impossible date is dropped.
    assert set(exceptions) == {1, 2}
    assert exceptions[1].start == date(2026, 12, 29)
    assert exceptions[1].end == date(2026, 12, 30)
    assert exceptions[1].calendars == (2,)
    assert exceptions[2].periods == ()


def test_period_helpers() -> None:
    assert parse_periods("bad 07:00;08:00 7:00;08:00") == [
        CalendarPeriod("07:00", "08:00")
    ]
    assert calendars_from_mask("0D00000000000000") == (1, 3, 4)
    assert calendars_from_mask("0001") == (9,)
    assert calendars_from_mask("zz") == ()
    day = date(2026, 12, 18)
    start, end = period_times(day, CalendarPeriod("22:00", "24:00"), TZ)
    assert (start.hour, end.date(), end.hour) == (22, date(2026, 12, 19), 0)
    start, end = period_times(day, CalendarPeriod("09:00", None), TZ)
    assert end - start == timedelta(minutes=1)
    start, end = period_times(day, CalendarPeriod("09:00", "09:00"), TZ)
    assert end - start == timedelta(minutes=1)
    # An end before the start is the next day.
    start, end = period_times(day, CalendarPeriod("22:00", "06:00"), TZ)
    assert (start.hour, end.date(), end.hour) == (22, date(2026, 12, 19), 6)


def test_calendar_events_apply_exceptions() -> None:
    calendars, exceptions = parse_calendar_config(CALENDAR_REPLY)
    daytime = calendars[2]
    start = datetime(2026, 12, 28, tzinfo=TZ)  # Monday
    events = calendar_events(
        daytime, start, start + timedelta(days=4), list(exceptions.values())
    )
    assert [(e.start.isoformat(), e.end.isoformat(), e.summary) for e in events] == [
        ("2026-12-28T06:00:00+01:00", "2026-12-28T23:00:00+01:00", "Daytime"),
        ("2026-12-29T13:00:00+01:00", "2026-12-29T14:00:00+01:00", "Daytime: Holiday"),
        ("2026-12-30T13:00:00+01:00", "2026-12-30T14:00:00+01:00", "Daytime: Holiday"),
        # 31 December: the exception has no times, so no period.
    ]
    # A running period ending at 24:00 is included; one ended is not.
    late = datetime(2026, 12, 18, 23, 30, tzinfo=TZ)  # Friday
    events = calendar_events(daytime, late, late + timedelta(minutes=10), [])
    assert [(e.start.hour, e.end.day) for e in events] == [(22, 19)]
    midnight = datetime(2026, 12, 19, tzinfo=TZ)
    events = calendar_events(
        daytime, midnight, midnight + timedelta(hours=22, minutes=30), []
    )
    assert events == []
    # A single time is a one-minute event with a note.
    events = calendar_events(daytime, midnight, midnight + timedelta(days=1), [])
    assert [e.description is not None for e in events] == [True]


def test_unnamed_calendar_events_use_the_id() -> None:
    calendars, _ = parse_calendar_config(CALENDAR_REPLY)
    calendar = calendars[2]
    calendar.name = ""
    start = datetime(2026, 12, 28, tzinfo=TZ)
    events = calendar_events(calendar, start, start + timedelta(hours=12), [])
    assert events[0].summary == "Calendar 2"


# --- Coordinator ---------------------------------------------------------------


def _coordinator(
    stamp: tuple[str | None, str | None] = ("1", "1"),
    listeners: int = 1,
    profile_listeners: int = 1,
    calendar_listeners: int = 1,
) -> MagicMock:
    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator.state.panel.raw = {"TIME_USERS": stamp[0], "TIME_SYSCFG": stamp[1]}
    coordinator._configuration_listeners = {
        "users": listeners,
        "user_profiles": profile_listeners,
        "calendars": calendar_listeners,
    }
    coordinator._configuration_read_for = {}
    coordinator._configuration_read_at = {}
    coordinator._configuration_unsupported_generation = {}
    coordinator._configuration_retry = {}
    coordinator._configuration_read_time = {}
    coordinator._configuration_stale = set()
    coordinator._configuration_timeouts = {}
    coordinator._configuration_lost_count = {}
    coordinator.calendars_enabled = True
    coordinator.client.session_generation = 1
    coordinator.client.command_ready = True
    coordinator.client.async_get_users = AsyncMock(
        return_value=parse_users(USERS_REPLY)
    )
    coordinator.client.async_get_user_profiles = AsyncMock(
        return_value=parse_user_profiles(PROFILES_REPLY)
    )
    coordinator.client.async_get_calendars = AsyncMock(
        return_value=parse_calendar_config(CALENDAR_REPLY)
    )
    coordinator._configuration_stamp = lambda: SpcFlexCCoordinator._configuration_stamp(
        coordinator
    )
    coordinator._clear_configuration = lambda part: (
        SpcFlexCCoordinator._clear_configuration(coordinator, part)
    )
    coordinator._configuration_due = lambda part, stamp, now: (
        SpcFlexCCoordinator._configuration_due(coordinator, part, stamp, now)
    )
    coordinator._mark_configuration_stale = lambda part: (
        SpcFlexCCoordinator._mark_configuration_stale(coordinator, part)
    )
    coordinator.configuration_freshness = lambda part: (
        SpcFlexCCoordinator.configuration_freshness(coordinator, part)
    )
    coordinator._drop_users_without_sensor = lambda: (
        SpcFlexCCoordinator._drop_users_without_sensor(coordinator)
    )
    return coordinator


async def _read(coordinator) -> None:
    await SpcFlexCCoordinator._async_read_configuration_locked(coordinator)


def _awaits(coordinator) -> tuple[int, int, int]:
    client = coordinator.client
    return (
        client.async_get_users.await_count,
        client.async_get_user_profiles.await_count,
        client.async_get_calendars.await_count,
    )


@pytest.mark.asyncio
async def test_one_part_per_update_then_only_on_a_change() -> None:
    coordinator = _coordinator()
    await _read(coordinator)
    assert _awaits(coordinator) == (1, 0, 0)
    assert set(coordinator.state.users) == {1, 15}
    await _read(coordinator)
    assert _awaits(coordinator) == (1, 1, 0)
    assert set(coordinator.state.user_profiles) == {1, 6}
    await _read(coordinator)
    assert _awaits(coordinator) == (1, 1, 1)
    assert set(coordinator.state.calendars) == {2, 3}
    assert set(coordinator.state.calendar_exceptions) == {1, 2}
    assert SpcFlexCCoordinator.configuration_known(coordinator, "calendars")

    await _read(coordinator)
    assert _awaits(coordinator) == (1, 1, 1)

    # Either change time moving reads everything again, one part per update.
    coordinator.state.panel.raw["TIME_USERS"] = "2"
    for _ in range(4):
        await _read(coordinator)
    assert _awaits(coordinator) == (2, 2, 2)
    coordinator.state.panel.raw["TIME_SYSCFG"] = "2"
    for _ in range(4):
        await _read(coordinator)
    assert _awaits(coordinator) == (3, 3, 3)


@pytest.mark.asyncio
async def test_panel_without_change_times_is_read_once() -> None:
    coordinator = _coordinator(stamp=(None, None))
    for _ in range(5):
        await _read(coordinator)
    assert _awaits(coordinator) == (1, 1, 1)


@pytest.mark.asyncio
async def test_one_change_time_is_enough_to_read_again() -> None:
    coordinator = _coordinator(stamp=("1", None))
    for _ in range(4):
        await _read(coordinator)
    assert _awaits(coordinator) == (1, 1, 1)
    coordinator.state.panel.raw["TIME_USERS"] = "2"
    for _ in range(4):
        await _read(coordinator)
    assert _awaits(coordinator) == (2, 2, 2)


@pytest.mark.asyncio
async def test_users_only_while_the_sensor_is_enabled() -> None:
    coordinator = _coordinator(listeners=0)
    for _ in range(3):
        await _read(coordinator)
    assert _awaits(coordinator) == (0, 1, 1)
    assert coordinator.state.users == {}
    assert not SpcFlexCCoordinator.configuration_known(coordinator, "users")


@pytest.mark.asyncio
async def test_users_dropped_when_the_sensor_is_disabled_during_the_read() -> None:
    coordinator = _coordinator()

    async def disabled_while_reading():
        coordinator._configuration_listeners["users"] = 0
        return parse_users(USERS_REPLY)

    coordinator.client.async_get_users = disabled_while_reading
    await _read(coordinator)
    assert coordinator.state.users == {}
    assert "users" not in coordinator._configuration_read_for


def test_listeners_counted_and_back_off_kept() -> None:
    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator._configuration_listeners = dict.fromkeys(CONFIGURATION_PARTS, 0)
    coordinator._configuration_read_for = {"users": ("1", "1")}
    coordinator._configuration_retry = {"users": (5000.0, ("1", "1"))}
    coordinator._configuration_stale = {"users"}
    coordinator._configuration_read_time = {}
    first = SpcFlexCCoordinator.register_configuration_listener(coordinator, "users")
    # Added again (also on a rename): a back-off after failed reads holds.
    assert coordinator._configuration_stale == {"users"}
    assert "users" in coordinator._configuration_retry
    second = SpcFlexCCoordinator.register_configuration_listener(coordinator, "users")
    assert coordinator._configuration_listeners["users"] == 2
    coordinator.state.users = parse_users(USERS_REPLY)
    coordinator._configuration_read_for["users"] = ("1", "1")
    first()
    assert coordinator.state.users
    second()
    assert coordinator._configuration_listeners["users"] == 0
    # Kept until the next panel update (an entity is removed and added again
    # on a rename), and dropped there if no sensor shows them by then.
    assert coordinator.state.users

    # Profiles and calendars keep their values; they are only not read again.
    coordinator.state.user_profiles = parse_user_profiles(PROFILES_REPLY)
    coordinator._configuration_read_for["user_profiles"] = ("1", "1")
    SpcFlexCCoordinator.register_configuration_listener(coordinator, "user_profiles")()
    assert coordinator.state.user_profiles
    assert "user_profiles" in coordinator._configuration_read_for


@pytest.mark.asyncio
async def test_parts_without_an_enabled_entity() -> None:
    coordinator = _coordinator(listeners=0, profile_listeners=0, calendar_listeners=0)
    for _ in range(3):
        await _read(coordinator)
    # Calendars once, to find the calendar entities to add; nothing else.
    assert _awaits(coordinator) == (0, 0, 1)
    coordinator.state.panel.raw["TIME_SYSCFG"] = "2"
    for _ in range(3):
        await _read(coordinator)
    assert _awaits(coordinator) == (0, 0, 1)


@pytest.mark.asyncio
async def test_calendars_added_later_are_found_without_an_entity() -> None:
    coordinator = _coordinator(listeners=0, profile_listeners=0, calendar_listeners=0)
    coordinator.client.async_get_calendars = AsyncMock(return_value=({}, {}))
    await _read(coordinator)
    await _read(coordinator)
    assert coordinator.client.async_get_calendars.await_count == 1
    # A calendar is added on the panel: the change time moves.
    coordinator.client.async_get_calendars = AsyncMock(
        return_value=parse_calendar_config(CALENDAR_REPLY)
    )
    coordinator.state.panel.raw["TIME_SYSCFG"] = "2"
    await _read(coordinator)
    assert set(coordinator.state.calendars) == {2, 3}


@pytest.mark.asyncio
async def test_read_again_after_the_maximum_age(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(listeners=0, stamp=(None, None))
    for _ in range(3):
        await _read(coordinator)
    assert _awaits(coordinator) == (0, 1, 1)
    clock[0] += CONFIGURATION_MAX_AGE - 1
    await _read(coordinator)
    assert _awaits(coordinator) == (0, 1, 1)
    clock[0] += 1
    for _ in range(3):
        await _read(coordinator)
    assert _awaits(coordinator) == (0, 2, 2)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [FlexMLReplyError("refused", code="65"), FlexMLReplyError("refused", code="17")],
)
async def test_refused_part_is_cleared_and_skipped_for_the_session(error) -> None:
    coordinator = _coordinator(listeners=0)
    for _ in range(2):
        await _read(coordinator)
    coordinator.state.panel.raw["TIME_USERS"] = "2"
    coordinator.client.async_get_user_profiles = AsyncMock(side_effect=error)
    await _read(coordinator)
    assert coordinator.state.user_profiles == {}
    # The other parts are still read.
    await _read(coordinator)
    assert coordinator.client.async_get_calendars.await_count == 2
    assert set(coordinator.state.calendars) == {2, 3}

    coordinator.state.panel.raw["TIME_USERS"] = "3"
    for _ in range(2):
        await _read(coordinator)
    assert coordinator.client.async_get_user_profiles.await_count == 1

    # A new FlexC session tries again.
    coordinator.client.session_generation = 2
    await _read(coordinator)
    assert coordinator.client.async_get_user_profiles.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        FlexMLError("REPLY_GET_CALENDAR_CONFIG not found"),
        FlexMLReplyError("failed", code="102"),
        FlexCConnectionError("No valid FlexC command context"),
        FlexCCommandError("FlexC ERROR 0xFF"),
    ],
)
async def test_failed_read_keeps_the_values_and_waits(monkeypatch, error) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(listeners=0)
    for _ in range(2):
        await _read(coordinator)
    coordinator.state.panel.raw["TIME_SYSCFG"] = "2"
    coordinator.client.async_get_calendars = AsyncMock(side_effect=error)
    # Profiles first, then the calendars fail.
    for _ in range(2):
        await _read(coordinator)
    # Sent once: not retried within the update, also after a lost connection.
    asked = coordinator.client.async_get_calendars.await_count
    assert asked == 1
    assert set(coordinator.state.calendars) == {2, 3}
    assert "calendars" not in coordinator._configuration_unsupported_generation

    # Not asked again on every update.
    clock[0] += CONFIGURATION_RETRY_AFTER - 1
    await _read(coordinator)
    assert coordinator.client.async_get_calendars.await_count == asked
    clock[0] += 1
    coordinator.client.async_get_calendars = AsyncMock(
        return_value=parse_calendar_config(CALENDAR_REPLY)
    )
    await _read(coordinator)
    coordinator.client.async_get_calendars.assert_awaited_once()
    assert coordinator._configuration_read_for["calendars"] == ("1", "2")
    assert "calendars" not in coordinator._configuration_retry


@pytest.mark.asyncio
async def test_slow_replies_wait_longer_each_time_whatever_changes(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(profile_listeners=0, calendar_listeners=0)
    coordinator._configuration_read_for["calendars"] = ("1", "1")
    coordinator._configuration_read_at["calendars"] = clock[0]
    coordinator.client.async_get_users = AsyncMock(
        side_effect=FlexCCommandTimeout("timeout")
    )
    await _read(coordinator)
    # A first timeout, also on the very first read, waits like any failure.
    clock[0] += CONFIGURATION_RETRY_AFTER - 1
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 1
    clock[0] += 1
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 2
    # A second in a row (the reply is too slow, and a timeout also ends the
    # session): twice as long, and a configuration change does not shorten
    # it, so saves on the panel do not end the session again and again.
    coordinator.state.panel.raw["TIME_USERS"] = "2"
    clock[0] += 2 * CONFIGURATION_RETRY_AFTER - 1
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 2
    clock[0] += 1
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 3
    # Never longer than a day.
    for _ in range(8):
        clock[0] += CONFIGURATION_MAX_AGE
        await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 11
    # A successful read starts the count again.
    coordinator.client.async_get_users = AsyncMock(
        return_value=parse_users(USERS_REPLY)
    )
    clock[0] += CONFIGURATION_MAX_AGE
    await _read(coordinator)
    assert "users" not in coordinator._configuration_timeouts


# --- Entities ------------------------------------------------------------------


def _entity_coordinator() -> MagicMock:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "entry"
    coordinator.data = SpcState()
    coordinator.last_update_success = True
    coordinator.configuration_known = lambda part: part in known
    coordinator.configuration_freshness = lambda part: {
        "last_read": None,
        "stale": False,
    }
    known: set[str] = set()
    coordinator.known = known
    return coordinator


def test_users_sensor() -> None:
    coordinator = _entity_coordinator()
    sensor = SpcUsersSensor(coordinator)
    assert sensor.entity_registry_enabled_default is False
    assert sensor.entity_category is EntityCategory.DIAGNOSTIC
    assert "users" in sensor._unrecorded_attributes
    assert sensor.available is False

    coordinator.data.users = parse_users(USERS_REPLY)
    coordinator.known.add("users")
    assert sensor.available is True
    assert sensor.native_value == 2
    assert sensor.extra_state_attributes["users"][1] == {
        "user_id": 15,
        "name": "Guest",
        "profiles": [6, 7],
        "valid_from": "2026-12-01",
        "valid_until": "2026-12-24",
        "has_card": True,
        "language": 3,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("make", "part"),
    [
        (SpcUsersSensor, "users"),
        (SpcUserProfilesSensor, "user_profiles"),
        (lambda coordinator: SpcCalendarEntity(coordinator, 2), "calendars"),
    ],
)
async def test_entities_register_while_enabled(make, part) -> None:
    coordinator = _entity_coordinator()
    coordinator.data.panel.serial_number = "1"
    coordinator.entry.data = {"host": "192.0.2.10"}
    unregister = MagicMock()
    coordinator.register_configuration_listener = MagicMock(return_value=unregister)
    entity = make(coordinator)
    entity.hass = MagicMock()
    entity.async_on_remove = MagicMock()
    await entity.async_added_to_hass()
    coordinator.register_configuration_listener.assert_called_once_with(part)
    assert unregister in [call.args[0] for call in entity.async_on_remove.mock_calls]


def test_user_profiles_sensor() -> None:
    coordinator = _entity_coordinator()
    sensor = SpcUserProfilesSensor(coordinator)
    # Off by default: an upgrade sends no new reads until it is enabled.
    assert sensor.entity_registry_enabled_default is False
    assert sensor.available is False
    coordinator.data.user_profiles = parse_user_profiles(PROFILES_REPLY)
    coordinator.known.add("user_profiles")
    assert sensor.native_value == 2
    assert sensor.extra_state_attributes["profiles"] == [
        {
            "profile_id": 1,
            "name": "Manager",
            "areas": [1, 2, 3, 4],
            "calendar": None,
            "doors": [],
        },
        {
            "profile_id": 6,
            "name": "Guests",
            "areas": [2],
            "calendar": 2,
            "doors": [1, 3],
        },
    ]


@pytest.mark.asyncio
async def test_calendar_entities() -> None:
    coordinator = _entity_coordinator()
    coordinator.data.panel.serial_number = "1"
    coordinator.entry.data = {"host": "192.0.2.10"}
    coordinator.data.calendars, coordinator.data.calendar_exceptions = (
        parse_calendar_config(CALENDAR_REPLY)
    )
    named = SpcCalendarEntity(coordinator, 2)
    unnamed = SpcCalendarEntity(coordinator, 3)
    assert named.name == "Daytime"
    assert named.unique_id == "entry_calendar_2"
    assert unnamed.translation_key == "calendar"
    assert unnamed.translation_placeholders == {"calendar_id": "3"}
    assert named.available is True
    attributes = named.extra_state_attributes
    assert attributes["weeks"]["1"]["sat"] == "23:00;--:--"
    assert [e["name"] for e in attributes["exceptions"]] == ["Holiday", "Closed"]
    assert unnamed.extra_state_attributes["exceptions"] == []

    start = datetime(2026, 12, 28, tzinfo=TZ)
    events = await named.async_get_events(MagicMock(), start, start + timedelta(days=1))
    assert [e.summary for e in events] == ["Daytime"]

    del coordinator.data.calendars[2]
    assert named.available is False
    assert named.event is None
    assert named.extra_state_attributes == {}
    assert await named.async_get_events(MagicMock(), start, start) == []


@pytest.mark.asyncio
async def test_calendar_setup_adds_calendars_read_later() -> None:
    coordinator = _entity_coordinator()
    coordinator.data.panel.serial_number = "1"
    entry = MagicMock()
    entry.runtime_data = coordinator
    entry.data = {"host": "192.0.2.10"}
    coordinator.entry = entry
    listeners: list = []
    coordinator.async_add_listener.side_effect = lambda callback: (
        listeners.append(callback) or MagicMock()
    )
    batches: list[list] = []
    await calendar_setup_entry(
        MagicMock(), entry, lambda entities: batches.append(list(entities))
    )
    assert batches == []
    coordinator.data.calendars, _ = parse_calendar_config(CALENDAR_REPLY)
    listeners[0]()
    listeners[0]()
    assert [[e.calendar_id for e in batch] for batch in batches] == [[2, 3]]


@pytest.mark.asyncio
async def test_connection_reads_drop_the_raw_reply() -> None:
    from custom_components.spc_flexc.flexc.connection import FlexCClient

    client = MagicMock()
    client.command_username = "u"
    client.command_password = "p"
    client.async_send_flexml = AsyncMock(return_value=USERS_REPLY)
    users = await FlexCClient.async_get_users(client)
    assert set(users) == {1, 15}
    assert 'USER_ID="0"' in client.async_send_flexml.await_args.args[0]
    client.async_send_flexml = AsyncMock(return_value=PROFILES_REPLY)
    assert set(await FlexCClient.async_get_user_profiles(client)) == {1, 6}
    client.async_send_flexml = AsyncMock(return_value=CALENDAR_REPLY)
    calendars, exceptions = await FlexCClient.async_get_calendars(client)
    assert (set(calendars), set(exceptions)) == ({2, 3}, {1, 2})


def test_reply_without_flexml_reply_logs_no_content(caplog) -> None:
    import logging

    from custom_components.spc_flexc.flexc.connection import (
        FlexCClient,
        FlexCProtocolError,
    )

    secret = b'<USER_CONFIG USER_ID="1" PIN="0BADF00D" CARD_NO="000004D2" />'
    with caplog.at_level(logging.DEBUG), pytest.raises(FlexCProtocolError):
        FlexCClient._decode_application(secret + b"\x00")
    assert "0BADF00D" not in caplog.text
    assert secret.hex(" ")[:20] not in caplog.text


# --- Daylight saving time --------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "times", "start", "end"),
    [
        # Clocks forward on 29 March 2026: 02:00-03:00 never happens.
        (date(2026, 3, 29), ("01:30", "02:30"), "00:30", "01:00"),
        (date(2026, 3, 29), ("02:30", "03:30"), "01:00", "01:30"),
        (date(2026, 3, 29), ("02:15", "02:45"), "01:00", "01:01"),
        (date(2026, 3, 29), ("02:30", "03:00"), "01:00", "01:01"),
        (date(2026, 3, 29), ("01:00", "04:00"), "00:00", "02:00"),
        # Clocks back on 25 October 2026: 02:00-03:00 happens twice.
        (date(2026, 10, 25), ("02:30", "03:00"), "00:30", "02:00"),
        (date(2026, 10, 25), ("01:00", "04:00"), "23:00", "03:00"),
        # Overnight across the change.
        (date(2026, 3, 28), ("22:00", "06:00"), "21:00", "04:00"),
        (date(2026, 10, 24), ("22:00", "06:00"), "20:00", "05:00"),
    ],
)
def test_periods_across_daylight_saving_changes(day, times, start, end) -> None:
    period_start, period_end = period_times(day, CalendarPeriod(*times), TZ)
    assert period_start.astimezone(UTC).strftime("%H:%M") == start
    assert period_end.astimezone(UTC).strftime("%H:%M") == end
    assert period_end.astimezone(UTC) > period_start.astimezone(UTC)


def test_calendar_events_never_end_before_they_start_in_any_week_of_the_year() -> None:
    calendars, _ = parse_calendar_config(CALENDAR_REPLY)
    calendar = calendars[2]
    for week_type in calendar.weeks:
        for day in calendar.weeks[week_type]:
            calendar.weeks[week_type][day] = [
                CalendarPeriod("01:30", "02:30"),
                CalendarPeriod("02:15", "02:45"),
                CalendarPeriod("02:30", "03:00"),
                CalendarPeriod("23:00", "02:30"),
            ]
    start = datetime(2026, 1, 1, tzinfo=TZ)
    events = calendar_events(calendar, start, start + timedelta(days=365), [])
    assert events
    for event in events:
        assert event.end.astimezone(UTC) > event.start.astimezone(UTC)


# --- Failed refresh: last values kept and marked stale --------------------------


@pytest.mark.asyncio
async def test_failed_refresh_is_marked_stale_not_empty(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(listeners=0, profile_listeners=0)
    await _read(coordinator)
    fresh = coordinator.configuration_freshness("calendars")
    assert fresh["stale"] is False
    assert fresh["last_read"] is not None

    coordinator.state.panel.raw["TIME_SYSCFG"] = "2"
    coordinator.client.async_get_calendars = AsyncMock(
        side_effect=FlexCConnectionError("lost")
    )
    await _read(coordinator)
    # The schedule read before is kept, not replaced by an empty one, and the
    # entities can tell it was not refreshed.
    assert set(coordinator.state.calendars) == {2, 3}
    assert coordinator.state.calendar_exceptions
    assert coordinator.configuration_freshness("calendars") == {
        "last_read": fresh["last_read"],
        "stale": True,
    }

    clock[0] += CONFIGURATION_RETRY_AFTER
    coordinator.client.async_get_calendars = AsyncMock(
        return_value=parse_calendar_config(CALENDAR_REPLY)
    )
    await _read(coordinator)
    assert coordinator.configuration_freshness("calendars")["stale"] is False


@pytest.mark.asyncio
async def test_failed_first_read_is_unknown_not_stale() -> None:
    coordinator = _coordinator(listeners=0, calendar_listeners=0)
    coordinator.client.async_get_user_profiles = AsyncMock(
        side_effect=FlexMLError("unreadable")
    )
    await _read(coordinator)
    assert coordinator._configuration_due("user_profiles", ("1", "1"), 0) is False
    assert "user_profiles" not in coordinator._configuration_read_for
    assert coordinator.configuration_freshness("user_profiles") == {
        "last_read": None,
        "stale": False,
    }


@pytest.mark.asyncio
async def test_refused_part_is_not_stale_but_cleared() -> None:
    coordinator = _coordinator(listeners=0, calendar_listeners=0)
    await _read(coordinator)
    coordinator.state.panel.raw["TIME_USERS"] = "2"
    coordinator.client.async_get_user_profiles = AsyncMock(
        side_effect=FlexMLReplyError("refused", code="65")
    )
    await _read(coordinator)
    assert coordinator.state.user_profiles == {}
    assert coordinator.configuration_freshness("user_profiles") == {
        "last_read": None,
        "stale": False,
    }


@pytest.mark.asyncio
async def test_successive_changes_are_each_read() -> None:
    coordinator = _coordinator(listeners=0, profile_listeners=0)
    await _read(coordinator)
    for stamp in ("2", "3", "4"):
        coordinator.state.panel.raw["TIME_SYSCFG"] = stamp
        await _read(coordinator)
        await _read(coordinator)
    assert coordinator.client.async_get_calendars.await_count == 4
    assert coordinator._configuration_read_for["calendars"] == ("1", "4")


# --- Calendar option --------------------------------------------------------------


@pytest.mark.asyncio
async def test_calendars_are_not_read_while_the_option_is_off() -> None:
    coordinator = _coordinator(listeners=0, profile_listeners=0)
    coordinator.calendars_enabled = False
    for _ in range(3):
        await _read(coordinator)
    assert _awaits(coordinator) == (0, 0, 0)
    assert coordinator.state.calendars == {}


@pytest.mark.asyncio
async def test_calendar_setup_with_the_option_off_adds_nothing() -> None:
    coordinator = _entity_coordinator()
    coordinator.calendars_enabled = False
    coordinator.data.calendars, _ = parse_calendar_config(CALENDAR_REPLY)
    entry = MagicMock()
    entry.runtime_data = coordinator
    added: list = []
    await calendar_setup_entry(MagicMock(), entry, added.extend)
    assert added == []
    coordinator.async_add_listener.assert_not_called()


def test_calendar_platform_set_up_only_with_the_option_on() -> None:
    """Off: Home Assistant's calendar component (and its sidebar panel) is
    not loaded because of this integration."""
    from homeassistant.const import Platform

    from custom_components.spc_flexc import _platforms

    assert Platform.CALENDAR not in _platforms(MagicMock(calendars_enabled=False))
    assert Platform.CALENDAR in _platforms(MagicMock(calendars_enabled=True))
    assert Platform.SENSOR in _platforms(MagicMock(calendars_enabled=False))


def test_configuration_attributes_stay_out_of_the_recorder() -> None:
    assert {"week_types", "weeks", "exceptions"} <= (
        SpcCalendarEntity._unrecorded_attributes
    )
    assert "profiles" in SpcUserProfilesSensor._unrecorded_attributes
    assert "users" in SpcUsersSensor._unrecorded_attributes


# --- Contention with polling and alarm commands -------------------------------------


@pytest.mark.asyncio
async def test_alarm_command_waits_for_at_most_one_configuration_reply() -> None:
    """A slow configuration reply holds the shared lock for one command only."""
    lock = asyncio.Lock()
    release = asyncio.Event()
    order: list[str] = []
    coordinator = _coordinator(listeners=0)

    async def slow_profiles():
        order.append("profiles sent")
        await release.wait()
        order.append("profiles answered")
        return parse_user_profiles(PROFILES_REPLY)

    coordinator.client.async_get_user_profiles = slow_profiles

    async def panel_update() -> None:
        async with lock:
            order.append("poll")
            await _read(coordinator)

    async def alarm_command() -> None:
        async with lock:
            order.append("alarm command")

    update = asyncio.create_task(panel_update())
    await asyncio.sleep(0)
    command = asyncio.create_task(alarm_command())
    await asyncio.sleep(0)
    assert not command.done()
    release.set()
    await asyncio.gather(update, command)
    # One part per update: the calendars wait for the next update, so the
    # alarm command follows the profile reply directly.
    assert order == ["poll", "profiles sent", "profiles answered", "alarm command"]
    assert coordinator.client.async_get_calendars.await_count == 0


@pytest.mark.asyncio
async def test_polling_resumes_after_configuration_timeouts(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    lock = asyncio.Lock()
    coordinator = _coordinator(listeners=0, profile_listeners=0)
    coordinator.client.async_get_calendars = AsyncMock(
        side_effect=FlexCCommandTimeout("timeout")
    )
    polls: list[int] = []

    async def panel_update(number: int) -> None:
        async with lock:
            polls.append(number)
            await _read(coordinator)

    for number in range(40):
        await panel_update(number)
        clock[0] += 60
    # Every update ran; the timed-out read was sent twice in 40 minutes (the
    # second after 15 minutes), not on every update.
    assert polls == list(range(40))
    assert coordinator.client.async_get_calendars.await_count == 2
    assert not lock.locked()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "between",
    [
        FlexCConnectionError("lost"),
        FlexMLError("unreadable"),
        FlexCCommandError("0xFF"),
    ],
)
async def test_only_a_reply_resets_the_timeout_count(monkeypatch, between) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(profile_listeners=0, calendar_listeners=0)
    coordinator._configuration_read_for["calendars"] = ("1", "1")
    coordinator._configuration_read_at["calendars"] = clock[0]
    timeout = FlexCCommandTimeout("timeout")
    coordinator.client.async_get_users = AsyncMock(
        side_effect=[timeout, between, timeout, parse_users(USERS_REPLY)]
    )
    for _ in range(3):
        await _read(coordinator)
        clock[0] += CONFIGURATION_RETRY_AFTER
    # The failure in between said nothing about the reply's speed: the
    # second timeout counts as the second, so 30 minutes, not 15.
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 3
    clock[0] += CONFIGURATION_RETRY_AFTER
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 4
    assert set(coordinator.state.users) == {1, 15}


def test_adding_the_users_sensor_again_keeps_the_back_off() -> None:
    # Home Assistant adds an entity again also on a rename.
    coordinator = _coordinator()
    coordinator._configuration_timeouts = {"users": 2}
    coordinator._configuration_retry = {"users": (9999.0, None)}
    SpcFlexCCoordinator.register_configuration_listener(coordinator, "users")
    assert coordinator._configuration_timeouts == {"users": 2}
    assert "users" in coordinator._configuration_retry


@pytest.mark.asyncio
async def test_nothing_sent_unless_a_command_can_go_out_at_once() -> None:
    coordinator = _coordinator()
    coordinator.client.command_ready = False
    await _read(coordinator)
    assert _awaits(coordinator) == (0, 0, 0)
    # Not counted as a failure: read as soon as the panel is ready.
    assert coordinator._configuration_retry == {}
    coordinator.client.command_ready = True
    await _read(coordinator)
    assert _awaits(coordinator) == (1, 0, 0)


@pytest.mark.asyncio
async def test_lost_connection_waits_longer_each_time_also_in_a_new_session(
    monkeypatch,
) -> None:
    """No quick retry after a lost connection: a read that makes the panel
    drop the connection must not do it again on every reconnect."""
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(profile_listeners=0, calendar_listeners=0)
    coordinator._configuration_read_for["calendars"] = ("1", "1")
    coordinator._configuration_read_at["calendars"] = clock[0]
    coordinator.client.async_get_users = AsyncMock(
        side_effect=[
            FlexCConnectionError("lost"),
            FlexCConnectionError("lost"),
            parse_users(USERS_REPLY),
        ]
    )
    await _read(coordinator)
    # A new session does not read again at once.
    coordinator.client.session_generation = 2
    clock[0] += 60
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 1
    clock[0] += CONFIGURATION_RETRY_AFTER
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 2
    # The second loss in a row waits twice as long.
    clock[0] += CONFIGURATION_RETRY_AFTER + 1
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 2
    clock[0] += CONFIGURATION_RETRY_AFTER
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 3
    assert set(coordinator.state.users) == {1, 15}
    assert "users" not in coordinator._configuration_lost_count


@pytest.mark.asyncio
async def test_unreadable_reply_waits_the_fixed_time(monkeypatch) -> None:
    """A reply without FLEXML_REPLY is not a lost connection: no doubling."""
    from custom_components.spc_flexc.flexc.connection import FlexCProtocolError

    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(profile_listeners=0, calendar_listeners=0)
    coordinator._configuration_read_for["calendars"] = ("1", "1")
    coordinator._configuration_read_at["calendars"] = clock[0]
    coordinator.client.async_get_users = AsyncMock(
        side_effect=FlexCProtocolError("no FLEXML_REPLY")
    )
    for count in (1, 2, 3):
        await _read(coordinator)
        assert coordinator.client.async_get_users.await_count == count
        clock[0] += CONFIGURATION_RETRY_AFTER
    assert "users" not in coordinator._configuration_lost_count


def _updating_coordinator(**kwargs):
    """A coordinator running the real update and configuration read."""
    coordinator = _coordinator(**kwargs)
    coordinator.hass.config.time_zone = "Europe/Paris"
    coordinator._client_operation_lock = asyncio.Lock()
    for name in ("ats", "zone", "door", "xbus"):
        setattr(coordinator, f"_{name}_discovery_complete", False)
    coordinator._detected_ats_ids = set()
    coordinator._detected_zone_ids = set()
    coordinator._detected_door_ids = set()
    coordinator._detected_xbus_serials = set()
    coordinator._area_discovery_complete = True
    coordinator._detected_area_ids = {1}
    coordinator._discovery_requested = False
    coordinator._pending_zone_restores = set()
    coordinator._last_area_diagnostic_log = 0.0
    coordinator.state.areas = {1: AreaState(area_id=1, name="Home", mode=0)}
    coordinator.client.async_ensure_connected = AsyncMock()
    coordinator.client.async_get_panel_summary = AsyncMock(return_value={})
    coordinator.client.async_get_alert_status = AsyncMock(return_value=[])
    coordinator.client.async_get_area_status = AsyncMock(
        return_value=[{"AREA_ID": "1", "AREA_NAME": "Home", "MODE": "0"}]
    )
    coordinator._async_read_system_alerts_locked = AsyncMock(return_value=True)
    coordinator._async_read_ethernet_counters_locked = AsyncMock(return_value=True)
    coordinator._async_keep_clock_in_sync_locked = AsyncMock(return_value=True)
    coordinator._async_read_configuration_locked = lambda: (
        SpcFlexCCoordinator._async_read_configuration_locked(coordinator)
    )
    return coordinator


async def _update(coordinator) -> None:
    await SpcFlexCCoordinator._async_update_data(coordinator)


@pytest.mark.asyncio
async def test_real_update_and_alarm_command_share_the_lock() -> None:
    """The panel update and an alarm command, both real: the command waits
    for the one configuration reply in flight, then goes before the next
    update."""
    from custom_components.spc_flexc.alarm_control_panel import (
        SpcAreaAlarmControlPanel,
    )

    coordinator = _updating_coordinator(listeners=0)
    release = asyncio.Event()
    order: list[str] = []

    async def slow_profiles():
        order.append("profiles sent")
        await release.wait()
        order.append("profiles answered")
        return parse_user_profiles(PROFILES_REPLY)

    coordinator.client.async_get_user_profiles = slow_profiles
    coordinator.entry.data = {"command_username": "u", "command_password": "p"}
    coordinator.async_request_refresh = AsyncMock()
    entity = SpcAreaAlarmControlPanel(coordinator, 1)

    async def sent(command: str) -> str:
        order.append("alarm command")
        if "AREA_CHANGE_MODE_STATUS" in command:
            return (
                '<FLEXML_REPLY VER="1.0"><REPLY_GET_AREA_CHANGE_MODE_STATUS '
                'RESULT="0" CMD_RESULT="OK"><AREA_CHANGE_MODE_STATUS AREA_ID="1" '
                'REASON_0="0" /></REPLY_GET_AREA_CHANGE_MODE_STATUS></FLEXML_REPLY>'
            )
        return (
            '<FLEXML_REPLY VER="1.0"><REPLY_AREA_CHANGE_MODE RESULT="0" '
            'CMD_RESULT="OK" /></FLEXML_REPLY>'
        )

    coordinator.client.async_send_flexml = AsyncMock(side_effect=sent)
    update = asyncio.create_task(_update(coordinator))
    while "profiles sent" not in order:
        await asyncio.sleep(0)
    arm = asyncio.create_task(entity.async_alarm_arm_away())
    for _ in range(5):
        await asyncio.sleep(0)
    assert "alarm command" not in order  # waits for the reply in flight
    release.set()
    await asyncio.gather(update, arm)
    assert order[:3] == ["profiles sent", "profiles answered", "alarm command"]
    # One part per update: the calendars were not read in the same hold.
    assert coordinator.client.async_get_calendars.await_count == 0


@pytest.mark.asyncio
async def test_real_update_polls_on_after_a_configuration_timeout(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _updating_coordinator(listeners=0, profile_listeners=0)
    coordinator.client.async_get_calendars = AsyncMock(
        side_effect=FlexCCommandTimeout("timeout")
    )
    for _ in range(5):
        await _update(coordinator)  # never raises
        clock[0] += 60
    # The areas were polled on every update; the timed-out read once.
    assert coordinator.client.async_get_area_status.await_count == 5
    assert coordinator.client.async_get_calendars.await_count == 1


@pytest.mark.asyncio
async def test_users_dropped_at_the_next_update_without_a_sensor() -> None:
    coordinator = _coordinator(listeners=0, profile_listeners=0, calendar_listeners=0)
    coordinator.state.users = parse_users(USERS_REPLY)
    coordinator._configuration_read_for["users"] = ("1", "1")
    coordinator._configuration_stale.add("users")
    await _read(coordinator)
    assert coordinator.state.users == {}
    assert "users" not in coordinator._configuration_read_for
    assert "users" not in coordinator._configuration_stale


@pytest.mark.asyncio
async def test_users_kept_when_the_sensor_is_added_again_in_time() -> None:
    coordinator = _coordinator(listeners=1, profile_listeners=0, calendar_listeners=0)
    coordinator.state.users = parse_users(USERS_REPLY)
    coordinator._configuration_read_for["users"] = ("1", "1")
    coordinator._configuration_read_at["users"] = 0.0
    coordinator._configuration_retry["users"] = (float("inf"), None)
    await _read(coordinator)
    assert set(coordinator.state.users) == {1, 15}


@pytest.mark.asyncio
async def test_session_changed_after_the_whole_deadline_counts_as_a_timeout() -> None:
    from custom_components.spc_flexc.flexc.connection import COMMAND_TIMEOUT

    coordinator = _coordinator(profile_listeners=0, calendar_listeners=0)
    coordinator._configuration_read_for["calendars"] = ("1", "1")
    coordinator._configuration_read_at["calendars"] = 0.0
    loop = asyncio.get_running_loop()
    real_time = loop.time
    started = real_time()

    async def slow_then_session_changed():
        loop.time = lambda: started + COMMAND_TIMEOUT
        raise FlexCConnectionError("FlexC session changed while waiting")

    coordinator.client.async_get_users = slow_then_session_changed
    try:
        await _read(coordinator)
    finally:
        loop.time = real_time
    assert coordinator._configuration_timeouts == {"users": 1}


@pytest.mark.asyncio
async def test_users_forgotten_while_the_panel_cannot_be_reached() -> None:
    from homeassistant.helpers.update_coordinator import UpdateFailed

    coordinator = _updating_coordinator(listeners=0)
    coordinator.state.users = parse_users(USERS_REPLY)
    coordinator._configuration_read_for["users"] = ("1", "1")
    coordinator.client.async_ensure_connected = AsyncMock(
        side_effect=FlexCConnectionError("did not connect within 30s")
    )
    with pytest.raises(UpdateFailed):
        await _update(coordinator)
    assert coordinator.state.users == {}


@pytest.mark.asyncio
async def test_lost_count_starts_again_after_another_failure(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(
        "custom_components.spc_flexc.coordinator.time.monotonic", lambda: clock[0]
    )
    coordinator = _coordinator(profile_listeners=0, calendar_listeners=0)
    coordinator._configuration_read_for["calendars"] = ("1", "1")
    coordinator._configuration_read_at["calendars"] = clock[0]
    coordinator.client.async_get_users = AsyncMock(
        side_effect=[
            FlexCConnectionError("lost"),
            FlexMLError("unreadable"),
            FlexCConnectionError("lost"),
            parse_users(USERS_REPLY),
        ]
    )
    await _read(coordinator)  # lost: waits 15 minutes
    clock[0] += CONFIGURATION_RETRY_AFTER
    await _read(coordinator)  # unreadable (not a loss): the count starts again
    clock[0] += CONFIGURATION_RETRY_AFTER
    await _read(coordinator)  # lost, but not in a row: 15 minutes, not 30
    clock[0] += CONFIGURATION_RETRY_AFTER
    await _read(coordinator)
    assert coordinator.client.async_get_users.await_count == 4
