"""Panel clock: offset sensor, CMD_SET_CLOCK and the set_clock service."""

from datetime import datetime
from functools import partial
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import HomeAssistantError, Unauthorized

from custom_components.spc_flexc.coordinator import (
    ClockNotConfirmed,
    SpcFlexCCoordinator,
    _clock_offset,
    _panel_state_from_summary,
)
from custom_components.spc_flexc.flexc.connection import (
    FlexCCommandTimeout,
    FlexCConnectionError,
)
from custom_components.spc_flexc.flexc.flexml import (
    FlexMLError,
    FlexMLReplyError,
    build_set_clock_command,
    parse_set_clock,
)
from custom_components.spc_flexc.models import SpcState
from custom_components.spc_flexc.services import (
    SET_CLOCK_SCHEMA,
    _async_set_clock,
    async_setup_services,
)

STOCKHOLM = ZoneInfo("Europe/Stockholm")
OK = (
    '<FLEXML_REPLY VER="1.0"><REPLY_SET_CLOCK RESULT="0" CMD_RESULT="OK" />'
    "</FLEXML_REPLY>"
)
NOT_PERMITTED = (
    '<FLEXML_REPLY VER="1.0"><REPLY_SET_CLOCK RESULT="65" CMD_RESULT="ERROR" />'
    "</FLEXML_REPLY>"
)


def test_set_clock_command_sends_local_wall_clock_time() -> None:
    command = build_set_clock_command(
        datetime(2026, 3, 29, 3, 0, 5, tzinfo=STOCKHOLM), "user", "secret"
    )
    assert '<CMD_SET_CLOCK TIME="03000529032026" />' in command


def test_set_clock_reply() -> None:
    parse_set_clock(OK)
    with pytest.raises(FlexMLReplyError) as err:
        parse_set_clock(NOT_PERMITTED)
    assert err.value.code == "65"
    with pytest.raises(FlexMLError):
        parse_set_clock('<FLEXML_REPLY VER="1.0"></FLEXML_REPLY>')


def test_clock_offset_is_panel_minus_local_time() -> None:
    now = datetime(2026, 12, 11, 12, 0, 0, tzinfo=STOCKHOLM)
    assert _clock_offset("11595511122026", now) == -5
    assert _clock_offset("12000711122026", now) == 7
    assert _clock_offset(None, now) is None
    assert _clock_offset("garbage", now) is None
    assert _clock_offset("12000011122026", None) is None


def test_clock_offset_has_no_false_hour_around_dst() -> None:
    """In the repeated hour of the autumn change both clocks show the same time."""
    second_pass = datetime(2026, 10, 25, 2, 30, 0, tzinfo=STOCKHOLM, fold=1)
    assert _clock_offset("02300025102026", second_pass) == 0
    # Panel still on summer time after the change: one hour ahead.
    after = datetime(2026, 10, 25, 4, 0, 0, tzinfo=STOCKHOLM)
    assert _clock_offset("05000025102026", after) == 3600


def test_summary_maps_clock_offset() -> None:
    now = datetime(2026, 12, 11, 12, 0, 0, tzinfo=STOCKHOLM)
    panel = _panel_state_from_summary({"SPC_TIME": "11595811122026"}, now)
    assert panel.clock_offset == -2
    assert (
        _panel_state_from_summary({"SPC_TIME": "11595811122026"}).clock_offset is None
    )


def _coordinator(send=None, summary=None) -> MagicMock:
    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator._client_operation_lock = __import__("asyncio").Lock()
    coordinator.client.async_ensure_connected = AsyncMock()
    inner = AsyncMock(return_value=OK) if send is None else send
    coordinator.sent = []

    async def send_flexml(command):
        # Build the command when it goes out, as the FlexC client does.
        coordinator.sent.append(command() if callable(command) else command)
        return await inner(command)

    coordinator.client.async_send_flexml = AsyncMock(side_effect=send_flexml)
    coordinator._set_clock_command = partial(
        SpcFlexCCoordinator._set_clock_command, coordinator
    )
    coordinator.client.async_recover_session = AsyncMock()
    coordinator.client.command_username = "user"
    coordinator.client.command_password = "secret"
    coordinator.client.async_get_panel_summary = (
        AsyncMock(return_value={"SPC_TIME": "12000111122026"})
        if summary is None
        else summary
    )
    return coordinator


NOW = datetime(2026, 12, 11, 12, 0, 0, tzinfo=STOCKHOLM)


async def _set(coordinator):
    with patch("custom_components.spc_flexc.coordinator.dt_util.now", return_value=NOW):
        return await SpcFlexCCoordinator.async_set_panel_clock(coordinator)


@pytest.mark.asyncio
async def test_set_clock_sends_once_and_reads_the_clock_back() -> None:
    coordinator = _coordinator()
    assert await _set(coordinator) == 1
    coordinator.client.async_send_flexml.assert_awaited_once()
    assert "12000011122026" in coordinator.sent[-1]
    coordinator.client.async_get_panel_summary.assert_awaited_once()
    assert coordinator.state.panel.clock_offset == 1
    coordinator.async_update_listeners.assert_called_once()


@pytest.mark.asyncio
async def test_set_clock_refused_is_not_repeated() -> None:
    coordinator = _coordinator(send=AsyncMock(return_value=NOT_PERMITTED))
    with pytest.raises(FlexMLReplyError):
        await _set(coordinator)
    coordinator.client.async_send_flexml.assert_awaited_once()
    coordinator.client.async_get_panel_summary.assert_not_awaited()


@pytest.mark.asyncio
async def test_set_clock_timeout_reads_back_and_does_not_repeat() -> None:
    coordinator = _coordinator(send=AsyncMock(side_effect=FlexCCommandTimeout("slow")))
    with pytest.raises(ClockNotConfirmed) as err:
        await _set(coordinator)
    assert err.value.offset == 1
    coordinator.client.async_send_flexml.assert_awaited_once()
    coordinator.client.async_recover_session.assert_awaited_once()
    coordinator.client.async_get_panel_summary.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_clock_accepted_but_read_back_failed() -> None:
    summary = AsyncMock(side_effect=FlexCConnectionError("gone"))
    coordinator = _coordinator(summary=summary)
    assert await _set(coordinator) is None
    coordinator.client.async_send_flexml.assert_awaited_once()

    coordinator = _coordinator(
        send=AsyncMock(side_effect=FlexCCommandTimeout("slow")),
        summary=AsyncMock(side_effect=FlexCConnectionError("gone")),
    )
    with pytest.raises(ClockNotConfirmed) as err:
        await _set(coordinator)
    assert err.value.offset is None


def _hass(coordinator) -> MagicMock:
    from homeassistant.config_entries import ConfigEntryState

    entry = MagicMock()
    entry.entry_id = "abc"
    entry.state = ConfigEntryState.LOADED
    entry.runtime_data = coordinator
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = [entry]
    return hass


def _call() -> MagicMock:
    call = MagicMock()
    call.data = SET_CLOCK_SCHEMA({})
    return call


@pytest.mark.asyncio
async def test_set_clock_service_returns_offset_and_explains_failures() -> None:
    coordinator = MagicMock()
    coordinator.async_set_panel_clock = AsyncMock(return_value=0)
    assert await _async_set_clock(_hass(coordinator), _call()) == {"clock_offset": 0}

    for error, key in (
        (FlexMLReplyError("refused", code="65"), "set_clock_not_permitted"),
        (FlexMLReplyError("refused", code="12"), "set_clock_failed"),
        (ClockNotConfirmed(4), "set_clock_not_confirmed"),
        (ClockNotConfirmed(None), "set_clock_not_read_back"),
        (FlexCConnectionError("gone"), "set_clock_failed"),
    ):
        coordinator.async_set_panel_clock = AsyncMock(side_effect=error)
        with pytest.raises(HomeAssistantError) as err:
            await _async_set_clock(_hass(coordinator), _call())
        assert err.value.translation_key == key


@pytest.mark.asyncio
async def test_set_clock_is_for_administrators_only() -> None:
    hass = MagicMock()
    hass.services.has_service.return_value = False
    async_setup_services(hass)
    handler = next(
        call.args[2]
        for call in hass.services.async_register.call_args_list
        if call.args[1] == "set_clock"
    )
    user = MagicMock()
    user.is_admin = False
    hass.auth.async_get_user = AsyncMock(return_value=user)
    call = _call()
    call.context.user_id = "user"
    with pytest.raises(Unauthorized):
        await handler(call)


@pytest.mark.asyncio
async def test_empty_read_back_keeps_the_panel_state() -> None:
    coordinator = _coordinator(summary=AsyncMock(return_value={}))
    coordinator.state.panel.battery_voltage = 13.7
    assert await _set(coordinator) is None
    assert coordinator.state.panel.battery_voltage == 13.7


def _auto(offset, options=None, send=None) -> MagicMock:
    coordinator = _coordinator(send=send)
    coordinator.entry.options = (
        {"keep_clock_in_sync": True} if options is None else options
    )
    coordinator._clock_synced_at = None
    coordinator._clock_sync_refused = False
    coordinator.state.panel.clock_offset = offset
    return coordinator


async def _keep(coordinator, monotonic=1000.0):
    with (
        patch("custom_components.spc_flexc.coordinator.dt_util.now", return_value=NOW),
        patch(
            "custom_components.spc_flexc.coordinator.time.monotonic",
            return_value=monotonic,
        ),
    ):
        await SpcFlexCCoordinator._async_keep_clock_in_sync_locked(coordinator)


@pytest.mark.asyncio
async def test_clock_is_set_automatically_above_the_limit() -> None:
    coordinator = _auto(-4)
    await _keep(coordinator)
    coordinator.client.async_send_flexml.assert_awaited_once()
    assert "12000011122026" in coordinator.sent[-1]
    # The next update reads the real clock; nothing assumed meanwhile.
    assert coordinator.state.panel.clock_offset == -4


@pytest.mark.asyncio
@pytest.mark.parametrize("offset", [None, 0, 3, -3])
async def test_clock_within_the_limit_is_left_alone(offset) -> None:
    coordinator = _auto(offset)
    await _keep(coordinator)
    coordinator.client.async_send_flexml.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("options", [{}, {"keep_clock_in_sync": False}])
async def test_clock_is_not_set_unless_the_option_is_on(options) -> None:
    """Off by default: installs that never saved the option are left alone."""
    coordinator = _auto(30, options=options)
    await _keep(coordinator)
    coordinator.client.async_send_flexml.assert_not_awaited()


@pytest.mark.asyncio
async def test_clock_is_set_at_most_once_an_hour_even_after_a_failure() -> None:
    coordinator = _auto(
        30, send=AsyncMock(side_effect=FlexMLReplyError("busy", code="1"))
    )
    await _keep(coordinator, monotonic=1000.0)
    await _keep(coordinator, monotonic=1000.0 + 3599)
    assert coordinator.client.async_send_flexml.await_count == 1
    await _keep(coordinator, monotonic=1000.0 + 3600)
    assert coordinator.client.async_send_flexml.await_count == 2


@pytest.mark.asyncio
async def test_clock_refused_by_the_panel_is_not_asked_again() -> None:
    coordinator = _auto(30, send=AsyncMock(return_value=NOT_PERMITTED))
    await _keep(coordinator, monotonic=1000.0)
    await _keep(coordinator, monotonic=1000.0 + 7200)
    coordinator.client.async_send_flexml.assert_awaited_once()
    assert coordinator._clock_sync_refused is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [FlexCCommandTimeout("slow"), FlexCConnectionError("lost")]
)
async def test_clock_transport_failure_is_logged_not_raised(error) -> None:
    """Optional: no session recovery here, no repeat, and the update goes on."""
    coordinator = _auto(30, send=AsyncMock(side_effect=error))
    with patch(
        "custom_components.spc_flexc.coordinator.time.monotonic", return_value=1000.0
    ):
        assert (
            await SpcFlexCCoordinator._async_keep_clock_in_sync_locked(coordinator)
            is False
        )
    coordinator.client.async_send_flexml.assert_awaited_once()
    coordinator.client.async_recover_session.assert_not_awaited()
    await _keep(coordinator, monotonic=1000.0 + 60)
    coordinator.client.async_send_flexml.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["17", "65", "103"])
async def test_clock_not_available_codes_stop_the_automatic_setting(code) -> None:
    coordinator = _auto(
        30, send=AsyncMock(side_effect=FlexMLReplyError("no", code=code))
    )
    await _keep(coordinator, monotonic=1000.0)
    await _keep(coordinator, monotonic=1000.0 + 7200)
    coordinator.client.async_send_flexml.assert_awaited_once()


@pytest.mark.asyncio
async def test_successful_manual_set_resumes_the_automatic_setting() -> None:
    coordinator = _auto(30)
    coordinator._clock_sync_refused = True
    await _set(coordinator)
    assert coordinator._clock_sync_refused is False


@pytest.mark.asyncio
async def test_clock_time_is_taken_when_the_command_goes_out() -> None:
    """A wait for the transport must not make the time sent late."""
    coordinator = _coordinator()
    later = datetime(2026, 12, 11, 12, 0, 7, tzinfo=STOCKHOLM)
    build = SpcFlexCCoordinator._set_clock_command(coordinator, sent := [])
    with patch(
        "custom_components.spc_flexc.coordinator.dt_util.now", return_value=later
    ):
        command = build()
    assert '<CMD_SET_CLOCK TIME="12000711122026" />' in command
    assert sent == [later]


@pytest.mark.asyncio
async def test_manual_set_without_reply_and_failed_recovery_still_reads_back() -> None:
    coordinator = _coordinator(send=AsyncMock(side_effect=FlexCCommandTimeout("slow")))
    coordinator.client.async_recover_session = AsyncMock(
        side_effect=FlexCConnectionError("lost")
    )
    with pytest.raises(ClockNotConfirmed) as err:
        await _set(coordinator)
    assert err.value.offset == 1
    coordinator.client.async_get_panel_summary.assert_awaited_once()


@pytest.mark.asyncio
async def test_manual_set_session_change_is_unconfirmed_and_read_back() -> None:
    coordinator = _coordinator(
        send=AsyncMock(side_effect=FlexCConnectionError("session changed"))
    )
    with pytest.raises(ClockNotConfirmed) as err:
        await _set(coordinator)
    assert err.value.offset == 1
    coordinator.client.async_recover_session.assert_not_awaited()
    coordinator.client.async_send_flexml.assert_awaited_once()


@pytest.mark.asyncio
async def test_manual_set_starts_the_automatic_interval() -> None:
    coordinator = _auto(30)
    with patch(
        "custom_components.spc_flexc.coordinator.time.monotonic", return_value=5000.0
    ):
        await _set(coordinator)
    assert coordinator._clock_synced_at == 5000.0
    coordinator.client.async_send_flexml.reset_mock()
    coordinator.state.panel.clock_offset = 30
    await _keep(coordinator, monotonic=5000.0 + 60)
    coordinator.client.async_send_flexml.assert_not_awaited()
    # A second manual correction is still sent at once.
    await _set(coordinator)
    coordinator.client.async_send_flexml.assert_awaited_once()
