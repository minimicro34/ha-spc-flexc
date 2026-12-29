"""Binary sensor entities for the SPC FlexC integration."""

import asyncio

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    SPC_ZONE_TYPES,
    XBUS_TAMPER_INHIBIT_MASK,
    XBUS_TAMPER_INPUT_MASK,
    XBUS_TAMPER_ISOLATE_MASK,
)
from .coordinator import SpcFlexCCoordinator
from .flexc.device import (
    build_area_device_info,
    build_door_device_info,
    build_panel_device_info,
    build_xbus_device_info,
    migrate_xbus_registry_identity,
)
from .models import DoorState

ZONE_ACTIVITY_PULSE_SECONDS = 2.0

PANEL = (
    BinarySensorEntityDescription(key="internal_bells", name="Internal bells"),
    BinarySensorEntityDescription(key="external_bells", name="External bells"),
    BinarySensorEntityDescription(key="engineer_mode", name="Engineer mode"),
)

FAULTS = (
    BinarySensorEntityDescription(key="mains_fault", name="230 V mains fault"),
    BinarySensorEntityDescription(key="battery_fault", name="Panel battery fault"),
    BinarySensorEntityDescription(key="panel_tamper", name="Panel tamper"),
    BinarySensorEntityDescription(key="modem_1_fault", translation_key="modem_1_fault"),
    BinarySensorEntityDescription(
        key="modem_1_line_fault", translation_key="modem_1_line_fault"
    ),
    BinarySensorEntityDescription(key="modem_2_fault", translation_key="modem_2_fault"),
    BinarySensorEntityDescription(
        key="modem_2_line_fault", translation_key="modem_2_line_fault"
    ),
    BinarySensorEntityDescription(key="rf_jamming", name="RF jamming"),
    BinarySensorEntityDescription(key="xbus_mains_fault", name="X-BUS mains fault"),
    BinarySensorEntityDescription(key="xbus_battery_fault", name="X-BUS battery fault"),
    BinarySensorEntityDescription(key="psu_fault", translation_key="psu_fault"),
    BinarySensorEntityDescription(
        key="aux_fuse_fault", translation_key="aux_fuse_fault"
    ),
    BinarySensorEntityDescription(
        key="external_bell_fuse_fault", translation_key="external_bell_fuse_fault"
    ),
    BinarySensorEntityDescription(
        key="internal_bell_fuse_fault", translation_key="internal_bell_fuse_fault"
    ),
    BinarySensorEntityDescription(key="bell_tamper", translation_key="bell_tamper"),
    BinarySensorEntityDescription(key="aux_tamper_1", translation_key="aux_tamper_1"),
    BinarySensorEntityDescription(key="aux_tamper_2", translation_key="aux_tamper_2"),
    BinarySensorEntityDescription(
        key="antenna_tamper", translation_key="antenna_tamper"
    ),
    BinarySensorEntityDescription(
        key="panel_rf_jamming", translation_key="panel_rf_jamming"
    ),
    BinarySensorEntityDescription(
        key="xbus_cable_fault", translation_key="xbus_cable_fault"
    ),
)


class SpcBinary(CoordinatorEntity, BinarySensorEntity):
    """Represent a standard SPC binary state."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(self, coordinator, description, section):
        super().__init__(coordinator)
        self.entity_description = description
        self.section = section
        if section == "faults":
            self._attr_device_class = BinarySensorDeviceClass.PROBLEM
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = build_panel_device_info(coordinator)

    @property
    def is_on(self) -> bool | None:
        """Return the binary sensor state."""
        section = getattr(self.coordinator.data, self.section)
        return getattr(section, self.entity_description.key)


class SpcAtpFaultSensor(CoordinatorEntity[SpcFlexCCoordinator], BinarySensorEntity):
    """Represent the last known FlexC ATP fault state."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: SpcFlexCCoordinator, ats_id: int, atp_id: int
    ) -> None:
        super().__init__(coordinator)
        self.ats_id = ats_id
        self.atp_id = atp_id
        atp = coordinator.data.ats[ats_id].atps[atp_id]
        self._attr_name = f"{atp.name or f'ATP {atp_id}'} fault"
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_ats_{ats_id}_atp_{atp_id}_fault"
        )
        self._attr_device_info = build_panel_device_info(coordinator)

    @property
    def is_on(self) -> bool | None:
        ats = self.coordinator.data.ats.get(self.ats_id)
        if ats is None:
            return None
        atp = ats.atps.get(self.atp_id)
        return None if atp is None else atp.fault

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        ats = self.coordinator.data.ats.get(self.ats_id)
        atp = ats.atps.get(self.atp_id) if ats else None
        return {"atp_sequence_id": atp.sequence_id} if atp else {}

    @property
    def available(self) -> bool:
        ats = self.coordinator.data.ats.get(self.ats_id)
        return ats is not None and self.atp_id in ats.atps


class SpcFlexCConnectionSensor(
    CoordinatorEntity[SpcFlexCCoordinator], BinarySensorEntity
):
    """FlexC connection availability."""

    _attr_name = "FlexC connection"
    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_flexc_connection"
        self._attr_device_info = build_panel_device_info(coordinator)

    @property
    def is_on(self) -> bool:
        return bool(
            self.coordinator.last_update_success and self.coordinator.client.connected
        )


def zone_device_class(zone_type: int | None) -> BinarySensorDeviceClass | None:
    """Return the Home Assistant device class for an SPC zone type."""
    if zone_type in (0, 2):
        return BinarySensorDeviceClass.MOTION
    if zone_type in (1, 30):
        return BinarySensorDeviceClass.OPENING
    if zone_type == 3:
        return BinarySensorDeviceClass.SMOKE
    if zone_type == 4:
        return BinarySensorDeviceClass.DOOR
    if zone_type == 8:
        return BinarySensorDeviceClass.TAMPER
    if zone_type in (15, 19, 20):
        return BinarySensorDeviceClass.PROBLEM
    if zone_type == 23:
        return BinarySensorDeviceClass.VIBRATION
    if zone_type == 24:
        return BinarySensorDeviceClass.MOISTURE
    if zone_type == 25:
        return BinarySensorDeviceClass.HEAT
    if zone_type in (27, 29):
        return BinarySensorDeviceClass.GAS
    return None


class SpcZoneDiagnosticBinarySensor(
    CoordinatorEntity[SpcFlexCCoordinator], BinarySensorEntity
):
    """Zone alarm diagnostics independent from the physical zone input."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: SpcFlexCCoordinator, zone_id: int, kind: str
    ) -> None:
        super().__init__(coordinator)
        self.zone_id = zone_id
        self.kind = kind
        zone = coordinator.data.zones[zone_id]
        self._attr_name = f"{zone.name or f'Zone {zone_id}'} {kind}"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_zone_{zone_id}_{kind}"
        self._attr_device_class = (
            BinarySensorDeviceClass.TAMPER
            if kind == "tamper"
            else BinarySensorDeviceClass.PROBLEM
        )
        if zone.area_id is not None and zone.area_id in coordinator.data.areas:
            self._attr_device_info = build_area_device_info(coordinator, zone.area_id)
        else:
            self._attr_device_info = build_panel_device_info(coordinator)

    @property
    def is_on(self) -> bool | None:
        zone = self.coordinator.data.zones.get(self.zone_id)
        if zone is None:
            return None
        return zone.event_tamper if self.kind == "tamper" else zone.event_trouble

    @property
    def available(self) -> bool:
        return self.zone_id in self.coordinator.data.zones

    @property
    def extra_state_attributes(self) -> dict:
        zone = self.coordinator.data.zones.get(self.zone_id)
        return {
            "zone_id": self.zone_id,
            "area_id": zone.area_id if zone else None,
            "diagnostic_kind": self.kind,
        }


class SpcZoneBinarySensor(CoordinatorEntity[SpcFlexCCoordinator], BinarySensorEntity):
    """Represent the live state of an SPC zone."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SpcFlexCCoordinator, zone_id: int) -> None:
        super().__init__(coordinator)
        self.zone_id = zone_id
        self._activity_pulse_active = False
        self._activity_pulse_handle: asyncio.TimerHandle | None = None
        self._last_actuations: int | None = None
        zone = coordinator.data.zones[zone_id]
        self._attr_device_class = zone_device_class(zone.zone_type)
        self._attr_name = zone.name or f"Zone {zone_id}"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_zone_{zone_id}_motion"
        if zone.area_id is not None and zone.area_id in coordinator.data.areas:
            self._attr_device_info = build_area_device_info(coordinator, zone.area_id)
        else:
            self._attr_device_info = build_panel_device_info(coordinator)

    @property
    def is_on(self) -> bool | None:
        zone = self.coordinator.data.zones.get(self.zone_id)
        if zone is None:
            return None
        # FlexC LOGIC_INPUT is not boolean: 3 denotes a disconnected input
        # on a tampered zone, not PIR motion. Unknown values must not be
        # reported as movement until their meaning is validated.
        if zone.logic_input == 1:
            return True
        if zone.logic_input == 0:
            return self._activity_pulse_active
        if zone.logic_input == 3 and zone.event_tamper is True:
            return False
        return None

    @property
    def available(self) -> bool:
        return self.zone_id in self.coordinator.data.zones

    @property
    def extra_state_attributes(self) -> dict:
        zone = self.coordinator.data.zones.get(self.zone_id)
        if zone is None:
            return {}
        area = (
            self.coordinator.data.areas.get(zone.area_id)
            if zone.area_id is not None
            else None
        )
        intrusion_active = (
            zone.zone_id in area.active_alarm_zones if area is not None else False
        )
        intrusion_triggered = (
            zone.zone_id in area.triggered_alarm_zones if area is not None else False
        )
        return {
            "zone_id": zone.zone_id,
            "area_id": zone.area_id,
            "intrusion_active": intrusion_active,
            "intrusion_triggered": intrusion_triggered,
            "spc_zone_type": SPC_ZONE_TYPES.get(zone.zone_type)
            if zone.zone_type is not None
            else None,
            "logic_input": zone.logic_input,
            "status": zone.status,
            "proc_state": zone.proc_state,
            "alarm_state": zone.alarm_state,
            "inhibited": zone.inhibited,
            "isolated": zone.isolated,
            "actuations_since_last_read": zone.actuations_since_last_read,
            "event_tamper": zone.event_tamper,
            "event_trouble": zone.event_trouble,
            "last_event": zone.last_event,
        }

    def _handle_coordinator_update(self) -> None:
        zone = self.coordinator.data.zones.get(self.zone_id)
        if zone is not None:
            actuations = zone.actuations_since_last_read
            # The counter is a fallback for motion missed by polling, not a
            # second activation after a live 2100/2101 event. A repeated
            # coordinator update must never replay the same counter value.
            has_live_events = (
                self.coordinator._pir_event_generation.get(self.zone_id, 0) > 0
            )
            if has_live_events or zone.logic_input != 0:
                if self._activity_pulse_handle is not None:
                    self._activity_pulse_handle.cancel()
                    self._activity_pulse_handle = None
                self._activity_pulse_active = False
            elif (
                self._attr_device_class == BinarySensorDeviceClass.MOTION
                and actuations is not None
                and actuations > 0
                and actuations != self._last_actuations
            ):
                self._start_activity_pulse()
            self._last_actuations = actuations
        super()._handle_coordinator_update()

    def _start_activity_pulse(self) -> None:
        self._activity_pulse_active = True
        if self._activity_pulse_handle is not None:
            self._activity_pulse_handle.cancel()
        self._activity_pulse_handle = asyncio.get_running_loop().call_later(
            ZONE_ACTIVITY_PULSE_SECONDS, self._end_activity_pulse
        )

    def _end_activity_pulse(self) -> None:
        self._activity_pulse_handle = None
        self._activity_pulse_active = False
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._activity_pulse_handle is not None:
            self._activity_pulse_handle.cancel()
            self._activity_pulse_handle = None
        await super().async_will_remove_from_hass()


def _xbus_mask_state(raw_value: str | None, mask: int) -> bool | None:
    """Return a validated X-BUS bit state from a hexadecimal status field."""
    if raw_value is None:
        return None
    try:
        return bool(int(raw_value, 16) & mask)
    except ValueError:
        return None


class SpcXBusDeviceBinarySensor(
    CoordinatorEntity[SpcFlexCCoordinator], BinarySensorEntity
):
    """Represent a validated X-BUS tamper state."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SpcFlexCCoordinator, serial_number: str, state_key: str
    ) -> None:
        super().__init__(coordinator)
        self.serial_number = serial_number
        self.state_key = state_key
        self._attr_translation_key = f"xbus_{state_key}"
        if state_key == "tamper_fault":
            self._attr_device_class = BinarySensorDeviceClass.PROBLEM
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_xbus_{serial_number}_{state_key}"
        )
        self._attr_device_info = build_xbus_device_info(coordinator, serial_number)

    @property
    def is_on(self) -> bool | None:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        if device is None:
            return None
        event_state = getattr(device, self.state_key)
        if event_state is not None:
            return event_state
        if self.state_key == "tamper_fault":
            return _xbus_mask_state(device.input_raw, XBUS_TAMPER_INPUT_MASK)
        if self.state_key == "tamper_inhibited":
            return _xbus_mask_state(device.inhibit_raw, XBUS_TAMPER_INHIBIT_MASK)
        if self.state_key == "tamper_isolated":
            return _xbus_mask_state(device.isolate_raw, XBUS_TAMPER_ISOLATE_MASK)
        return None

    @property
    def available(self) -> bool:
        return self.serial_number in self.coordinator.data.xbus_devices

    @property
    def extra_state_attributes(self) -> dict:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        if device is None:
            return {}
        return {
            "xbus_device_id": device.device_id,
            "xbus_device_name": device.name,
            "serial_number": device.serial_number,
            "device_type": device.device_type,
            "hardware_id": device.hardware_id,
            "version": device.version,
            "status_raw": device.status_raw,
            "aux_voltage": device.aux_voltage,
            "aux_current": device.aux_current,
            "input_raw": device.input_raw,
            "alert_raw": device.alert_raw,
            "inhibit_raw": device.inhibit_raw,
            "isolate_raw": device.isolate_raw,
            "sia_address": device.sia_address,
            "tamper_fault": device.tamper_fault,
            "tamper_inhibited": _xbus_mask_state(
                device.inhibit_raw, XBUS_TAMPER_INHIBIT_MASK
            ),
            "tamper_isolated": device.tamper_isolated,
            "last_event": device.last_event,
        }


class SpcDoorBinarySensorBase(
    CoordinatorEntity[SpcFlexCCoordinator], BinarySensorEntity
):
    """One door's binary sensor, on the door's device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SpcFlexCCoordinator, door_id: int, key: str
    ) -> None:
        super().__init__(coordinator)
        self.door_id = door_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.entry.entry_id}_door_{door_id}_{key}"
        self._attr_device_info = build_door_device_info(coordinator, door_id)

    def _door(self) -> DoorState | None:
        return self.coordinator.data.doors.get(self.door_id)

    @property
    def available(self) -> bool:
        """Known door and a live FlexC connection.

        These are live inputs: while the connection is down the last value
        would be stale, so the entity is unavailable instead.
        """
        return (
            self._door() is not None
            and self.coordinator.last_update_success
            and self.coordinator.client.connected
        )


class SpcDoorOpenSensor(SpcDoorBinarySensorBase):
    """The door position: on when the door is open.

    From ``DPS_INPUT`` and the contact type in the door configuration (on a
    normally-open contact an open contact means a closed door). While the
    contact type is unknown, only events 3010/3011 give the position.
    ``dps_input`` stays the panel's raw value.
    """

    _attr_device_class = BinarySensorDeviceClass.DOOR

    def __init__(self, coordinator: SpcFlexCCoordinator, door_id: int) -> None:
        super().__init__(coordinator, door_id, "door_open")

    @property
    def is_on(self) -> bool | None:
        door = self._door()
        return None if door is None else door.door_is_open

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        door = self._door()
        if door is None:
            return {}
        return {
            "dps_input": door.dps_input,
            "normally_open": door.dps_normally_open,
        }


class SpcDoorExitButtonSensor(SpcDoorBinarySensorBase):
    """The exit button (DRS): on while it is pressed.

    Pressed means ``DRS_INPUT`` differs from the button's rest state in the
    door configuration. Unknown until the configuration is read, and
    unavailable on a door configured to ignore its exit button.
    ``drs_input`` stays the panel's raw value.
    """

    def __init__(self, coordinator: SpcFlexCCoordinator, door_id: int) -> None:
        super().__init__(coordinator, door_id, "door_exit_button")

    @property
    def available(self) -> bool:
        door = self._door()
        return super().available and door is not None and not door.drs_ignored

    @property
    def is_on(self) -> bool | None:
        door = self._door()
        return None if door is None else door.exit_button_pressed

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        door = self._door()
        if door is None:
            return {}
        return {
            "drs_input": door.drs_input,
            "normally_open": door.drs_normally_open,
        }


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up SPC FlexC binary sensors."""
    coordinator: SpcFlexCCoordinator = entry.runtime_data
    async_add_entities(
        [SpcBinary(coordinator, description, "panel") for description in PANEL]
        + [SpcBinary(coordinator, description, "faults") for description in FAULTS]
        + [SpcFlexCConnectionSensor(coordinator)]
    )
    known_atps: set[tuple[int, int]] = set()
    known_zones: set[int] = set()
    known_xbus_entities: set[tuple[str, str]] = set()

    def add_zone_entities() -> None:
        entities: list[BinarySensorEntity] = []
        for zone_id in coordinator.data.zones:
            if zone_id in known_zones:
                continue
            known_zones.add(zone_id)
            entities.append(SpcZoneBinarySensor(coordinator, zone_id))
            entities.append(
                SpcZoneDiagnosticBinarySensor(coordinator, zone_id, "tamper")
            )
            entities.append(
                SpcZoneDiagnosticBinarySensor(coordinator, zone_id, "trouble")
            )
        if entities:
            async_add_entities(entities)

    def add_atp_entities() -> None:
        entities: list[BinarySensorEntity] = []
        for ats_id, ats in coordinator.data.ats.items():
            for atp_id in ats.atps:
                key = (ats_id, atp_id)
                if key in known_atps:
                    continue
                known_atps.add(key)
                entities.append(SpcAtpFaultSensor(coordinator, ats_id, atp_id))
        if entities:
            async_add_entities(entities)

    def add_xbus_entities() -> None:
        entities: list[BinarySensorEntity] = []
        for serial_number in coordinator.data.xbus_devices:
            for state_key in ("tamper_fault", "tamper_inhibited", "tamper_isolated"):
                key = (serial_number, state_key)
                if key in known_xbus_entities:
                    continue
                known_xbus_entities.add(key)
                migrate_xbus_registry_identity(
                    coordinator, serial_number, "binary_sensor", state_key
                )
                entities.append(
                    SpcXBusDeviceBinarySensor(coordinator, serial_number, state_key)
                )
        if entities:
            async_add_entities(entities)

    known_doors: set[int] = set()

    def add_door_entities() -> None:
        entities: list[BinarySensorEntity] = []
        for door_id in coordinator.data.doors:
            if door_id in known_doors:
                continue
            known_doors.add(door_id)
            # Both are created at once; the door configuration is read later,
            # and the exit button becomes unavailable if the door ignores it.
            entities.append(SpcDoorOpenSensor(coordinator, door_id))
            entities.append(SpcDoorExitButtonSensor(coordinator, door_id))
        if entities:
            async_add_entities(entities)

    add_atp_entities()
    add_zone_entities()
    add_xbus_entities()
    add_door_entities()

    def coordinator_updated() -> None:
        add_atp_entities()
        add_zone_entities()
        add_xbus_entities()
        add_door_entities()

    entry.async_on_unload(coordinator.async_add_listener(coordinator_updated))
