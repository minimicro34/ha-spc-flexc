"""Door configuration, door events and the door contact, exit button and access."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.spc_flexc.binary_sensor import (
    SpcDoorExitButtonSensor,
    SpcDoorOpenSensor,
)
from custom_components.spc_flexc.binary_sensor import (
    async_setup_entry as async_setup_binary_sensors,
)
from custom_components.spc_flexc.button import DOOR_BUTTONS, SpcDoorActionButton
from custom_components.spc_flexc.flexc.flexml import (
    FlexMLError,
    FlexMLReplyError,
    build_door_config_command,
    parse_door_config,
)
from custom_components.spc_flexc.models import DoorState, SpcState
from custom_components.spc_flexc.sensor import SpcDoorLastAccessSensor
from custom_components.spc_flexc.zone_control_coordinator import (
    SpcFlexCZoneControlCoordinator,
    _door_state_from_status,
    apply_door_config,
    apply_door_event,
)

# Shape of a real SPC4300 reply (3.14.1): contact and exit button normally
# closed, exit button in use.
DOOR_CONFIG_REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_DOOR_CONFIG RESULT="0" CMD_RESULT="OK">'
    '<DOOR_CONFIG DOOR_ID="3" ATTRIB="0520A212" GRANTED_TIME="3" DENY_TIME="1" '
    'OPEN_TIME="180" LEFT_TIME="60" EXT_TIME="10" ESCORT_TIME="10" '
    'DOOR_SIDE_1="1" FIRE_AREA="0000000000000009"/>'
    '<DOOR_TRIGGER_CONFIG DOOR_ID="3" ACTION="3" TRIGGER="1" EDGE="0" />'
    "</REPLY_GET_DOOR_CONFIG></FLEXML_REPLY>"
)

DOOR_STATUS = {
    "DOOR_ID": "3",
    "DPS_INPUT": "0",
    "DRS_INPUT": "0",
    "STATUS": "0",
    "MODE": "0",
    "LOCK_ALLOWED": "1",
    "UNLOCK_ALLOWED": "1",
    "MOMENTARY_ALLOWED": "0",
}


def test_build_door_config_command() -> None:
    command = build_door_config_command(3, "user", "pass")
    assert '<CMD_GET_DOOR_CONFIG DOOR_ID="3" />' in command


def test_parse_door_config() -> None:
    config = parse_door_config(DOOR_CONFIG_REPLY, 3)
    assert config["GRANTED_TIME"] == "3"
    assert config["ATTRIB"] == "0520A212"
    with pytest.raises(FlexMLError):
        parse_door_config(DOOR_CONFIG_REPLY, 4)
    with pytest.raises(FlexMLReplyError):
        parse_door_config(
            '<FLEXML_REPLY VER="1.0"><REPLY_GET_DOOR_CONFIG RESULT="65" '
            'CMD_RESULT="ERROR"/></FLEXML_REPLY>',
            3,
        )


def test_apply_door_config_reads_contact_types() -> None:
    door = DoorState(door_id=3)
    apply_door_config(door, parse_door_config(DOOR_CONFIG_REPLY, 3))
    assert door.granted_time == 3
    assert door.dps_normally_open is False
    assert door.drs_normally_open is False
    assert door.drs_ignored is False

    apply_door_config(door, {"ATTRIB": "00801800"})
    assert door.dps_normally_open is True
    assert door.drs_normally_open is True
    assert door.drs_ignored is True

    other = DoorState(door_id=4)
    apply_door_config(other, {"ATTRIB": "not hex"})
    assert other.dps_normally_open is None


@pytest.mark.parametrize(
    ("normally_open", "dps_input", "expected"),
    [
        (None, None, None),
        (None, 1, True),
        (False, 0, False),
        (True, 1, False),
        (True, 0, True),
    ],
)
def test_door_is_open_follows_contact_type(normally_open, dps_input, expected) -> None:
    door = DoorState(door_id=3, dps_input=dps_input, dps_normally_open=normally_open)
    assert door.door_is_open is expected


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


@pytest.mark.parametrize(("event_id", "mode"), [("3007", 0), ("3008", 1), ("3009", 2)])
def test_mode_events_set_the_mode(event_id, mode) -> None:
    doors = {3: DoorState(door_id=3, mode=None)}
    assert apply_door_event(doors, {"EV_ID": event_id, "DOOR_ID": "3"}) is True
    assert doors[3].mode == mode
    assert apply_door_event(doors, {"EV_ID": event_id, "DOOR_ID": "3"}) is False


@pytest.mark.parametrize("normally_open", [False, True])
def test_open_and_closed_events_set_the_door(normally_open) -> None:
    doors = {3: DoorState(door_id=3, dps_normally_open=normally_open)}
    assert apply_door_event(doors, {"EV_ID": "3010", "DOOR_ID": "3"}) is True
    assert doors[3].door_is_open is True
    assert doors[3].dps_input == (0 if normally_open else 1)
    assert apply_door_event(doors, {"EV_ID": "3011", "DOOR_ID": "3"}) is True
    assert doors[3].door_is_open is False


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
    doors = {3: door}
    event = {"EV_ID": event_id, "DOOR_ID": "3", "USER_ID": "12", "USER_NAME": "x"}
    assert apply_door_event(doors, event) is True
    sensor = SpcDoorLastAccessSensor(_entity_coordinator(door), 3)
    assert sensor.native_value == state
    attributes = sensor.extra_state_attributes
    assert attributes["event_id"] == int(event_id)
    assert attributes["user_id"] == 12
    assert attributes["received_at"] is not None
    # The user number only, as the event gives it; no name.
    assert "user_name" not in attributes


def test_events_for_other_or_unknown_doors_are_ignored() -> None:
    doors = {3: DoorState(door_id=3, mode=0)}
    assert apply_door_event(doors, {"EV_ID": "3009", "DOOR_ID": "4"}) is False
    assert apply_door_event(doors, {"EV_ID": "3009"}) is False
    assert apply_door_event(doors, {"EV_ID": "3012", "DOOR_ID": "3"}) is False
    assert doors[3].mode == 0


def test_last_access_sensor_without_event() -> None:
    sensor = SpcDoorLastAccessSensor(_entity_coordinator(DoorState(door_id=3)), 3)
    assert sensor.native_value is None
    assert sensor.unique_id == "test_door_3_last_access"


def test_polled_status_keeps_configuration_and_last_access() -> None:
    previous = DoorState(door_id=3)
    apply_door_config(previous, parse_door_config(DOOR_CONFIG_REPLY, 3))
    apply_door_event({3: previous}, {"EV_ID": "3000", "DOOR_ID": "3", "USER_ID": "5"})
    door = _door_state_from_status(DOOR_STATUS, previous)
    assert door.granted_time == 3
    assert door.drs_normally_open is False
    assert door.last_access_event == 3000
    assert door.last_access_user_id == 5
    assert door.unlock_allowed is True
    assert door.momentary_allowed is False
    assert _door_state_from_status(DOOR_STATUS).granted_time is None


@pytest.mark.asyncio
async def test_door_configuration_is_read_once_and_failures_are_skipped() -> None:
    coordinator = MagicMock(spec=SpcFlexCZoneControlCoordinator)
    coordinator.state = SpcState(
        doors={3: DoorState(door_id=3), 4: DoorState(door_id=4)}
    )
    coordinator._detected_door_ids = {3, 4}
    coordinator._client_operation_lock = MagicMock()
    coordinator._client_operation_lock.__aenter__ = AsyncMock()
    coordinator._client_operation_lock.__aexit__ = AsyncMock(return_value=False)
    coordinator.client = MagicMock()
    coordinator.client.async_ensure_connected = AsyncMock()
    coordinator.client.command_username = "user"
    coordinator.client.command_password = "pass"
    refused = (
        '<FLEXML_REPLY VER="1.0"><REPLY_GET_DOOR_CONFIG RESULT="65" '
        'CMD_RESULT="ERROR"/></FLEXML_REPLY>'
    )

    async def send(command: str) -> str:
        return DOOR_CONFIG_REPLY if 'DOOR_ID="3"' in command else refused

    coordinator.client.async_send_flexml = AsyncMock(side_effect=send)
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    assert coordinator.state.doors[3].granted_time == 3
    assert coordinator.state.doors[4].granted_time is None
    sent = coordinator.client.async_send_flexml.await_count
    # Door 3 is known now; only the door without a configuration is asked again.
    await SpcFlexCZoneControlCoordinator._async_read_door_configs(coordinator)
    assert coordinator.client.async_send_flexml.await_count == sent + 1


def test_door_open_and_exit_button_sensors() -> None:
    door = DoorState(door_id=3, dps_input=1, drs_input=1)
    coordinator = _entity_coordinator(door)
    door_open = SpcDoorOpenSensor(coordinator, 3)
    exit_button = SpcDoorExitButtonSensor(coordinator, 3)
    assert door_open.unique_id == "test_door_3_door_open"
    assert door_open.is_on is True
    assert exit_button.is_on is None  # configuration not read yet
    apply_door_config(door, {"ATTRIB": "00000800"})
    assert door_open.is_on is False  # normally-open contact: open contact = closed door
    assert door_open.extra_state_attributes == {"dps_input": 1, "normally_open": True}
    assert exit_button.is_on is True
    assert exit_button.extra_state_attributes == {
        "drs_input": 1,
        "normally_open": False,
    }
    coordinator.data.doors.clear()
    assert door_open.available is False


@pytest.mark.asyncio
async def test_exit_button_sensor_not_created_when_the_door_ignores_it() -> None:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "test"
    coordinator.data = SpcState(
        doors={
            3: DoorState(door_id=3, drs_ignored=False),
            4: DoorState(door_id=4, drs_ignored=True),
        }
    )
    entry = MagicMock()
    entry.runtime_data = coordinator
    added: list = []
    await async_setup_binary_sensors(MagicMock(), entry, added.extend)
    doors = [
        (type(entity).__name__, entity.door_id)
        for entity in added
        if hasattr(entity, "door_id")
    ]
    assert sorted(doors) == [
        ("SpcDoorExitButtonSensor", 3),
        ("SpcDoorOpenSensor", 3),
        ("SpcDoorOpenSensor", 4),
    ]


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


def _entity_coordinator(door: DoorState) -> MagicMock:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "test"
    coordinator.data = SpcState(doors={door.door_id: door})
    return coordinator
