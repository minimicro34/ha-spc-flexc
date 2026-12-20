"""Door configuration, door events and the door position, exit button and access."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.spc_flexc.binary_sensor import (
    SpcDoorExitButtonSensor,
    SpcDoorOpenSensor,
)
from custom_components.spc_flexc.binary_sensor import (
    async_setup_entry as async_setup_binary_sensors,
)
from custom_components.spc_flexc.button import DOOR_BUTTONS, SpcDoorActionButton
from custom_components.spc_flexc.const import CONF_USER_ALIASES
from custom_components.spc_flexc.coordinator import SpcFlexCCoordinator
from custom_components.spc_flexc.flexc.connection import (
    FlexCCommandTimeout,
    FlexCConnectionError,
)
from custom_components.spc_flexc.flexc.flexml import (
    FlexMLError,
    FlexMLReplyError,
    build_door_config_command,
    parse_door_config,
)
from custom_components.spc_flexc.models import DoorState, SpcState
from custom_components.spc_flexc.sensor import (
    SpcDoorLastAccessSensor,
    SpcDoorModeSensor,
    SpcDoorStatusSensor,
)
from custom_components.spc_flexc.zone_control_coordinator import (
    DOOR_CONFIG_MAX_ATTEMPTS,
    SpcFlexCZoneControlCoordinator,
    _door_state_from_status,
    apply_door_config,
    apply_door_event,
)

# Shape of a real SPC4300 reply (3.14.1): contact and exit button normally
# closed, exit button in use.
DOOR_CONFIG_REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_DOOR_CONFIG RESULT="0" CMD_RESULT="OK">'
    '<DOOR_CONFIG DOOR_ID="{door}" ATTRIB="{attrib}" GRANTED_TIME="3" '
    'DENY_TIME="1" OPEN_TIME="180" LEFT_TIME="60" EXT_TIME="10" ESCORT_TIME="10" '
    'DOOR_SIDE_1="1" FIRE_AREA="0000000000000009"/>'
    '<DOOR_TRIGGER_CONFIG DOOR_ID="{door}" ACTION="3" TRIGGER="1" EDGE="0" />'
    "</REPLY_GET_DOOR_CONFIG></FLEXML_REPLY>"
)
REFUSED_REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_DOOR_CONFIG RESULT="65" '
    'CMD_RESULT="ERROR"/></FLEXML_REPLY>'
)


def _config_reply(door: int = 3, attrib: str = "0520A212") -> str:
    return DOOR_CONFIG_REPLY.format(door=door, attrib=attrib)


def _status(door: int = 3, **values: str) -> dict[str, str]:
    raw = {
        "DOOR_ID": str(door),
        "DPS_INPUT": "0",
        "DRS_INPUT": "0",
        "STATUS": "0",
        "MODE": "0",
        "LOCK_ALLOWED": "1",
        "UNLOCK_ALLOWED": "1",
        "MOMENTARY_ALLOWED": "0",
    }
    raw.update(values)
    return raw


# --- GET_DOOR_CONFIG ---------------------------------------------------------


def test_build_door_config_command() -> None:
    command = build_door_config_command(3, "user", "pass")
    assert '<CMD_GET_DOOR_CONFIG DOOR_ID="3" />' in command


def test_parse_door_config() -> None:
    config = parse_door_config(_config_reply(), 3)
    assert config["GRANTED_TIME"] == "3"
    assert config["ATTRIB"] == "0520A212"
    with pytest.raises(FlexMLError):
        parse_door_config(_config_reply(), 4)
    with pytest.raises(FlexMLReplyError):
        parse_door_config(REFUSED_REPLY, 3)


def test_apply_door_config_reads_contact_types() -> None:
    door = DoorState(door_id=3)
    assert apply_door_config(door, parse_door_config(_config_reply(), 3)) is True
    assert door.config_read is True
    assert door.granted_time == 3
    assert door.dps_normally_open is False
    assert door.drs_normally_open is False
    assert door.drs_ignored is False

    assert apply_door_config(door, {"ATTRIB": "00801800"}) is True
    assert door.dps_normally_open is True
    assert door.drs_normally_open is True
    assert door.drs_ignored is True


@pytest.mark.parametrize(
    "config",
    [
        {},
        {"ATTRIB": ""},
        {"ATTRIB": "not hex"},
        {"ATTRIB": "-800"},
        {"ATTRIB": "0x800"},
        {"ATTRIB": "123456789"},
        {"ATTRIB": " 800"},
    ],
)
def test_invalid_attrib_keeps_nothing(config) -> None:
    door = DoorState(door_id=3)
    assert apply_door_config(door, {"GRANTED_TIME": "3", **config}) is False
    assert door.config_read is False
    assert door.granted_time is None
    assert door.dps_normally_open is None
    assert door.drs_normally_open is None
    assert door.drs_ignored is None


# --- Door position (point 1: no assumed contact type) -----------------------


@pytest.mark.parametrize(
    ("normally_open", "dps_input", "event", "expected"),
    [
        (None, None, None, None),
        (None, 1, None, None),  # contact type unknown: polled contact not read
        (None, 0, None, None),
        (None, 1, True, True),  # ... only an explicit event gives the position
        (None, 1, False, False),
        (False, 0, None, False),
        (False, 1, None, True),
        (True, 1, None, False),
        (True, 0, None, True),
        (False, 0, True, False),  # known contact type: the panel's contact wins
    ],
)
def test_door_is_open(normally_open, dps_input, event, expected) -> None:
    door = DoorState(
        door_id=3,
        dps_input=dps_input,
        dps_normally_open=normally_open,
        door_open_event=event,
    )
    assert door.door_is_open is expected


@pytest.mark.parametrize("normally_open", [None, False, True])
def test_open_and_closed_events_never_write_the_raw_contact(normally_open) -> None:
    door = _door_state_from_status(_status(DPS_INPUT="1"))
    door.dps_normally_open = normally_open
    raw = dict(door.raw)
    doors = {3: door}
    assert apply_door_event(doors, {"EV_ID": "3010", "DOOR_ID": "3"}) is True
    assert door.door_open_event is True
    assert apply_door_event(doors, {"EV_ID": "3010", "DOOR_ID": "3"}) is False
    assert apply_door_event(doors, {"EV_ID": "3011", "DOOR_ID": "3"}) is True
    assert door.door_open_event is False
    assert door.dps_input == 1
    assert door.raw == raw


@pytest.mark.parametrize("event_id", ["3007", "3008", "3009"])
def test_mode_events_leave_the_mode_to_the_panel(event_id) -> None:
    door = _door_state_from_status(_status(MODE="0"))
    raw = dict(door.raw)
    assert apply_door_event({3: door}, {"EV_ID": event_id, "DOOR_ID": "3"}) is False
    assert door.mode == 0
    assert door.raw == raw


@pytest.mark.parametrize(
    ("normally_open", "ignored", "drs_input", "expected"),
    [
        (None, None, 1, None),  # configuration not read
        (False, True, 1, None),  # the door ignores its exit button
        (False, False, 0, False),
        (False, False, 1, True),
        (True, False, 1, False),
        (True, False, 0, True),
    ],
)
def test_exit_button_pressed_follows_button_type(
    normally_open, ignored, drs_input, expected
) -> None:
    door = DoorState(
        door_id=3,
        drs_input=drs_input,
        drs_normally_open=normally_open,
        drs_ignored=ignored,
    )
    assert door.exit_button_pressed is expected


def test_events_for_other_or_unknown_doors_are_ignored() -> None:
    doors = {3: DoorState(door_id=3)}
    assert apply_door_event(doors, {"EV_ID": "3010", "DOOR_ID": "4"}) is False
    assert apply_door_event(doors, {"EV_ID": "3010"}) is False
    assert apply_door_event(doors, {"EV_ID": "3012", "DOOR_ID": "3"}) is False
    assert apply_door_event(doors, {"DOOR_ID": "3"}) is False
    assert doors[3].door_open_event is None


# --- Last access -------------------------------------------------------------


@pytest.mark.parametrize(
    ("event_id", "state"),
    [
        ("3000", "entry_granted"),
        ("3001", "entry_denied"),
        ("3002", "exit_granted"),
        ("3003", "exit_denied"),
    ],
)
def test_access_events_are_the_last_access(event_id, state) -> None:
    door = DoorState(door_id=3)
    event = {"EV_ID": event_id, "DOOR_ID": "3", "USER_ID": "12", "USER_NAME": "x"}
    assert apply_door_event({3: door}, event) is True
    sensor = SpcDoorLastAccessSensor(_entity_coordinator(door), 3)
    assert sensor.native_value == state
    attributes = sensor.extra_state_attributes
    assert attributes["event_id"] == int(event_id)
    assert attributes["user_id"] == 12
    assert attributes["received_at"] is not None
    # No alias configured: no display name, and the panel's name is not kept.
    assert attributes["user_display_name"] is None
    assert "'x'" not in str(attributes)
    assert not hasattr(door, "last_access_user_name")


def test_last_access_uses_the_configured_alias() -> None:
    door = DoorState(door_id=3)
    apply_door_event({3: door}, {"EV_ID": "3000", "DOOR_ID": "3", "USER_ID": "12"})
    coordinator = _entity_coordinator(door, aliases={"12": "Front desk"})
    attributes = SpcDoorLastAccessSensor(coordinator, 3).extra_state_attributes
    assert attributes["user_id"] == 12
    assert attributes["user_display_name"] == "Front desk"


def test_last_access_without_a_user() -> None:
    door = DoorState(door_id=3)
    apply_door_event({3: door}, {"EV_ID": "3001", "DOOR_ID": "3"})
    attributes = SpcDoorLastAccessSensor(
        _entity_coordinator(door, aliases={"12": "Front desk"}), 3
    ).extra_state_attributes
    assert attributes["user_id"] is None
    assert attributes["user_display_name"] is None


def test_last_access_sensor_without_event() -> None:
    sensor = SpcDoorLastAccessSensor(_entity_coordinator(DoorState(door_id=3)), 3)
    assert sensor.native_value is None
    assert sensor.unique_id == "test_door_3_last_access"


# --- Polling and reconnect after live events (point 2) ----------------------


def test_polled_status_keeps_configuration_and_events() -> None:
    previous = _door_state_from_status(_status())
    apply_door_config(previous, parse_door_config(_config_reply(), 3))
    apply_door_event({3: previous}, {"EV_ID": "3000", "DOOR_ID": "3", "USER_ID": "5"})
    apply_door_event({3: previous}, {"EV_ID": "3010", "DOOR_ID": "3"})
    door = _door_state_from_status(_status(), previous)
    assert door.config_read is True
    assert door.granted_time == 3
    assert door.drs_normally_open is False
    assert door.door_open_event is True
    assert door.last_access_event == 3000
    assert door.last_access_user_id == 5
    assert door.unlock_allowed is True
    assert door.momentary_allowed is False
    assert door.raw == _status()
    assert _door_state_from_status(_status()).config_read is False


def test_poll_equal_to_the_old_reply_keeps_event_state() -> None:
    coordinator = _poll_coordinator()
    apply_door_event(coordinator.state.doors, {"EV_ID": "3010", "DOOR_ID": "3"})
    assert coordinator.state.doors[3].door_is_open is True  # from the event
    changed = SpcFlexCZoneControlCoordinator._update_door_states(
        coordinator, [_status()]
    )
    assert changed is False
    assert coordinator.state.doors[3].door_is_open is True


def test_poll_with_the_same_reply_but_other_effective_state_is_a_change() -> None:
    coordinator = _poll_coordinator()
    # A state whose shown values differ from what the same reply gives.
    coordinator.state.doors[3].mode = 2
    changed = SpcFlexCZoneControlCoordinator._update_door_states(
        coordinator, [_status()]
    )
    assert changed is True
    assert coordinator.state.doors[3].mode == 0


def test_poll_after_config_reads_the_contact() -> None:
    coordinator = _poll_coordinator()
    apply_door_config(coordinator.state.doors[3], {"ATTRIB": "00000800"})
    assert (
        SpcFlexCZoneControlCoordinator._update_door_states(
            coordinator, [_status(DPS_INPUT="1")]
        )
        is True
    )
    door = coordinator.state.doors[3]
    assert door.door_is_open is False  # normally-open contact, contact open
    assert door.dps_input == 1


@pytest.mark.asyncio
async def test_reconnect_after_live_events_drops_the_event_position() -> None:
    coordinator = _poll_coordinator()
    apply_door_event(coordinator.state.doors, {"EV_ID": "3010", "DOOR_ID": "3"})
    apply_door_event(
        coordinator.state.doors, {"EV_ID": "3000", "DOOR_ID": "3", "USER_ID": "5"}
    )
    coordinator.client.async_send_flexml = AsyncMock(return_value="<reply/>")
    with (
        patch.object(
            SpcFlexCCoordinator,
            "_async_reconcile_known_state_locked",
            AsyncMock(return_value=False),
        ),
        patch(
            "custom_components.spc_flexc.zone_control_coordinator.parse_door_status",
            return_value=[_status()],
        ),
    ):
        reconcile = SpcFlexCZoneControlCoordinator._async_reconcile_known_state_locked
        changed = await reconcile(coordinator)
    door = coordinator.state.doors[3]
    assert changed is True  # the same reply, but the position is unknown now
    assert door.door_open_event is None
    assert door.door_is_open is None
    assert door.last_access_event == 3000
    assert door.raw == _status()
    coordinator._schedule_door_config_read.assert_called_once_with()


# --- Reading the configuration (points 3 and 4) -----------------------------


@pytest.mark.asyncio
async def test_configuration_is_read_once_per_door() -> None:
    coordinator = _config_coordinator({3: _config_reply(3), 4: _config_reply(4)})
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    assert coordinator.state.doors[3].config_read is True
    assert coordinator.state.doors[4].config_read is True
    assert coordinator.async_set_updated_data.call_count == 2
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    assert coordinator.client.async_send_flexml.await_count == 2


@pytest.mark.asyncio
async def test_refused_configuration_is_not_asked_again() -> None:
    coordinator = _config_coordinator({3: REFUSED_REPLY, 4: _config_reply(4)})
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    door = coordinator.state.doors[3]
    assert door.config_read is False
    assert door.dps_normally_open is None
    assert coordinator.state.doors[4].config_read is True
    assert _sent_doors(coordinator) == [3, 4]


@pytest.mark.asyncio
async def test_invalid_attrib_is_not_asked_again() -> None:
    coordinator = _config_coordinator({3: _config_reply(3, "zz"), 4: _config_reply(4)})
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    assert coordinator.state.doors[3].config_read is False
    assert coordinator.state.doors[3].granted_time is None
    assert coordinator.state.doors[4].config_read is True
    assert _sent_doors(coordinator) == [3, 4]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [FlexCCommandTimeout("timeout"), FlexCConnectionError("down"), "<garbled"],
)
async def test_transient_failure_stops_the_round_and_is_retried(failure) -> None:
    coordinator = _config_coordinator({3: failure, 4: _config_reply(4)})
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    # Door 4 waits for the next round rather than run into the same failure.
    assert _sent_doors(coordinator) == [3]
    for _ in range(DOOR_CONFIG_MAX_ATTEMPTS + 2):
        await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    # Door 3 is tried at most DOOR_CONFIG_MAX_ATTEMPTS times; door 4 is read.
    assert _sent_doors(coordinator).count(3) == DOOR_CONFIG_MAX_ATTEMPTS
    assert _sent_doors(coordinator).count(4) == 1
    assert coordinator.state.doors[3].config_read is False
    assert coordinator.state.doors[4].config_read is True


@pytest.mark.asyncio
async def test_configuration_goes_to_the_current_door_state() -> None:
    coordinator = _config_coordinator({3: _config_reply(3)})

    async def send(command: str) -> str:
        # Polling replaces the door object while the reply is on its way.
        coordinator.state.doors[3] = _door_state_from_status(
            _status(), coordinator.state.doors[3]
        )
        return _config_reply(3)

    coordinator.client.async_send_flexml = AsyncMock(side_effect=send)
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    assert coordinator.state.doors[3].config_read is True


@pytest.mark.asyncio
async def test_lock_is_released_between_doors() -> None:
    coordinator = _config_coordinator({3: _config_reply(3), 4: _config_reply(4)})
    lock = coordinator._client_operation_lock
    locked: list[bool] = []

    async def send(command: str) -> str:
        locked.append(lock.locked())
        return _config_reply(3 if 'DOOR_ID="3"' in command else 4)

    coordinator.client.async_send_flexml = AsyncMock(side_effect=send)
    coordinator.async_set_updated_data.side_effect = lambda state: locked.append(
        lock.locked()
    )
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    # Locked while sending, released before the next door.
    assert locked == [True, False, True, False]


@pytest.mark.asyncio
async def test_discovery_does_not_wait_for_the_configuration() -> None:
    coordinator = MagicMock(spec=SpcFlexCZoneControlCoordinator)
    order: list[str] = []
    coordinator._schedule_door_polling.side_effect = lambda: order.append("poll")
    coordinator._schedule_door_config_read.side_effect = lambda: order.append("config")
    with patch.object(
        SpcFlexCCoordinator, "_async_discover_panel_objects", AsyncMock()
    ):
        await SpcFlexCZoneControlCoordinator._async_discover_panel_objects(coordinator)
    assert order == ["poll", "config"]
    coordinator._async_read_door_configs.assert_not_called()


@pytest.mark.parametrize(
    ("discovered", "running", "expected"),
    [(True, False, True), (False, False, False), (True, True, False)],
)
def test_configuration_read_scheduling(discovered, running, expected) -> None:
    coordinator = MagicMock(spec=SpcFlexCZoneControlCoordinator)
    coordinator.entry = MagicMock()
    coordinator.hass = MagicMock()
    coordinator._should_run_polling.return_value = True
    coordinator._door_discovery_complete = discovered
    coordinator._detected_door_ids = {3}
    task = MagicMock()
    task.done.return_value = not running
    coordinator._door_config_task = task
    coordinator._async_read_door_configs = MagicMock()
    SpcFlexCZoneControlCoordinator._schedule_door_config_read(coordinator)
    assert coordinator.entry.async_create_background_task.called is expected


@pytest.mark.asyncio
async def test_shutdown_cancels_the_configuration_read() -> None:
    coordinator = MagicMock(spec=SpcFlexCZoneControlCoordinator)
    coordinator._door_poll_task = None
    coordinator._door_event_refresh_task = None
    coordinator._pending_event_door_ids = set()
    config_task = asyncio.create_task(asyncio.sleep(60))
    coordinator._door_config_task = config_task
    with patch.object(SpcFlexCCoordinator, "async_shutdown", AsyncMock()):
        await SpcFlexCZoneControlCoordinator.async_shutdown(coordinator)
    assert config_task.cancelled()
    assert coordinator._door_config_task is None


# --- Entities ----------------------------------------------------------------


def test_door_open_and_exit_button_sensors() -> None:
    door = DoorState(door_id=3, dps_input=1, drs_input=1)
    coordinator = _entity_coordinator(door)
    door_open = SpcDoorOpenSensor(coordinator, 3)
    exit_button = SpcDoorExitButtonSensor(coordinator, 3)
    assert door_open.unique_id == "test_door_3_door_open"
    assert exit_button.unique_id == "test_door_3_door_exit_button"
    assert door_open.is_on is None  # contact type not read yet
    assert exit_button.is_on is None
    apply_door_config(door, {"ATTRIB": "00000800"})
    assert door_open.is_on is False  # normally-open contact: open contact = closed
    assert door_open.extra_state_attributes == {"dps_input": 1, "normally_open": True}
    assert exit_button.is_on is True
    assert exit_button.extra_state_attributes == {
        "drs_input": 1,
        "normally_open": False,
    }
    coordinator.data.doors.clear()
    assert door_open.available is False


def test_live_door_sensors_are_unavailable_while_disconnected() -> None:
    door = DoorState(door_id=3, dps_input=0, drs_input=0)
    apply_door_config(door, {"ATTRIB": "00000000"})
    coordinator = _entity_coordinator(door)
    live = [SpcDoorOpenSensor(coordinator, 3), SpcDoorExitButtonSensor(coordinator, 3)]
    existing = [SpcDoorStatusSensor(coordinator, 3), SpcDoorModeSensor(coordinator, 3)]
    assert all(entity.available for entity in live + existing)
    coordinator.client.connected = False
    assert not any(entity.available for entity in live)
    # The existing door entities keep their behaviour.
    assert all(entity.available for entity in existing)
    coordinator.client.connected = True
    coordinator.last_update_success = False
    assert not any(entity.available for entity in live)


@pytest.mark.asyncio
async def test_exit_button_becomes_unavailable_when_the_door_ignores_it() -> None:
    door = DoorState(door_id=3, drs_input=1)
    coordinator = _entity_coordinator(door)
    entry = MagicMock()
    entry.runtime_data = coordinator
    added: list = []
    await async_setup_binary_sensors(MagicMock(), entry, added.extend)
    exit_button = next(e for e in added if isinstance(e, SpcDoorExitButtonSensor))
    assert any(isinstance(e, SpcDoorOpenSensor) for e in added)
    assert exit_button.available is True  # configuration not read yet
    apply_door_config(door, {"ATTRIB": "00800000"})
    assert exit_button.available is False
    assert exit_button.is_on is None


def test_existing_door_entities_keep_raw_inputs_and_unique_ids() -> None:
    door = _door_state_from_status(_status(DPS_INPUT="1", DRS_INPUT="0", MODE="2"))
    apply_door_config(door, {"ATTRIB": "00001800"})
    apply_door_event({3: door}, {"EV_ID": "3011", "DOOR_ID": "3"})
    apply_door_event({3: door}, {"EV_ID": "3007", "DOOR_ID": "3"})
    coordinator = _entity_coordinator(door)
    status = SpcDoorStatusSensor(coordinator, 3)
    mode = SpcDoorModeSensor(coordinator, 3)
    assert status.unique_id == "test_door_3_status"
    assert mode.unique_id == "test_door_3_mode"
    attributes = status.extra_state_attributes
    # The panel's raw values, whatever the contact types and events say.
    assert attributes["dps_input"] == 1
    assert attributes["drs_input"] == 0
    assert attributes["raw_mode"] == 2
    assert mode.native_value == 2
    buttons = [SpcDoorActionButton(coordinator, 3, d) for d in DOOR_BUTTONS]
    assert {b.unique_id for b in buttons} == {
        f"test_door_3_{d.key}" for d in DOOR_BUTTONS
    }


def test_door_buttons_follow_the_panels_allowed_flags() -> None:
    door = DoorState(door_id=3)
    coordinator = _entity_coordinator(door)
    buttons = {d.key: SpcDoorActionButton(coordinator, 3, d) for d in DOOR_BUTTONS}
    # Flags not reported: every action stays available, as before.
    assert all(button.available for button in buttons.values())
    door.momentary_allowed = False
    door.unlock_allowed = True
    door.normal_allowed = False
    door.lock_allowed = True
    assert buttons["open_momentarily"].available is False
    assert buttons["open_permanently"].available is True
    assert buttons["set_normal"].available is False
    assert buttons["lock"].available is True


# --- The DRS path (#3012) with the new events --------------------------------


@pytest.mark.asyncio
async def test_drs_refresh_still_runs_and_keeps_event_state() -> None:
    coordinator = _poll_coordinator()
    coordinator.entry.async_create_background_task.side_effect = (
        lambda hass, coro, **kwargs: asyncio.create_task(coro)
    )
    coordinator._async_refresh_doors_after_event = lambda: (
        SpcFlexCZoneControlCoordinator._async_refresh_doors_after_event(coordinator)
    )
    coordinator._async_read_doors = AsyncMock(return_value=[_status(DRS_INPUT="1")])
    with patch.object(SpcFlexCCoordinator, "_handle_flexc_event"):
        for event in (
            {"EV_ID": "3000", "DOOR_ID": "3", "USER_ID": "5"},
            {"EV_ID": "3010", "DOOR_ID": "3"},
            {"EV_ID": "3012", "DOOR_ID": "3"},
        ):
            SpcFlexCZoneControlCoordinator._handle_flexc_event(coordinator, event)
    await coordinator._door_event_refresh_task
    coordinator._async_read_doors.assert_awaited_once_with([3])
    door = coordinator.state.doors[3]
    assert door.drs_input == 1
    assert door.raw["DRS_INPUT"] == "1"
    assert door.last_access_event == 3000
    assert door.door_open_event is True
    coordinator._remember_door_access.assert_called_once()
    # The door configuration is never read on the DRS path.
    coordinator.client.async_send_flexml.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("event_id", ["3007", "3008", "3009", "3010", "3011"])
async def test_door_events_do_not_schedule_a_door_read(event_id) -> None:
    coordinator = _poll_coordinator()
    with patch.object(SpcFlexCCoordinator, "_handle_flexc_event"):
        SpcFlexCZoneControlCoordinator._handle_flexc_event(
            coordinator, {"EV_ID": event_id, "DOOR_ID": "3"}
        )
    coordinator.entry.async_create_background_task.assert_not_called()


# --- Helpers -----------------------------------------------------------------


def _entity_coordinator(
    door: DoorState, aliases: dict[str, str] | None = None
) -> MagicMock:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "test"
    coordinator.entry.options = {CONF_USER_ALIASES: aliases or {}}
    coordinator.data = SpcState(doors={door.door_id: door})
    coordinator.last_update_success = True
    coordinator.client.connected = True
    return coordinator


def _poll_coordinator() -> MagicMock:
    coordinator = MagicMock(spec=SpcFlexCZoneControlCoordinator)
    coordinator.entry = MagicMock()
    coordinator.hass = MagicMock()
    coordinator.client = MagicMock()
    coordinator.client.command_username = "user"
    coordinator.client.command_password = "pass"
    coordinator.state = SpcState(doors={3: _door_state_from_status(_status())})
    coordinator._detected_door_ids = {3}
    coordinator._door_discovery_complete = True
    coordinator._door_event_refresh_task = None
    coordinator._pending_event_door_ids = set()
    coordinator._update_door_states.side_effect = lambda raw: (
        SpcFlexCZoneControlCoordinator._update_door_states(coordinator, raw)
    )
    return coordinator


def _config_coordinator(replies: dict[int, object]) -> MagicMock:
    coordinator = MagicMock(spec=SpcFlexCZoneControlCoordinator)
    coordinator.state = SpcState(
        doors={door_id: DoorState(door_id=door_id) for door_id in replies}
    )
    coordinator._detected_door_ids = set(replies)
    coordinator._door_config_done = set()
    coordinator._door_config_attempts = {}
    coordinator._client_operation_lock = asyncio.Lock()
    coordinator.client = MagicMock()
    coordinator.client.async_ensure_connected = AsyncMock()
    coordinator.client.command_username = "user"
    coordinator.client.command_password = "pass"

    async def send(command: str) -> str:
        reply = replies[_door_in(command)]
        if isinstance(reply, Exception):
            raise reply
        return str(reply)

    coordinator.client.async_send_flexml = AsyncMock(side_effect=send)
    return coordinator


def _door_in(command: str) -> int:
    return int(command.split('DOOR_ID="')[1].split('"')[0])


def _sent_doors(coordinator: MagicMock) -> list[int]:
    return [
        _door_in(call.args[0])
        for call in coordinator.client.async_send_flexml.await_args_list
    ]
