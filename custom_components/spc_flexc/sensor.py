"""Sensor entities for the SPC FlexC integration."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
    UnitOfInformation,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_USER_ALIASES, DOMAIN
from .coordinator import SpcFlexCCoordinator
from .flexc.device import (
    build_door_device_info,
    build_xbus_device_info,
    migrate_xbus_registry_identity,
)
from .flexc.event_table import (
    FLEXC_EVENT_DESCRIPTIONS,
    FLEXC_ZONE_EVENT_TYPES,
    display_event_description,
)
from .models import AtpState, DoorState
from .user_names import display_user_name

__all__ = ["FLEXC_EVENT_DESCRIPTIONS", "FLEXC_ZONE_EVENT_TYPES", "async_setup_entry"]

DESCRIPTIONS = (
    SensorEntityDescription(
        key="battery_voltage",
        name="Battery voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    SensorEntityDescription(
        key="aux_voltage",
        name="Aux voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    SensorEntityDescription(
        key="aux_current",
        name="Aux current",
        native_unit_of_measurement=UnitOfElectricCurrent.MILLIAMPERE,
    ),
    SensorEntityDescription(
        key="ac_frequency",
        name="AC frequency",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
    ),
    # SPC_TIME minus Home Assistant's local time; spc_flexc.set_clock sets it.
    SensorEntityDescription(
        key="clock_offset",
        translation_key="clock_offset",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

# GET_ETHERNET_STATUS traffic counters. They start again from 0 when the panel
# restarts, which TOTAL_INCREASING treats as a reset. A wrap would count as a
# reset too, so the traffic between the last read and the wrap is lost.
ETHERNET_COUNTER_DESCRIPTIONS = (
    SensorEntityDescription(
        key="TX_PACKETS",
        translation_key="ethernet_tx_packets",
        native_unit_of_measurement="packets",
    ),
    SensorEntityDescription(
        key="TX_BYTES",
        translation_key="ethernet_tx_bytes",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
    ),
    SensorEntityDescription(
        key="RX_PACKETS",
        translation_key="ethernet_rx_packets",
        native_unit_of_measurement="packets",
    ),
    SensorEntityDescription(
        key="RX_BYTES",
        translation_key="ethernet_rx_bytes",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
    ),
)


ETHERNET_TOTAL_DESCRIPTIONS = tuple(
    replace(
        description,
        translation_key=f"{description.translation_key}_total",
    )
    for description in ETHERNET_COUNTER_DESCRIPTIONS
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator: SpcFlexCCoordinator = entry.runtime_data
    async_add_entities(
        [SpcPanelSensor(coordinator, description) for description in DESCRIPTIONS]
        + [
            SpcLastEventDiagnosticSensor(coordinator),
            SpcPirSlowReadDiagnosticSensor(coordinator),
            SpcPanelStatusDiagnosticSensor(coordinator),
            SpcUsersSensor(coordinator),
            SpcUserProfilesSensor(coordinator),
        ]
        + [
            SpcEthernetCounterSensor(coordinator, description)
            for description in ETHERNET_COUNTER_DESCRIPTIONS
        ]
        + [
            SpcEthernetTotalSensor(coordinator, description)
            for description in ETHERNET_TOTAL_DESCRIPTIONS
        ]
        + [
            SpcObservedBootSensor(coordinator),
            SpcObservedBootAgeSensor(coordinator),
        ]
    )
    known_ats: set[int] = set()
    known_atps: set[tuple[int, int]] = set()
    known_doors: set[int] = set()
    known_xbus: set[str] = set()

    def add_dynamic_entities() -> None:
        entities: list[SensorEntity] = []
        for ats_id, ats in coordinator.data.ats.items():
            if ats_id not in known_ats:
                known_ats.add(ats_id)
                entities.append(SpcAtsActivePathSensor(coordinator, ats_id))
            for atp_id in ats.atps:
                key = (ats_id, atp_id)
                if key in known_atps:
                    continue
                known_atps.add(key)
                entities.append(SpcAtpLastTxSensor(coordinator, ats_id, atp_id))

        for door_id in coordinator.data.doors:
            if door_id in known_doors:
                continue
            known_doors.add(door_id)
            entities.extend(
                (
                    SpcDoorStatusSensor(coordinator, door_id),
                    SpcDoorModeSensor(coordinator, door_id),
                    SpcDoorLastAccessSensor(coordinator, door_id),
                )
            )

        for device_id, device in coordinator.data.xbus_devices.items():
            if device_id in known_xbus:
                continue
            known_xbus.add(device_id)
            for suffix in ("aux_voltage", "aux_current", "diagnostics", "device_id"):
                migrate_xbus_registry_identity(coordinator, device_id, "sensor", suffix)
            if device.device_type in (2, 6):
                for suffix in ("input_count", "output_count"):
                    migrate_xbus_registry_identity(
                        coordinator, device_id, "sensor", suffix
                    )
            entities.extend(
                (
                    SpcXBusAuxVoltageSensor(coordinator, device_id),
                    SpcXBusAuxCurrentSensor(coordinator, device_id),
                    SpcXBusDiagnosticSensor(coordinator, device_id),
                    SpcXBusInventorySensor(
                        coordinator, device_id, "device_id", diagnostic=True
                    ),
                )
            )
            if device.device_type in (2, 6):
                entities.extend(
                    (
                        SpcXBusInventorySensor(coordinator, device_id, "input_count"),
                        SpcXBusInventorySensor(coordinator, device_id, "output_count"),
                    )
                )

        if entities:
            async_add_entities(entities)

    add_dynamic_entities()
    entry.async_on_unload(coordinator.async_add_listener(add_dynamic_entities))


# Origin is intentionally separate from alarm state: user-triggered panic
# events may not provide AREA_ID or a matching restore event.
def _flexc_event_origin(event_id: int) -> str | None:
    if event_id in (4002, 4009, 4011, 3523):
        return "user"
    if event_id in (8026, 8027, 8028, 8029, 8030, 8031):
        return "wireless_keypad"
    if event_id in (5348, 5349, 5350, 5351, 5352, 5353):
        return "xbus_keypad"
    if event_id in (8006, 8007, 8012, 8013, 8014, 8015):
        return "wireless_device"
    if event_id in (6002, 6003, 6004, 6005):
        return "communication"
    if event_id == 7011:
        return "configuration"
    return None


# Transient events are diagnostic observations, not latched alarm states.
FLEXC_ALARM_EVENTS: dict[int, tuple[str, str]] = {
    4002: ("panic", "trigger"),
    4009: ("medical", "trigger"),
    4011: ("hold_up", "trigger"),
    3523: ("hold_up", "confirmed"),
    8026: ("medical", "trigger"),
    8027: ("medical", "restore"),
    8028: ("fire", "trigger"),
    8029: ("fire", "restore"),
    8030: ("panic", "trigger"),
    8031: ("panic", "restore"),
    5348: ("panic", "trigger"),
    5349: ("panic", "restore"),
    5350: ("fire", "trigger"),
    5351: ("fire", "restore"),
    5352: ("medical", "trigger"),
    5353: ("medical", "restore"),
}


class SpcPirSlowReadDiagnosticSensor(
    CoordinatorEntity[SpcFlexCCoordinator], SensorEntity
):
    """Optional, rolling one-hour diagnostic history of slow PIR zone reads."""

    _attr_has_entity_name = True
    _attr_name = "PIR slow reads (1h)"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:timer-alert-outline"

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id(coordinator)}_pir_slow_reads_1h"
        self._attr_device_info = build_device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Expire rolling history even when no new slow readings arrive.
        self.async_on_remove(
            async_track_time_interval(
                self.hass,
                self._async_refresh_history,
                timedelta(minutes=1),
            )
        )

    async def _async_refresh_history(self, _now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> int:
        return self.coordinator.pir_slow_reads.snapshot()["count"]

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        snapshot = self.coordinator.pir_slow_reads.snapshot()
        return {
            "max_read_ms": snapshot["max_read_ms"],
            "slow_reads": snapshot["slow_reads"],
        }


class SpcLastEventDiagnosticSensor(
    CoordinatorEntity[SpcFlexCCoordinator], SensorEntity
):
    """Expose bounded FlexC event identifiers without verbose INFO logging."""

    _attr_has_entity_name = True
    _attr_name = "Last FlexC event ID"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id(coordinator)}_last_flexc_event_id"
        self._attr_device_info = build_device_info(coordinator)

    @property
    def native_value(self) -> int | None:
        last = getattr(self.coordinator, "_last_event_identifiers", None)
        return last["event_id"] if last is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        last = getattr(self.coordinator, "_last_event_identifiers", None)
        if last is None:
            return {"recent_events": []}
        alarm = FLEXC_ALARM_EVENTS.get(last["event_id"])
        return {
            "area_id": last["area_id"],
            "zone_id": last["zone_id"],
            "event_description": display_event_description(last["event_id"]),
            "event_origin": _flexc_event_origin(last["event_id"]),
            "alarm_type": alarm[0] if alarm else None,
            "alarm_transition": alarm[1] if alarm else None,
            "recent_events": [
                {
                    "area_name": (
                        self.coordinator.data.areas[event["area_id"]].name
                        if event["area_id"] in self.coordinator.data.areas
                        else None
                    ),
                    "zone_name": (
                        self.coordinator.data.zones[event["zone_id"]].name
                        if event["zone_id"] in self.coordinator.data.zones
                        else None
                    ),
                    **event,
                    "description": display_event_description(event["event_id"]),
                    "origin": _flexc_event_origin(event["event_id"]),
                    "alarm_type": FLEXC_ALARM_EVENTS.get(
                        event["event_id"], (None, None)
                    )[0],
                    "alarm_transition": FLEXC_ALARM_EVENTS.get(
                        event["event_id"], (None, None)
                    )[1],
                }
                for event in getattr(self.coordinator, "_recent_event_identifiers", [])
            ],
        }


class SpcPanelStatusDiagnosticSensor(
    CoordinatorEntity[SpcFlexCCoordinator], SensorEntity
):
    """Expose the latest successful read-only panel status snapshot."""

    _attr_has_entity_name = True
    _attr_name = "Panel status diagnostics"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id(coordinator)}_panel_status_diagnostics"
        self._attr_device_info = build_device_info(coordinator)

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.data.panel_status_at

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            "system_alerts": self.coordinator.data.system_alerts,
            "ethernet": self.coordinator.data.panel_ethernet,
        }


class SpcEthernetCounterSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    """One Ethernet traffic counter of the panel."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = True
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(
        self, coordinator: SpcFlexCCoordinator, description: SensorEntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id(coordinator)}_{description.translation_key}"
        self._attr_device_info = build_device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Only enabled sensors get here, so the counters are read only while
        # one of them is enabled.
        self.async_on_remove(self.coordinator.register_ethernet_counter_listener())

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.entity_description.key in self.coordinator.data.ethernet_counters
        )

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.ethernet_counters.get(self.entity_description.key)


class SpcEthernetTotalSensor(SpcEthernetCounterSensor):
    """Estimated cumulative traffic, separate from the panel's raw counters."""

    @property
    def available(self) -> bool:
        return (
            self.coordinator.last_update_success
            and self.entity_description.key in self.coordinator.data.ethernet_totals
        )

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.ethernet_totals.get(self.entity_description.key)


class SpcObservedBootSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    """Timestamp of the latest dated boot event actually observed."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = True
    _attr_translation_key = "last_observed_boot"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id(coordinator)}_{self._attr_translation_key}"
        self._attr_device_info = build_device_info(coordinator)

    @property
    def native_value(self) -> datetime | int | None:
        return self.coordinator._ethernet_history.last_boot


class SpcObservedBootAgeSensor(SpcObservedBootSensor):
    """Elapsed time since the observed boot, not a native uptime counter."""

    _attr_translation_key = "observed_boot_age"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    @property
    def native_value(self) -> int | None:
        boot = self.coordinator._ethernet_history.last_boot
        if boot is None:
            return None
        elapsed = (datetime.now(UTC) - boot).total_seconds()
        return int(elapsed) if elapsed >= 0 else None


class SpcUsersSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    """Number of panel users, with the users as attributes; disabled by default.

    No PIN, card number or web password is ever read into the integration.
    The list still holds names and validity dates, so it is kept out of the
    recorder, and the users are read only while this sensor is enabled.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "users"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _unrecorded_attributes = frozenset({"users", "last_read", "stale"})

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id(coordinator)}_users"
        self._attr_device_info = build_device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Only enabled sensors get here, so the users are read only while
        # this sensor is enabled.
        self.async_on_remove(self.coordinator.register_configuration_listener("users"))

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.configuration_known("users")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.users)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            **self.coordinator.configuration_freshness("users"),
            "users": [
                {
                    "user_id": user.user_id,
                    "name": user.name,
                    "profiles": list(user.profiles),
                    "valid_from": _iso_date(user.valid_from),
                    "valid_until": _iso_date(user.valid_until),
                    "has_card": user.has_card,
                    "language": user.language,
                }
                for user in sorted(
                    self.coordinator.data.users.values(), key=lambda u: u.user_id
                )
            ],
        }


class SpcUserProfilesSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    """Number of user profiles, with the profiles as attributes."""

    _attr_has_entity_name = True
    _attr_translation_key = "user_profiles"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # Off by default, so an upgrade sends no new reads until it is enabled.
    _attr_entity_registry_enabled_default = False
    _unrecorded_attributes = frozenset({"profiles", "last_read", "stale"})

    def __init__(self, coordinator: SpcFlexCCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id(coordinator)}_user_profiles"
        self._attr_device_info = build_device_info(coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The profiles are read again only while this sensor is enabled.
        self.async_on_remove(
            self.coordinator.register_configuration_listener("user_profiles")
        )

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.configuration_known(
            "user_profiles"
        )

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.user_profiles)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            **self.coordinator.configuration_freshness("user_profiles"),
            "profiles": [
                {
                    "profile_id": profile.profile_id,
                    "name": profile.name,
                    "areas": list(profile.areas),
                    "calendar": profile.calendar or None,
                    "doors": list(profile.doors),
                }
                for profile in sorted(
                    self.coordinator.data.user_profiles.values(),
                    key=lambda p: p.profile_id,
                )
            ],
        }


def _iso_date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


class SpcPanelSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SpcFlexCCoordinator, description: SensorEntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id(coordinator)}_{description.key}"
        self._attr_device_info = build_device_info(coordinator)

    @property
    def native_value(self) -> float | None:
        return getattr(self.coordinator.data.panel, self.entity_description.key)


def build_device_info(coordinator: SpcFlexCCoordinator) -> DeviceInfo:
    panel = coordinator.data.panel
    serial = panel.serial_number or coordinator.entry.entry_id
    name = panel.installation_name or "SPC"
    model = f"SPC{panel.spc_variant}" if panel.spc_variant else panel.spc_type or "SPC"
    return DeviceInfo(
        identifiers={(DOMAIN, str(serial))},
        name=name,
        manufacturer="Vanderbilt",
        model=model,
        serial_number=str(serial),
        sw_version=panel.firmware_version,
        hw_version=panel.hardware_version,
        configuration_url=f"http://{coordinator.entry.data[CONF_HOST]}",
    )


def entry_id(coordinator: SpcFlexCCoordinator) -> str:
    return coordinator.entry.entry_id


class SpcAtsActivePathSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SpcFlexCCoordinator, ats_id: int) -> None:
        super().__init__(coordinator)
        self.ats_id = ats_id
        ats = coordinator.data.ats[ats_id]
        self._attr_name = f"{ats.name or f'ATS {ats_id}'} active path"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_ats_{ats_id}_active_path"
        self._attr_device_info = build_device_info(coordinator)

    @property
    def available(self) -> bool:
        return self.ats_id in self.coordinator.data.ats

    @property
    def native_value(self) -> str | None:
        ats = self.coordinator.data.ats.get(self.ats_id)
        if ats is None:
            return None
        for atp in ats.atps.values():
            if atp.active is True:
                return atp.name or f"ATP {atp.atp_id}"
        return None


class SpcAtpLastTxSensor(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(
        self, coordinator: SpcFlexCCoordinator, ats_id: int, atp_id: int
    ) -> None:
        super().__init__(coordinator)
        self.ats_id = ats_id
        self.atp_id = atp_id
        atp = coordinator.data.ats[ats_id].atps[atp_id]
        self._attr_name = f"{atp.name or f'ATP {atp_id}'} last TX successful"
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_ats_{ats_id}_atp_{atp_id}_last_tx_ok"
        )
        self._attr_device_info = build_device_info(coordinator)

    def _atp(self) -> AtpState | None:
        ats = self.coordinator.data.ats.get(self.ats_id)
        return None if ats is None else ats.atps.get(self.atp_id)

    @property
    def available(self) -> bool:
        return self._atp() is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        atp = self._atp()
        return {"atp_sequence_id": atp.sequence_id} if atp else {}

    @property
    def native_value(self) -> datetime | None:
        atp = self._atp()
        return None if atp is None else atp.last_tx_ok_timestamp


class SpcDoorSensorBase(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SpcFlexCCoordinator, door_id: int) -> None:
        super().__init__(coordinator)
        self.door_id = door_id
        self._attr_device_info = build_door_device_info(coordinator, door_id)

    def _door(self) -> DoorState | None:
        return self.coordinator.data.doors.get(self.door_id)

    @property
    def available(self) -> bool:
        return self._door() is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        door = self._door()
        if door is None:
            return {}
        return {
            "door_id": door.door_id,
            "zone_id": door.zone_id,
            "zone_name": door.zone_name,
            "area_id": door.area_id,
            "area_name": door.area_name,
            "area_side_1": door.area_side_1,
            "area_side_1_name": door.area_side_1_name,
            "dps_input": door.dps_input,
            "drs_input": door.drs_input,
            "reader1_format": door.reader1_format,
            "reader2_format": door.reader2_format,
            "entry_exit": door.entry_exit,
            "normal_allowed": door.normal_allowed,
            "lock_allowed": door.lock_allowed,
            "raw_status": door.status,
            "raw_mode": door.mode,
        }


class SpcDoorStatusSensor(SpcDoorSensorBase):
    def __init__(self, coordinator: SpcFlexCCoordinator, door_id: int) -> None:
        super().__init__(coordinator, door_id)
        self._attr_name = "Status"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_door_{door_id}_status"

    @property
    def native_value(self) -> int | None:
        door = self._door()
        return None if door is None else door.status


class SpcDoorModeSensor(SpcDoorSensorBase):
    def __init__(self, coordinator: SpcFlexCCoordinator, door_id: int) -> None:
        super().__init__(coordinator, door_id)
        self._attr_name = "Mode"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_door_{door_id}_mode"

    @property
    def native_value(self) -> int | None:
        door = self._door()
        return None if door is None else door.mode


# The panel's access events for a door (event table names).
DOOR_ACCESS_STATES = {
    3000: "entry_granted",
    3001: "entry_denied",
    3002: "exit_granted",
    3003: "exit_denied",
}


class SpcDoorLastAccessSensor(SpcDoorSensorBase):
    """The door's last observed access event (3000-3003).

    The event ID, receipt timestamp and optional SPC user number are restored
    after a restart. The display name is resolved from current user aliases;
    the panel's user name and card data are not kept. Events missed while
    Home Assistant was offline are not backfilled.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_translation_key = "door_last_access"

    def __init__(self, coordinator: SpcFlexCCoordinator, door_id: int) -> None:
        super().__init__(coordinator, door_id)
        self._attr_options = list(DOOR_ACCESS_STATES.values())
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_door_{door_id}_last_access"
        )

    @property
    def native_value(self) -> str | None:
        door = self._door()
        if door is None or door.last_access_event is None:
            return None
        return DOOR_ACCESS_STATES.get(door.last_access_event)

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        door = self._door()
        if door is None:
            return {}
        return {
            "event_id": door.last_access_event,
            "received_at": None
            if door.last_access_at is None
            else door.last_access_at.isoformat(),
            "user_id": door.last_access_user_id,
            "user_display_name": None
            if door.last_access_user_id is None
            else display_user_name(
                door.last_access_user_id,
                None,
                self.coordinator.entry.options.get(CONF_USER_ALIASES, {}),
            ),
        }


class SpcXBusSensorBase(CoordinatorEntity[SpcFlexCCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SpcFlexCCoordinator, serial_number: str) -> None:
        super().__init__(coordinator)
        self.serial_number = serial_number
        self._attr_device_info = build_xbus_device_info(coordinator, serial_number)

    @property
    def available(self) -> bool:
        return self.serial_number in self.coordinator.data.xbus_devices


class SpcXBusAuxVoltageSensor(SpcXBusSensorBase):
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 1
    _attr_translation_key = "xbus_aux_voltage"

    def __init__(self, coordinator: SpcFlexCCoordinator, serial_number: str) -> None:
        super().__init__(coordinator, serial_number)
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_xbus_{serial_number}_aux_voltage"
        )

    @property
    def native_value(self) -> float | None:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        return None if device is None else device.aux_voltage


class SpcXBusAuxCurrentSensor(SpcXBusSensorBase):
    _attr_device_class = SensorDeviceClass.CURRENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.MILLIAMPERE
    _attr_translation_key = "xbus_aux_current"

    def __init__(self, coordinator: SpcFlexCCoordinator, serial_number: str) -> None:
        super().__init__(coordinator, serial_number)
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_xbus_{serial_number}_aux_current"
        )

    @property
    def native_value(self) -> float | None:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        return None if device is None else device.aux_current


class SpcXBusDiagnosticSensor(SpcXBusSensorBase):
    _attr_translation_key = "xbus_diagnostics"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SpcFlexCCoordinator, serial_number: str) -> None:
        super().__init__(coordinator, serial_number)
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_xbus_{serial_number}_diagnostics"
        )

    @property
    def native_value(self) -> str | None:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        return None if device is None else device.status_raw

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        if device is None:
            return {}
        return {
            "xbus_device_id": device.device_id,
            "name": device.name,
            "serial_number": device.serial_number,
            "device_type": device.device_type,
            "hardware_id": device.hardware_id,
            "input_count": device.input_count,
            "output_count": device.output_count,
            "version": device.version,
            "rf_type": device.rf_type,
            "rf_version": device.rf_version,
            "reader_type": device.reader_type,
            "position_1": device.position_1,
            "position_2": device.position_2,
            "psu_type": device.psu_type,
            "sia_address": device.sia_address,
            "status_raw": device.status_raw,
            "input_raw": device.input_raw,
            "alert_raw": device.alert_raw,
            "inhibit_raw": device.inhibit_raw,
            "isolate_raw": device.isolate_raw,
        }


class SpcXBusInventorySensor(SpcXBusSensorBase):
    """Expose a small validated X-BUS inventory field."""

    def __init__(
        self,
        coordinator: SpcFlexCCoordinator,
        serial_number: str,
        field: str,
        *,
        diagnostic: bool = False,
    ) -> None:
        super().__init__(coordinator, serial_number)
        self.field = field
        self._attr_translation_key = f"xbus_{field}"
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_xbus_{serial_number}_{field}"
        )
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> int | None:
        device = self.coordinator.data.xbus_devices.get(self.serial_number)
        return None if device is None else getattr(device, self.field)
