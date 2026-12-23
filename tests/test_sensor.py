"""Tests for SPC FlexC sensor entities."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from custom_components.spc_flexc.models import (
    AtpState,
    AtsState,
    DoorState,
    SpcState,
    XBusDeviceState,
)
from custom_components.spc_flexc.sensor import (
    DESCRIPTIONS,
    SpcAtpLastTxSensor,
    SpcAtsActivePathSensor,
    SpcDoorModeSensor,
    SpcDoorStatusSensor,
    SpcLastEventDiagnosticSensor,
    SpcPanelSensor,
    SpcPanelStatusDiagnosticSensor,
    SpcPirSlowReadDiagnosticSensor,
    SpcXBusAuxCurrentSensor,
    SpcXBusAuxVoltageSensor,
    SpcXBusDiagnosticSensor,
    SpcXBusInventorySensor,
    async_setup_entry,
    build_device_info,
)


def _coordinator() -> MagicMock:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "test"
    coordinator.entry.data = {"host": "192.0.2.1"}
    coordinator.data = SpcState()
    panel = coordinator.data.panel
    panel.installation_name = "Maison"
    panel.serial_number = "SERIAL"
    panel.spc_variant = "4300"
    panel.firmware_version = "3.16.1"
    panel.hardware_version = "1"
    panel.battery_voltage = 13.7
    panel.aux_voltage = 13.6
    panel.aux_current = 120.0
    panel.ac_frequency = 50.0
    panel.clock_offset = -2
    return coordinator


def test_panel_sensors_and_device_info() -> None:
    coordinator = _coordinator()
    sensors = [SpcPanelSensor(coordinator, description) for description in DESCRIPTIONS]
    assert [sensor.native_value for sensor in sensors] == [13.7, 13.6, 120.0, 50.0, -2]
    info = build_device_info(coordinator)
    assert info["identifiers"] == {("spc_flexc", "SERIAL")}
    assert info["name"] == "Maison"
    assert info["model"] == "SPC4300"
    assert info["configuration_url"] == "http://192.0.2.1"
    coordinator.data.panel.serial_number = None
    coordinator.data.panel.installation_name = None
    coordinator.data.panel.spc_variant = None
    coordinator.data.panel.spc_type = "SPC"
    fallback = build_device_info(coordinator)
    assert fallback["serial_number"] == "test"
    assert fallback["name"] == "SPC"
    assert fallback["model"] == "SPC"


def test_ats_and_atp_sensors() -> None:
    coordinator = _coordinator()
    stamp = datetime(2026, 9, 17, 12, 0, tzinfo=UTC)
    coordinator.data.ats[2] = AtsState(
        ats_id=2,
        name="FlexC",
        atps={
            1: AtpState(
                atp_id=1,
                name="Ethernet",
                sequence_id=1,
                connect_state=16,
                last_tx_ok_timestamp=stamp,
            ),
            2: AtpState(atp_id=2, name="Backup", connect_state=0),
        },
    )
    active = SpcAtsActivePathSensor(coordinator, 2)
    last_tx = SpcAtpLastTxSensor(coordinator, 2, 1)
    assert active.available is True
    assert active.native_value == "Ethernet"
    assert last_tx.available is True
    assert last_tx.native_value == stamp
    assert last_tx.extra_state_attributes == {"atp_sequence_id": 1}
    coordinator.data.ats[2].atps[1].name = None
    assert active.native_value == "ATP 1"
    coordinator.data.ats[2].atps[1].connect_state = 0
    assert active.native_value is None
    del coordinator.data.ats[2]
    assert active.available is False
    assert active.native_value is None
    assert last_tx.available is False
    assert last_tx.extra_state_attributes == {}
    assert last_tx.native_value is None


def test_door_sensors() -> None:
    coordinator = _coordinator()
    coordinator.data.doors[4] = DoorState(
        door_id=4,
        name="Garage",
        status=2,
        mode=3,
        zone_id=9,
        zone_name="Porte",
        area_id=1,
        area_name="Logis",
        area_side_1=1,
        area_side_1_name="Logis",
        dps_input=1,
        drs_input=0,
        reader1_format=2,
        reader2_format=3,
        entry_exit=True,
        normal_allowed=True,
        lock_allowed=False,
    )
    status = SpcDoorStatusSensor(coordinator, 4)
    mode = SpcDoorModeSensor(coordinator, 4)
    assert status.available is True
    assert status.native_value == 2
    assert mode.native_value == 3
    attrs = status.extra_state_attributes
    assert attrs["zone_id"] == 9
    assert attrs["entry_exit"] is True
    assert attrs["raw_status"] == 2
    del coordinator.data.doors[4]
    assert status.available is False
    assert status.native_value is None
    assert mode.native_value is None
    assert status.extra_state_attributes == {}


def test_xbus_sensors_and_diagnostics() -> None:
    coordinator = _coordinator()
    coordinator.data.xbus_devices[7] = XBusDeviceState(
        device_id=7,
        name="SPCE650",
        serial_number="XB7",
        device_type=2,
        hardware_id=1,
        input_count=8,
        output_count=2,
        version="1.0",
        aux_voltage=13.4,
        aux_current=85.0,
        status_raw="0004",
        input_raw="0002",
        alert_raw="0002",
        inhibit_raw="0000",
        isolate_raw="0000",
    )
    voltage = SpcXBusAuxVoltageSensor(coordinator, 7)
    current = SpcXBusAuxCurrentSensor(coordinator, 7)
    diagnostics = SpcXBusDiagnosticSensor(coordinator, 7)
    inputs = SpcXBusInventorySensor(coordinator, 7, "input_count")
    device_id = SpcXBusInventorySensor(coordinator, 7, "device_id", diagnostic=True)
    assert voltage.available is True
    assert voltage.native_value == 13.4
    assert current.native_value == 85.0
    assert diagnostics.native_value == "0004"
    assert diagnostics.extra_state_attributes["input_raw"] == "0002"
    assert inputs.native_value == 8
    assert device_id.native_value == 7
    del coordinator.data.xbus_devices[7]
    assert voltage.available is False
    assert voltage.native_value is None
    assert current.native_value is None
    assert diagnostics.native_value is None
    assert diagnostics.extra_state_attributes == {}
    assert inputs.native_value is None


@pytest.mark.asyncio
async def test_setup_entry_adds_static_and_dynamic_sensors() -> None:
    coordinator = _coordinator()
    coordinator.data.ats[1] = AtsState(ats_id=1, atps={1: AtpState(atp_id=1)})
    coordinator.data.doors[2] = DoorState(door_id=2)
    coordinator.data.xbus_devices[3] = XBusDeviceState(device_id=3, device_type=2)
    entry = MagicMock()
    entry.runtime_data = coordinator
    listeners: list[object] = []
    coordinator.async_add_listener.side_effect = lambda callback: (
        listeners.append(callback) or MagicMock()
    )
    batches: list[list[object]] = []
    await async_setup_entry(
        MagicMock(), entry, lambda entities: batches.append(list(entities))
    )
    # 5 panel sensors, 3 diagnostics, users, user profiles, 8 Ethernet
    # counters and 2 boot sensors.
    assert len(batches[0]) == 20
    assert (
        sum(isinstance(entity, SpcPirSlowReadDiagnosticSensor) for entity in batches[0])
        == 1
    )
    assert len(batches[1]) == 11
    assert len(listeners) == 1
    listeners[0]()
    assert len(batches) == 2
    coordinator.data.xbus_devices[4] = XBusDeviceState(device_id=4, device_type=7)
    listeners[0]()
    assert len(batches[2]) == 4


def test_last_event_diagnostic_sensor_identifiers_only() -> None:
    coordinator = _coordinator()
    coordinator._last_event_identifiers = None
    coordinator._recent_event_identifiers = []
    sensor = SpcLastEventDiagnosticSensor(coordinator)
    assert sensor.native_value is None
    assert sensor.extra_state_attributes == {"recent_events": []}
    assert sensor._attr_entity_registry_enabled_default is False

    event = {"event_id": 2100, "zone_id": 3, "area_id": 1}
    coordinator._last_event_identifiers = event
    coordinator._recent_event_identifiers = [event]
    assert sensor.native_value == 2100
    assert sensor.extra_state_attributes == {
        "area_id": 1,
        "zone_id": 3,
        "event_description": "Zone input active",
        "event_origin": None,
        "alarm_type": None,
        "alarm_transition": None,
        "recent_events": [
            {
                **event,
                "area_name": None,
                "zone_name": None,
                "description": "Zone input active",
                "origin": None,
                "alarm_type": None,
                "alarm_transition": None,
            }
        ],
    }


def test_last_event_diagnostic_sensor_describes_validated_alarm_ids() -> None:
    coordinator = _coordinator()
    event = {"event_id": 8030, "zone_id": None, "area_id": 1}
    coordinator._last_event_identifiers = event
    coordinator._recent_event_identifiers = [
        {"event_id": 4002, "zone_id": None, "area_id": None},
        event,
    ]
    sensor = SpcLastEventDiagnosticSensor(coordinator)

    assert sensor.native_value == 8030
    attributes = sensor.extra_state_attributes
    assert attributes["event_description"] == "Wireless keypad panic alarm"
    assert attributes["event_origin"] == "wireless_keypad"
    assert attributes["alarm_type"] == "panic"
    assert attributes["alarm_transition"] == "trigger"
    assert attributes["recent_events"] == [
        {
            "event_id": 4002,
            "zone_id": None,
            "area_id": None,
            "area_name": None,
            "zone_name": None,
            "description": "User panic",
            "origin": "user",
            "alarm_type": "panic",
            "alarm_transition": "trigger",
        },
        {
            **event,
            "area_name": None,
            "zone_name": None,
            "description": "Wireless keypad panic alarm",
            "origin": "wireless_keypad",
            "alarm_type": "panic",
            "alarm_transition": "trigger",
        },
    ]
    # Diagnostic descriptions must not alter the original event history.
    assert coordinator._recent_event_identifiers[-1] == event


@pytest.mark.parametrize(
    ("event_id", "description"),
    [
        (1200, "Zone tamper [Alarm Zone]"),
        (1300, "Zone tamper restored [Alarm Zone]"),
        (1201, "Zone tamper [Entry / Exit]"),
        (1301, "Zone tamper restored [Entry / Exit]"),
        (1801, "Zone trouble [Entry / Exit]"),
        (1901, "Zone trouble restored [Entry / Exit]"),
        (1212, "Zone tamper [Unused Zone]"),
        (1312, "Zone tamper restored [Unused Zone]"),
        (1812, "Zone trouble [Unused Zone]"),
        (1912, "Zone trouble restored [Unused Zone]"),
        (1223, "Zone tamper [Glass Break]"),
        (1923, "Zone trouble restored [Glass Break]"),
        (5350, "X-BUS keypad fire alarm"),
        (5351, "X-BUS keypad fire restore"),
        (5352, "X-BUS keypad medical alarm"),
        (5353, "X-BUS keypad medical restore"),
        (8006, "Wireless device tamper"),
        (8007, "Wireless device tamper restore"),
        (8012, "Wireless device low battery"),
        (8013, "Wireless device battery restore"),
        (8014, "Wireless device fault"),
        (8015, "Wireless device fault restore"),
        (6002, "FlexC path down"),
        (6003, "FlexC path restored"),
        (6004, "ATS down"),
        (6005, "ATS restored"),
    ],
)
def test_last_event_diagnostic_sensor_extended_descriptions(
    event_id: int, description: str
) -> None:
    coordinator = _coordinator()
    event = {"event_id": event_id, "area_id": None, "zone_id": None}
    coordinator._last_event_identifiers = event
    coordinator._recent_event_identifiers = [event]

    attributes = SpcLastEventDiagnosticSensor(coordinator).extra_state_attributes

    assert attributes["event_description"] == description
    assert attributes["recent_events"] == [
        {
            **event,
            "area_name": None,
            "zone_name": None,
            "description": description,
            "origin": attributes["event_origin"],
            "alarm_type": attributes["alarm_type"],
            "alarm_transition": attributes["alarm_transition"],
        }
    ]


@pytest.mark.parametrize(
    ("event_id", "origin"),
    [
        (4002, "user"),
        (3523, "user"),
        (8030, "wireless_keypad"),
        (8028, "wireless_keypad"),
        (5348, "xbus_keypad"),
        (5352, "xbus_keypad"),
        (8012, "wireless_device"),
        (6002, "communication"),
        (7011, "configuration"),
        (9999, None),
    ],
)
def test_last_event_diagnostic_sensor_origin(event_id: int, origin: str | None) -> None:
    coordinator = _coordinator()
    event = {"event_id": event_id, "area_id": None, "zone_id": None}
    coordinator._last_event_identifiers = event
    coordinator._recent_event_identifiers = [event]

    attributes = SpcLastEventDiagnosticSensor(coordinator).extra_state_attributes

    assert attributes["event_origin"] == origin
    assert attributes["recent_events"] == [
        {
            **event,
            "area_name": None,
            "zone_name": None,
            "description": attributes["event_description"],
            "origin": origin,
            "alarm_type": attributes["alarm_type"],
            "alarm_transition": attributes["alarm_transition"],
        }
    ]


@pytest.mark.parametrize(
    ("event_id", "alarm_type", "transition"),
    [
        (4002, "panic", "trigger"),
        (4009, "medical", "trigger"),
        (4011, "hold_up", "trigger"),
        (3523, "hold_up", "confirmed"),
        (8026, "medical", "trigger"),
        (8027, "medical", "restore"),
        (8028, "fire", "trigger"),
        (8029, "fire", "restore"),
        (8030, "panic", "trigger"),
        (8031, "panic", "restore"),
        (5348, "panic", "trigger"),
        (5349, "panic", "restore"),
        (5350, "fire", "trigger"),
        (5351, "fire", "restore"),
        (5352, "medical", "trigger"),
        (5353, "medical", "restore"),
        (7011, None, None),
    ],
)
def test_last_event_alarm_classification(
    event_id: int, alarm_type: str | None, transition: str | None
) -> None:
    coordinator = _coordinator()
    event = {"event_id": event_id, "area_id": None, "zone_id": None}
    coordinator._last_event_identifiers = event
    coordinator._recent_event_identifiers = [event]

    attributes = SpcLastEventDiagnosticSensor(coordinator).extra_state_attributes

    assert attributes["alarm_type"] == alarm_type
    assert attributes["alarm_transition"] == transition
    assert attributes["recent_events"][0]["alarm_type"] == alarm_type
    assert attributes["recent_events"][0]["alarm_transition"] == transition


def test_panel_status_diagnostic_sensor() -> None:
    coordinator = _coordinator()
    sensor = SpcPanelStatusDiagnosticSensor(coordinator)
    assert sensor.native_value is None
    stamp = datetime(2026, 11, 26, tzinfo=UTC)
    coordinator.data.panel_status_at = stamp
    coordinator.data.system_alerts = {"network_fault": {"isolated": True}}
    coordinator.data.panel_ethernet = {"IP_ADDRESS": "192.0.2.10"}
    assert sensor.native_value == stamp
    assert sensor.extra_state_attributes == {
        "system_alerts": {"network_fault": {"isolated": True}},
        "ethernet": {"IP_ADDRESS": "192.0.2.10"},
    }
