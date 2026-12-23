"""State models for the SPC FlexC integration."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .flexc.calendars import SpcCalendar, SpcCalendarException
from .flexc.profiles import SpcUserProfile
from .flexc.users import SpcUser


@dataclass
class AreaState:
    """Last known SPC area state."""

    area_id: int
    name: str | None = None
    mode: int | None = None
    partset_a_enabled: bool | None = None
    partset_b_enabled: bool | None = None
    last_set_time: datetime | None = None
    last_set_user_id: int | None = None
    last_set_user_name: str | None = None
    last_unset_time: datetime | None = None
    last_unset_user_id: int | None = None
    last_unset_user_name: str | None = None
    # Event history, including partial arm, distinct from SPC status fields.
    last_arm_time: datetime | None = None
    last_arm_user_id: int | None = None
    last_arm_user_name: str | None = None
    last_arm_user_display_name: str | None = None
    last_disarm_time: datetime | None = None
    last_disarm_user_id: int | None = None
    last_disarm_user_name: str | None = None
    last_disarm_user_display_name: str | None = None
    last_alarm: datetime | None = None
    internal_bells: bool | None = None
    external_bells: bool | None = None
    active_alarm_zones: set[int] = field(default_factory=set)
    triggered_alarm_zones: set[int] = field(default_factory=set)
    alarm_event_active: bool = False
    raw: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime | None = None


@dataclass
class AtpState:
    """Last known FlexC ATP state."""

    atp_id: int
    name: str | None = None
    uid: int | None = None
    status: int | None = None
    state: int | None = None
    connect_state: int | None = None
    last_tx_ok_timestamp: datetime | None = None
    sequence_id: int | None = None

    @property
    def fault(self) -> bool | None:
        """Return the validated ATP fault state."""
        if self.status is None:
            return None
        if self.status == 1:
            return False
        if self.status == 2:
            return True
        return None

    @property
    def active(self) -> bool | None:
        """Return whether this ATP is an active/connected path."""
        if self.connect_state is None:
            return None
        if self.connect_state in (15, 16):
            return True
        if self.connect_state == 0:
            return False
        return None


@dataclass
class AtsState:
    """Last known FlexC ATS state."""

    ats_id: int
    name: str | None = None
    status: int | None = None
    state: int | None = None
    registration_id: str | None = None
    event_log_count: int | None = None
    atps: dict[int, AtpState] = field(default_factory=dict)
    updated_at: datetime | None = None


@dataclass
class PanelState:
    """Current SPC panel state."""

    battery_voltage: float | None = None
    aux_voltage: float | None = None
    aux_current: float | None = None
    ac_frequency: float | None = None
    rf_type: int | None = None
    rf_version: str | None = None
    internal_bells: bool | None = None
    external_bells: bool | None = None
    engineer_mode: bool | None = None
    installation_name: str | None = None
    spc_type: str | None = None
    spc_variant: str | None = None
    serial_number: str | None = None
    firmware_version: str | None = None
    hardware_version: str | None = None
    # SPC_TIME minus Home Assistant's local wall-clock time, in seconds.
    clock_offset: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime | None = None


@dataclass
class FaultState:
    """Faults obtained from FlexC events or dedicated status commands."""

    mains_fault: bool | None = None
    battery_fault: bool | None = None
    panel_tamper: bool | None = None
    modem_1_fault: bool | None = None
    modem_1_line_fault: bool | None = None
    modem_2_fault: bool | None = None
    modem_2_line_fault: bool | None = None
    rf_jamming: bool | None = None
    xbus_mains_fault: bool | None = None
    xbus_battery_fault: bool | None = None
    last_event: dict[str, Any] | None = None


@dataclass
class ZoneState:
    """Last known SPC zone state."""

    zone_id: int
    name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    zone_type: int | None = None
    input_state: int | None = None
    logic_input: int | None = None
    status: int | None = None
    proc_state: int | None = None
    alarm_state: int | None = None
    event_tamper: bool | None = None
    event_trouble: bool | None = None
    last_event: dict[str, Any] | None = None
    inhibit_allowed: bool | None = None
    isolate_allowed: bool | None = None
    restore_allowed: bool | None = None
    actuations_since_last_read: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime | None = None

    @property
    def inhibited(self) -> bool | None:
        """Return the explicit FlexC inhibition state when it can be inferred."""
        value = self.raw.get("INHIBITED")
        if value == "1":
            return True
        if value == "0":
            return False
        if "INHIBIT_ALLOWED" in self.raw:
            return False
        return None

    @property
    def deinhibit_allowed(self) -> bool | None:
        """Return whether FlexC currently permits de-inhibiting this zone."""
        value = self.raw.get("DEINHIBIT_ALLOWED")
        if value == "1":
            return True
        if value == "0":
            return False
        if self.inhibited is False:
            return False
        return None

    @property
    def isolated(self) -> bool | None:
        """Return the explicit FlexC isolation state when it can be inferred."""
        value = self.raw.get("ISOLATED")
        if value == "1":
            return True
        if value == "0":
            return False
        if "ISOLATE_ALLOWED" in self.raw:
            return False
        return None

    @property
    def deisolate_allowed(self) -> bool | None:
        """Return whether FlexC currently permits de-isolating this zone."""
        value = self.raw.get("DEISOLATE_ALLOWED")
        if value == "1":
            return True
        if value == "0":
            return False
        if self.isolated is False:
            return False
        return None


@dataclass
class DoorState:
    """Last known SPC access-control door state."""

    door_id: int
    name: str | None = None
    status: int | None = None
    mode: int | None = None
    dps_input: int | None = None
    drs_input: int | None = None
    reader1_format: int | None = None
    reader2_format: int | None = None
    zone_id: int | None = None
    zone_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    area_side_1: int | None = None
    area_side_1_name: str | None = None
    entry_exit: bool | None = None
    normal_allowed: bool | None = None
    lock_allowed: bool | None = None
    unlock_allowed: bool | None = None
    momentary_allowed: bool | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime | None = None
    # From GET_DOOR_CONFIG, read once per door after discovery. None until a
    # valid reply has been read (config_read): seconds the lock is released
    # after a granted entry, and the ATTRIB bits that say whether the door
    # contact (DPS) and the exit button (DRS) are normally open and whether
    # the exit button is ignored.
    config_read: bool = False
    granted_time: int | None = None
    dps_normally_open: bool | None = None
    drs_normally_open: bool | None = None
    drs_ignored: bool | None = None
    # Door position from the last 3010/3011 event (True = opened). Only used
    # while the contact type is unknown; never written into dps_input.
    door_open_event: bool | None = None
    # Last observed access event for this door (3000-3003), restored from
    # local history, with the SPC user number only.
    last_access_event: int | None = None
    last_access_at: datetime | None = None
    last_access_user_id: int | None = None

    def keep_from(self, previous: "DoorState | None") -> None:
        """Carry over what DOOR_STATUS does not report: configuration, events."""
        if previous is None:
            return
        for name in (
            "config_read",
            "granted_time",
            "dps_normally_open",
            "drs_normally_open",
            "drs_ignored",
            "door_open_event",
            "last_access_event",
            "last_access_at",
            "last_access_user_id",
        ):
            setattr(self, name, getattr(previous, name))

    @property
    def door_is_open(self) -> bool | None:
        """Whether the door is open.

        DPS_INPUT is the contact (1 = open contact); what it means depends on
        the contact type in the door configuration. While that is unknown the
        polled contact is not interpreted: only an explicit 3010/3011 event
        gives the position.
        """
        if self.dps_normally_open is not None and self.dps_input is not None:
            return (self.dps_input != 0) != self.dps_normally_open
        return self.door_open_event

    @property
    def exit_button_pressed(self) -> bool | None:
        """Whether the exit button is pressed: DRS_INPUT against its rest state.

        None until the configuration is read, or when the door ignores DRS.
        """
        if self.drs_input is None or self.drs_normally_open is None or self.drs_ignored:
            return None
        return (self.drs_input != 0) != self.drs_normally_open

    def effective_state(self) -> tuple[Any, ...]:
        """What the door entities show, to detect changes beyond the raw reply."""
        return (
            self.status,
            self.mode,
            self.dps_input,
            self.drs_input,
            self.door_is_open,
            self.exit_button_pressed,
            self.normal_allowed,
            self.lock_allowed,
            self.unlock_allowed,
            self.momentary_allowed,
            self.drs_ignored,
            self.last_access_event,
            self.last_access_at,
            self.last_access_user_id,
        )


@dataclass
class MappingGateState:
    """Last known SPC Mapping Gate state."""

    mg_id: int
    name: str | None = None
    state: bool | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime | None = None


@dataclass
class XBusDeviceState:
    """Last known X-BUS device state."""

    device_id: int
    name: str | None = None
    serial_number: str | None = None
    device_type: int | None = None
    hardware_id: int | None = None
    input_count: int | None = None
    output_count: int | None = None
    version: str | None = None
    rf_type: int | None = None
    rf_version: str | None = None
    reader_type: int | None = None
    status_raw: str | None = None
    position_1: int | None = None
    position_2: int | None = None
    psu_type: int | None = None
    aux_voltage: float | None = None
    aux_current: float | None = None
    input_raw: str | None = None
    alert_raw: str | None = None
    inhibit_raw: str | None = None
    isolate_raw: str | None = None
    sia_address: int | None = None
    tamper_fault: bool | None = None
    tamper_inhibited: bool | None = None
    tamper_isolated: bool | None = None
    last_event: dict[str, Any] | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    updated_at: datetime | None = None


@dataclass
class SpcState:
    """Complete SPC state."""

    panel: PanelState = field(default_factory=PanelState)
    system_alerts: dict[str, dict[str, bool | None]] = field(default_factory=dict)
    panel_ethernet: dict[str, str] = field(default_factory=dict)
    panel_status_at: datetime | None = None
    # GET_ETHERNET_STATUS traffic counters; read only while a counter sensor
    # is enabled.
    ethernet_counters: dict[str, int] = field(default_factory=dict)
    ethernet_totals: dict[str, int] = field(default_factory=dict)
    faults: FaultState = field(default_factory=FaultState)
    areas: dict[int, AreaState] = field(default_factory=dict)
    zones: dict[int, ZoneState] = field(default_factory=dict)
    doors: dict[int, DoorState] = field(default_factory=dict)
    mapping_gates: dict[int, MappingGateState] = field(default_factory=dict)
    ats: dict[int, AtsState] = field(default_factory=dict)
    # ENETNODE.ID is not globally unique on observed multi-branch panels.
    # The hardware serial number (SN) is therefore used as the inventory key.
    xbus_devices: dict[str, XBusDeviceState] = field(default_factory=dict)
    # Read-only panel configuration, read again when the panel's
    # configuration change times (TIME_USERS, TIME_SYSCFG) move. Users are
    # read only while the users sensor is enabled.
    users: dict[int, SpcUser] = field(default_factory=dict)
    user_profiles: dict[int, SpcUserProfile] = field(default_factory=dict)
    calendars: dict[int, SpcCalendar] = field(default_factory=dict)
    calendar_exceptions: dict[int, SpcCalendarException] = field(default_factory=dict)
