"""Data update coordinator for the SPC FlexC integration."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from functools import partial
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    AREA_DISCOVERY_MAX_ID,
    ATS_IDS,
    CLOCK_SYNC_INTERVAL,
    CLOCK_SYNC_LIMIT,
    CONF_CALENDARS,
    CONF_CLOCK_SYNC,
    CONF_USER_ALIASES,
    CONFIGURATION_MAX_AGE,
    CONFIGURATION_PARTS,
    CONFIGURATION_RETRY_AFTER,
    DEFAULT_CALENDARS,
    DEFAULT_CLOCK_SYNC,
    DEFAULT_PANEL_INTERVAL,
    DOMAIN,
    DOOR_ACCESS_EVENTS,
    DOOR_DISCOVERY_MAX_ID,
    ETHERNET_COUNTER_INTERVAL,
    ETHERNET_COUNTER_MARGIN,
    XBUS_POLL_INTERVAL,
    XBUS_POLL_PHASE,
    XBUS_TAMPER_INHIBIT_MASK,
    XBUS_TAMPER_INPUT_MASK,
    XBUS_TAMPER_ISOLATE_MASK,
    ZONE_DISCOVERY_MAX_ID,
    ZONE_POLL_BATCH_SIZE,
    ZONE_POLL_INTERVAL,
    ZONE_POLL_PHASE,
)
from .ethernet_history import EthernetHistory
from .flexc.connection import (
    COMMAND_TIMEOUT,
    FlexCClient,
    FlexCCommandError,
    FlexCCommandTimeout,
    FlexCConnectionError,
    FlexCError,
)
from .flexc.discovery import (
    async_discover_areas,
    async_discover_doors,
    async_discover_zones,
)
from .flexc.events import (
    EVENT_STATE_MAP,
    apply_area_event,
    apply_area_intrusion_event,
    apply_event,
    apply_panel_event,
    apply_xbus_event,
    apply_zone_event,
)
from .flexc.flexml import (
    PANEL_TIME_FORMAT,
    FlexMLError,
    FlexMLReplyError,
    build_set_clock_command,
    parse_set_clock,
)
from .flexc.logs import LogReadBusy, build_log_command, parse_log
from .flexc.panel_status import (
    PANEL_FAULT_ALERTS,
    STATUS_PANEL_UNSUPPORTED_CODES,
    is_status_panel_unsupported,
)
from .flexc.read_retry import async_retry_read_once
from .flexc.xbus import async_get_xbus_status
from .models import (
    AreaState,
    AtpState,
    AtsState,
    DoorState,
    PanelState,
    SpcState,
    XBusDeviceState,
    ZoneState,
)
from .pir_diagnostics import PirSlowReadHistory, slow_read_log_level
from .user_names import display_user_name

_LOGGER = logging.getLogger(__name__)


def poll_delay_for_phase(phase: float, interval: float) -> float:
    """Return the delay to the next fixed phase on the monotonic loop clock."""
    now = asyncio.get_running_loop().time()
    position = now % interval
    delay = (phase - position) % interval
    if delay < 0.001:
        return interval
    return delay


def _pir_slow_poll_log_level(elapsed_seconds: float) -> int:
    """Suppress startup-only slow-poll warnings without hiding diagnostics."""
    return logging.DEBUG if elapsed_seconds < 30.0 else logging.WARNING


def _float_value(value: Any, suffix: str = "") -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if suffix and text.endswith(suffix):
        text = text[: -len(suffix)].strip()
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _int_value(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _bool_value(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "0":
        return False
    if text == "1":
        return True
    return None


def _spc_datetime(value: Any, timezone: tzinfo) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.strptime(str(value).strip(), "%H%M%S%d%m%Y").replace(
            tzinfo=timezone
        )
    except ValueError:
        return None


class ClockNotConfirmed(FlexCError):
    """SET_CLOCK got no reply; ``offset`` is the clock offset read afterwards."""

    def __init__(self, offset: int | None) -> None:
        super().__init__(f"SET_CLOCK not confirmed; clock offset now {offset} s")
        self.offset = offset


def _clock_offset(value: Any, local_now: datetime | None) -> int | None:
    """Return SPC_TIME minus Home Assistant's local wall-clock time, in seconds.

    Both sides are compared as wall-clock times without a time zone, so the
    hour around a daylight saving change cannot give a false one-hour offset.
    """
    if value is None or local_now is None:
        return None
    try:
        panel_time = datetime.strptime(str(value).strip(), PANEL_TIME_FORMAT)
    except ValueError:
        return None
    return round((panel_time - local_now.replace(tzinfo=None)).total_seconds())


def _panel_state_from_summary(
    summary: dict[str, str], local_now: datetime | None = None
) -> PanelState:
    return PanelState(
        battery_voltage=_float_value(summary.get("SPC_BATT_VOLT"), "V"),
        aux_voltage=_float_value(summary.get("SPC_AUX_VOLT"), "V"),
        aux_current=_float_value(summary.get("SPC_AUX_CURR"), "mA"),
        ac_frequency=_float_value(summary.get("SPC_AC_FREQ"), "Hz"),
        rf_type=_int_value(summary.get("SPC_RF_TYPE")),
        rf_version=summary.get("SPC_RF_VERSION"),
        internal_bells=_bool_value(summary.get("INTERNAL_BELLS")),
        external_bells=_bool_value(summary.get("EXTERNAL_BELLS")),
        engineer_mode=_bool_value(summary.get("ENG_MODE")),
        installation_name=summary.get("INSTALLATION_NAME"),
        spc_type=summary.get("SPC_TYPE"),
        spc_variant=summary.get("SPC_VARIANT"),
        serial_number=summary.get("SPC_SERIAL_NO"),
        firmware_version=summary.get("SPC_FW_VERSION"),
        hardware_version=summary.get("SPC_HW_VERSION"),
        clock_offset=_clock_offset(summary.get("SPC_TIME"), local_now),
        raw=dict(summary),
        updated_at=datetime.now(UTC),
    )


def _ats_state_from_status(response: dict[str, Any], timezone: tzinfo) -> AtsState:
    raw_ats = response["ats"]
    ats = AtsState(
        ats_id=int(raw_ats["ATS_ID"]),
        name=raw_ats.get("ATS_NAME"),
        registration_id=raw_ats.get("REGISTRATION_ID"),
        status=_int_value(raw_ats.get("ATS_STATUS")),
        state=_int_value(raw_ats.get("ATS_STATE")),
        event_log_count=_int_value(raw_ats.get("EVENT_LOG_COUNT")),
        updated_at=datetime.now(UTC),
    )
    # Journal commands address paths by their sequence inside the ATS. Use
    # the explicit field when provided, otherwise the complete panel reply order.
    for position, raw_atp in enumerate(response["atps"], start=1):
        atp_id = int(raw_atp["ATP_ID"])
        sequence_id = _int_value(raw_atp.get("ATP_SEQ_ID", position))
        ats.atps[atp_id] = AtpState(
            atp_id=atp_id,
            sequence_id=(
                sequence_id
                if sequence_id is not None and 1 <= sequence_id <= 16
                else None
            ),
            name=raw_atp.get("ATP_NAME"),
            uid=_int_value(raw_atp.get("ATP_UID")),
            status=_int_value(raw_atp.get("ATP_STATUS")),
            state=_int_value(raw_atp.get("ATP_STATE")),
            connect_state=_int_value(raw_atp.get("ATP_CONNECT_STATE")),
            last_tx_ok_timestamp=_spc_datetime(
                raw_atp.get("LAST_TX_OK_TIMESTAMP"), timezone
            ),
        )
    return ats


def _area_reconciliation_changes(
    previous: dict[str, str], current: dict[str, str]
) -> list[str]:
    """List changed area status keys without exposing values or user names."""
    return [
        key
        for key in sorted(previous.keys() | current.keys())
        if previous.get(key) != current.get(key)
    ]


def _area_state_from_status(raw_area: dict[str, str], timezone: tzinfo) -> AreaState:
    return AreaState(
        area_id=int(raw_area["AREA_ID"]),
        name=raw_area.get("AREA_NAME"),
        mode=_int_value(raw_area.get("MODE")),
        partset_a_enabled=_bool_value(raw_area.get("PARTSETA_ENABLE")),
        partset_b_enabled=_bool_value(raw_area.get("PARTSETB_ENABLE")),
        last_set_time=_spc_datetime(raw_area.get("LAST_SET_TIME"), timezone),
        last_set_user_id=_int_value(raw_area.get("LAST_SET_USER_ID")),
        last_set_user_name=raw_area.get("LAST_SET_USER_NAME"),
        last_unset_time=_spc_datetime(raw_area.get("LAST_UNSET_TIME"), timezone),
        last_unset_user_id=_int_value(raw_area.get("LAST_UNSET_USER_ID")),
        last_unset_user_name=raw_area.get("LAST_UNSET_USER_NAME"),
        last_alarm=_spc_datetime(raw_area.get("LAST_ALARM"), timezone),
        internal_bells=_bool_value(raw_area.get("INTERNAL_BELLS")),
        external_bells=_bool_value(raw_area.get("EXTERNAL_BELLS")),
        raw=dict(raw_area),
        updated_at=datetime.now(UTC),
    )


def _zone_state_from_status(raw_zone: dict[str, str]) -> ZoneState:
    return ZoneState(
        zone_id=int(raw_zone["ZONE_ID"]),
        name=raw_zone.get("ZONE_NAME"),
        area_id=_int_value(raw_zone.get("AREA_ID")),
        area_name=raw_zone.get("AREA_NAME"),
        zone_type=_int_value(raw_zone.get("TYPE")),
        input_state=_int_value(raw_zone.get("INPUT")),
        logic_input=_int_value(raw_zone.get("LOGIC_INPUT")),
        status=_int_value(raw_zone.get("STATUS")),
        proc_state=_int_value(raw_zone.get("PROC_STATE")),
        alarm_state=_int_value(raw_zone.get("ALARM_STATE")),
        inhibit_allowed=_bool_value(raw_zone.get("INHIBIT_ALLOWED")),
        isolate_allowed=_bool_value(raw_zone.get("ISOLATE_ALLOWED")),
        restore_allowed=_bool_value(raw_zone.get("RESTORE_ALLOWED")),
        actuations_since_last_read=_int_value(
            raw_zone.get("ACTUATIONS_SINCE_LAST_READ")
        ),
        raw=dict(raw_zone),
        updated_at=datetime.now(UTC),
    )


def _reconcile_zone_event_state(zone: ZoneState, previous: ZoneState | None) -> bool:
    """Preserve event history, but clear stale tamper on confirmed normal status.

    Only a complete, explicitly normal status can override a missed restore
    EVENT. Missing fields are not evidence of recovery.
    """
    if previous is None:
        return False

    zone.last_event = previous.last_event
    zone.event_tamper = previous.event_tamper
    zone.event_trouble = previous.event_trouble
    # Alarm-zone tamper remains latched until an explicit 1300 restore.
    # A normal PIR snapshot does not prove the panel alarm was restored.
    last_event_id = (previous.last_event or {}).get("EV_ID")
    if (
        str(last_event_id) not in ("1200", "1800")
        and zone.event_tamper is True
        and all(
            value == 0
            for value in (
                zone.logic_input,
                zone.status,
                zone.proc_state,
                zone.alarm_state,
            )
        )
        and all(
            value is not None
            for value in (
                zone.logic_input,
                zone.status,
                zone.proc_state,
                zone.alarm_state,
            )
        )
    ):
        zone.event_tamper = False

    return zone.event_tamper != previous.event_tamper


def _door_state_from_status(raw_door: dict[str, str]) -> DoorState:
    return DoorState(
        door_id=int(raw_door["DOOR_ID"]),
        name=raw_door.get("DOOR_NAME") or raw_door.get("NAME"),
        mode=_int_value(raw_door.get("DOOR_MODE") or raw_door.get("MODE")),
        raw=dict(raw_door),
        updated_at=datetime.now(UTC),
    )


def _xbus_mask_state(raw_value: str | None, mask: int) -> bool | None:
    """Return a validated X-BUS bit state from a hexadecimal status field."""
    if raw_value is None:
        return None
    try:
        return bool(int(raw_value, 16) & mask)
    except ValueError:
        return None


def _xbus_device_state_from_status(
    raw_device: dict[str, str],
    previous: XBusDeviceState | None = None,
) -> XBusDeviceState | None:
    """Build an X-BUS device and reconcile tamper state from status."""
    device_id = _int_value(raw_device.get("ID"))
    if device_id is None:
        _LOGGER.warning("Ignoring X-BUS ENETNODE without a valid ID: %s", raw_device)
        return None

    return XBusDeviceState(
        device_id=device_id,
        name=raw_device.get("NAME"),
        serial_number=raw_device.get("SN"),
        device_type=_int_value(raw_device.get("TYPE")),
        hardware_id=_int_value(raw_device.get("HARDWARE_ID")),
        input_count=_int_value(raw_device.get("ICOUNT")),
        output_count=_int_value(raw_device.get("OCOUNT")),
        version=raw_device.get("VERSION"),
        rf_type=_int_value(raw_device.get("RF_TYPE")),
        rf_version=raw_device.get("RF_VERSION"),
        reader_type=_int_value(raw_device.get("READER_TYPE")),
        status_raw=raw_device.get("STATUS"),
        position_1=_int_value(raw_device.get("POSITION_1")),
        position_2=_int_value(raw_device.get("POSITION_2")),
        psu_type=_int_value(raw_device.get("PSU_TYPE")),
        aux_voltage=_float_value(raw_device.get("AUX_VOLT"), "V"),
        aux_current=_float_value(raw_device.get("AUX_CURR"), "mA"),
        input_raw=raw_device.get("INPUT"),
        alert_raw=raw_device.get("ALERT"),
        inhibit_raw=raw_device.get("INHIBIT"),
        isolate_raw=raw_device.get("ISOLATE"),
        sia_address=previous.sia_address if previous is not None else None,
        tamper_fault=_xbus_mask_state(raw_device.get("INPUT"), XBUS_TAMPER_INPUT_MASK),
        tamper_inhibited=_xbus_mask_state(
            raw_device.get("INHIBIT"), XBUS_TAMPER_INHIBIT_MASK
        ),
        tamper_isolated=_xbus_mask_state(
            raw_device.get("ISOLATE"), XBUS_TAMPER_ISOLATE_MASK
        ),
        last_event=previous.last_event if previous is not None else None,
        raw=dict(raw_device),
        updated_at=datetime.now(UTC),
    )


@dataclass(frozen=True)
class DoorAccessRecord:
    """Minimal historical door event, not a live door state."""

    event_id: int
    received_at: datetime
    user_id: int | None


class SpcFlexCCoordinator(DataUpdateCoordinator[SpcState]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_PANEL_INTERVAL),
        )
        self.entry = entry
        self.state = SpcState()
        self._tamper_store: Store[dict[str, bool]] = Store(
            hass, 1, f"{DOMAIN}.panel_tamper.{entry.entry_id}"
        )
        self._area_history_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.area_history.{entry.entry_id}"
        )
        self._area_history: dict[int, dict[str, Any]] = {}
        self._door_history_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.door_history.{entry.entry_id}"
        )
        self._door_history: dict[int, DoorAccessRecord] = {}
        self._door_history_changed = False
        self._user_names: dict[int, str] = {}
        self.client = FlexCClient(entry.data)
        self.client.set_event_callback(self._handle_flexc_event)
        self.client.set_session_ready_callback(self._handle_session_ready)
        self._detected_ats_ids: set[int] = set()
        self._ats_discovery_complete = False
        self._detected_area_ids: set[int] = set()
        self._area_discovery_complete = False
        self._detected_zone_ids: set[int] = set()
        self._zone_discovery_complete = False
        self._pending_zone_restores: set[tuple[int, int]] = set()
        # Monotonic generation for PIR EVENT transitions; used to reject
        # in-flight polling snapshots older than a received live EVENT.
        self._pir_event_generation: dict[int, int] = {}
        self.pir_slow_reads = PirSlowReadHistory()
        self._detected_door_ids: set[int] = set()
        self._door_discovery_complete = False
        self._detected_xbus_serials: set[str] = set()
        self._xbus_discovery_complete = False
        self._discovery_requested = False
        # FlexC session in which CMD_STATUS_PANEL answered "not available".
        self._panel_status_unsupported_generation: int | None = None
        # Count of fault events per FaultState field, to tell whether one
        # arrived while CMD_STATUS_PANEL was being read.
        self._fault_event_revisions: dict[str, int] = {}
        # Enabled Ethernet counter sensors; the counters are read only while
        # there is at least one.
        self._ethernet_history = EthernetHistory()
        self._ethernet_history_generation: int | None = None
        self._ethernet_history_changed = False
        self._ethernet_history_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.ethernet_history.{entry.entry_id}"
        )
        self._ethernet_counter_listeners = 0
        self._ethernet_counters_read_at: float | None = None
        # FlexC session in which GET_ETHERNET_STATUS answered "not available".
        self._ethernet_unsupported_generation: int | None = None
        # Read-only configuration (users, user profiles, calendars): the
        # panel's change times each part was last read for, and the FlexC
        # session in which a part answered "not available".
        self._configuration_listeners: dict[str, int] = dict.fromkeys(
            CONFIGURATION_PARTS, 0
        )
        self._configuration_read_for: dict[str, tuple[str | None, str | None]] = {}
        self._configuration_read_at: dict[str, float] = {}
        self._configuration_unsupported_generation: dict[str, int] = {}
        # After a failed read: when the part may be read again (monotonic),
        # and the change times it failed for (None: whatever they are).
        self._configuration_retry: dict[
            str, tuple[float, tuple[str | None, str | None] | None]
        ] = {}
        # When each part was last read successfully (wall clock, for the
        # entities), and the parts whose last read failed: their values are
        # the last ones read, not a fresh empty answer.
        self._configuration_read_time: dict[str, datetime] = {}
        self._configuration_stale: set[str] = set()
        # Timeouts in a row per part (see _async_read_configuration_locked).
        self._configuration_timeouts: dict[str, int] = {}
        # The FlexC session in which a part's read failed for a lost
        # connection: a new session may read it again at once.
        self._configuration_lost_generation: dict[str, int] = {}
        # Reads lost in a row per part: only the first is read again at once
        # in the next session (a reply that ends the session would else be
        # asked again on every reconnect).
        self._configuration_lost_count: dict[str, int] = {}
        # Automatic clock setting: when it was last sent, and whether the
        # panel refused it (RESULT 65, not in the Command Profile).
        self._clock_synced_at: float | None = None
        self._clock_sync_refused = False
        self._client_operation_lock = asyncio.Lock()
        # One log read at a time per panel, so that repeated log requests
        # cannot queue up in front of the regular polling and alarm commands.
        self._log_read_lock = asyncio.Lock()
        self._discovery_task: asyncio.Task[None] | None = None
        self._zone_poll_task: asyncio.Task[None] | None = None
        self._xbus_poll_task: asyncio.Task[None] | None = None
        self._reconnect_reconcile_task: asyncio.Task[None] | None = None
        self._pending_reconcile_generation = 0
        self._last_reconciled_generation = 0

    async def async_restore_panel_tamper(self) -> None:
        """Restore last event-confirmed panel tamper state, if available."""
        try:
            saved = await self._tamper_store.async_load()
        except Exception:  # Storage failure must not prevent alarm integration setup.
            _LOGGER.exception("Could not restore last known panel tamper state")
            return
        if isinstance(saved, dict) and type(saved.get("panel_tamper")) is bool:
            self.state.faults.panel_tamper = saved["panel_tamper"]
            _LOGGER.debug("Restored last known panel tamper state")

    async def async_restore_ethernet_history(self) -> None:
        """Restore optional diagnostic history without blocking setup on failure."""
        try:
            self._ethernet_history = EthernetHistory.restore(
                await self._ethernet_history_store.async_load()
            )
        except Exception:
            _LOGGER.exception("Could not restore Ethernet diagnostic history")

    def _save_ethernet_history(self) -> None:
        self._ethernet_history_changed = True
        try:
            self._ethernet_history_store.async_delay_save(
                self._ethernet_history.dump, 1
            )
        except (HomeAssistantError, OSError, TypeError, ValueError):
            _LOGGER.warning("Could not schedule Ethernet diagnostic history save")

    def register_ethernet_counter_listener(self) -> Callable[[], None]:
        """Ask for the Ethernet counters; call the returned function to stop."""
        self._ethernet_counter_listeners += 1
        # Read at the next panel update rather than after the interval.
        self._ethernet_counters_read_at = None

        def _unregister() -> None:
            self._ethernet_counter_listeners -= 1
            if self._ethernet_counter_listeners == 0:
                self.state.ethernet_counters = {}
                self.state.ethernet_totals = {}
                self._ethernet_history_generation = None

        return _unregister

    async def _async_read_ethernet_counters_locked(self) -> bool:
        """Read the Ethernet traffic counters; best effort, lock held.

        Called only when the panel answered ``CMD_STATUS_PANEL`` (also with
        an unsupported or unreadable reply), so the transport is usable.

        - Only while a counter sensor is enabled, and at most once per
          ``ETHERNET_COUNTER_INTERVAL``.
        - A reply that says the command is not available or not permitted
          stops the read for the FlexC session that gave it; a new session
          tries again.
        - Any other failure clears the counters, so the sensors are
          unavailable rather than showing an old value, and does not fail
          the update.
        - A reply that arrives after the last sensor was disabled is dropped.

        Returns False only after a transport failure, so that nothing else
        uses the transport in this update.
        """
        if self._ethernet_counter_listeners <= 0:
            return True
        generation = self.client.session_generation
        if self._ethernet_unsupported_generation == generation:
            return True
        now = time.monotonic()
        if (
            self._ethernet_counters_read_at is not None
            and now - self._ethernet_counters_read_at
            < ETHERNET_COUNTER_INTERVAL - ETHERNET_COUNTER_MARGIN
        ):
            return True
        self._ethernet_counters_read_at = now
        try:
            counters = await async_retry_read_once(
                self.client.async_get_ethernet_counters,
                description="reading Ethernet counters",
            )
        except FlexMLError as err:
            self.state.ethernet_counters = {}
            self.state.ethernet_totals = {}
            self._ethernet_history_generation = None
            if is_status_panel_unsupported(err):
                # The read may have reconnected: the session that answered.
                self._ethernet_unsupported_generation = self.client.session_generation
                _LOGGER.info(
                    "GET_ETHERNET_STATUS not available until the next FlexC "
                    "session: %s",
                    err,
                )
            else:
                _LOGGER.debug("Ignoring unreadable GET_ETHERNET_STATUS reply: %s", err)
            return True
        except FlexCError as err:
            self.state.ethernet_counters = {}
            self.state.ethernet_totals = {}
            self._ethernet_history_generation = None
            _LOGGER.debug("Skipping GET_ETHERNET_STATUS in this update: %s", err)
            return False
        if self._ethernet_counter_listeners <= 0:
            return True
        self.state.ethernet_counters = counters
        self.state.ethernet_totals = self._ethernet_history.observe(
            counters,
            datetime.now(UTC),
            continuous=(
                self._ethernet_history_generation == self.client.session_generation
            ),
        )
        if self.state.ethernet_totals:
            self._ethernet_history_generation = self.client.session_generation
            self._save_ethernet_history()
        else:
            self._ethernet_history_generation = None
        return True

    def register_configuration_listener(self, part: str) -> Callable[[], None]:
        """Ask for ``users``, ``user_profiles`` or ``calendars``; call to stop.

        Each part is read again only while an entity that shows it is
        enabled. Calendars are also read without one while none is known,
        to find the calendars to add as entities. The users hold personal data, so they
        are read only while the users sensor is enabled and are dropped when
        it is disabled.
        """
        # Nothing else is reset: Home Assistant adds an entity again also on
        # a rename, and a back-off after failed reads must hold across that.
        # The users are dropped when the sensor goes (below), so they are
        # read at the next update the back-off allows.
        self._configuration_listeners[part] += 1

        def _unregister() -> None:
            self._configuration_listeners[part] -= 1
            # The users are dropped at the next panel update if no sensor
            # shows them then (see _async_read_configuration_locked), not at
            # once: Home Assistant removes and adds an entity on a rename.

        return _unregister

    def configuration_known(self, part: str) -> bool:
        """Return whether ``users``, ``user_profiles`` or ``calendars`` was read."""
        return part in self._configuration_read_for

    def configuration_freshness(self, part: str) -> dict[str, Any]:
        """Return when ``part`` was last read and whether a later read failed.

        After a failed read the entities keep showing the last values read;
        ``stale`` tells them apart from a fresh (possibly empty) answer.
        """
        read_time = self._configuration_read_time.get(part)
        return {
            "last_read": read_time.isoformat() if read_time is not None else None,
            "stale": part in self._configuration_stale,
        }

    @property
    def calendars_enabled(self) -> bool:
        """Return whether the calendar option is on (off by default)."""
        return bool(self.entry.options.get(CONF_CALENDARS, DEFAULT_CALENDARS))

    def _configuration_stamp(self) -> tuple[str | None, str | None]:
        """Return the panel's last user and system configuration change times."""
        raw = self.state.panel.raw
        return raw.get("TIME_USERS"), raw.get("TIME_SYSCFG")

    def _configuration_due(
        self, part: str, stamp: tuple[str | None, str | None], now: float
    ) -> bool:
        """Return whether ``part`` should be read in this update."""
        if part == "calendars" and not self.calendars_enabled:
            return False
        read = part in self._configuration_read_for
        if self._configuration_listeners[part] <= 0 and (
            # Calendars without an enabled entity: still read while none is
            # known, so a calendar added on the panel later is found.
            part != "calendars" or (read and self.state.calendars)
        ):
            return False
        if (
            self._configuration_unsupported_generation.get(part)
            == self.client.session_generation
        ):
            return False
        retry = self._configuration_retry.get(part)
        lost_in = self._configuration_lost_generation.get(part)
        if (
            lost_in is not None
            and lost_in != self.client.session_generation
            and self._configuration_lost_count.get(part, 0) <= 1
        ):
            # Failed for a lost connection, and the panel is back.
            retry = None
        if retry is not None and now < retry[0] and retry[1] in (None, stamp):
            return False
        if not read:
            return True
        if now - self._configuration_read_at[part] >= CONFIGURATION_MAX_AGE:
            return True
        return self._configuration_read_for[part] != stamp and stamp != (None, None)

    async def _async_read_configuration_locked(self) -> None:
        """Read users, user profiles or calendars; best effort, lock held.

        Called only when the panel answered ``CMD_STATUS_PANEL`` and the
        Ethernet counter read kept the transport, so the session is usable.

        - At most one part per update, sent once with the normal command
          deadline and never retried within the update, so an alarm command
          waits for at most one configuration reply.
        - Calendars only while the calendar option is on.
        - Only parts shown by an enabled entity (see
          ``register_configuration_listener``).
        - Each part is read at start-up, again when ``TIME_USERS`` or
          ``TIME_SYSCFG`` in the panel summary moves (the panel moves one of
          them on configuration changes), and at least every
          ``CONFIGURATION_MAX_AGE`` in case a change moved neither.
        - A reply that says the command is not available or not permitted
          stops that part for the FlexC session that gave it and clears it; a
          new session tries again.
        - An unreadable reply, another error code, a FlexC error message or a
          connection failure keeps the last values, marks them stale (see
          ``configuration_freshness``) and waits ``CONFIGURATION_RETRY_AFTER``
          before that part is read again.
        - A lost connection waits the same, but a new FlexC session may read
          the part again at once, once in a row. A reply after which the
          session changed while it was waited on for the whole deadline
          counts as a timeout.
        - A first reply slower than the command deadline (which also ends
          the FlexC session) waits like the failures above. Every further one
          in a row (only a reply that arrives resets the count) waits twice
          as long, up to ``CONFIGURATION_MAX_AGE``, whatever the change times
          do, so a panel whose reply is too slow does not lose its session
          again and again.
        - Nothing is sent unless a command can go out at once (connected,
          with a command context): the read never waits for a reconnect.
        - Nothing here fails the update.
        """
        self._drop_users_without_sensor()
        now = time.monotonic()
        stamp = self._configuration_stamp()
        part = next(
            (p for p in CONFIGURATION_PARTS if self._configuration_due(p, stamp, now)),
            None,
        )
        if part is None:
            return
        if not self.client.command_ready:
            # Never wait here for a reconnect or a fresh context with the
            # lock held: left to the next update, not counted as a failure.
            return
        read: Callable[[], Awaitable[Any]] = {
            "users": self.client.async_get_users,
            "user_profiles": self.client.async_get_user_profiles,
            "calendars": self.client.async_get_calendars,
        }[part]
        description = part.replace("_", " ")
        loop = asyncio.get_running_loop()
        sent_at = loop.time()
        try:
            # Sent once, never retried within the update: one reply waits at
            # most the command deadline (checked above that it goes out at
            # once).
            try:
                value = await read()
            except FlexCConnectionError as err:
                if loop.time() - sent_at >= COMMAND_TIMEOUT * 0.9:
                    # Waited the whole deadline, then the session changed:
                    # the reply was too slow, as with a timeout.
                    raise FlexCCommandTimeout(str(err)) from err
                raise
        except (FlexMLError, FlexCCommandError) as err:
            if isinstance(err, FlexCCommandTimeout) and (
                self._configuration_timeouts.get(part, 0) >= 1
            ):
                # A second reply in a row did not arrive within the command
                # deadline, which also ends the session: the reply is too
                # slow, so do not end the session again on every retry.
                self._configuration_timeouts[part] += 1
                # Whatever the change times do (a change must not end the
                # session again), longer after every timeout, up to a day.
                wait = min(
                    CONFIGURATION_RETRY_AFTER
                    * 2 ** (self._configuration_timeouts[part] - 1),
                    CONFIGURATION_MAX_AGE,
                )
                self._configuration_retry[part] = (now + wait, None)
                self._configuration_lost_generation.pop(part, None)
                self._configuration_lost_count.pop(part, None)
                self._mark_configuration_stale(part)
                _LOGGER.warning(
                    "Panel %s not read (%s); not trying again for %d minutes",
                    description,
                    err,
                    wait // 60,
                )
            elif isinstance(err, FlexMLError) and is_status_panel_unsupported(err):
                # The read may have reconnected: the session that answered.
                self._configuration_unsupported_generation[part] = (
                    self.client.session_generation
                )
                self._configuration_read_for.pop(part, None)
                self._clear_configuration(part)
                _LOGGER.info(
                    "Panel %s not available until the next FlexC session: %s",
                    description,
                    err,
                )
            else:
                # Another error code, an unreadable reply, a FlexC error
                # message that cannot be told apart from a passing fault, or a
                # first timeout (also on the very first read).
                # Only a reply that arrived resets the timeout count.
                if isinstance(err, FlexCCommandTimeout):
                    self._configuration_timeouts[part] = 1
                self._configuration_lost_generation.pop(part, None)
                self._configuration_lost_count.pop(part, None)
                self._configuration_retry[part] = (
                    now + CONFIGURATION_RETRY_AFTER,
                    None,
                )
                self._mark_configuration_stale(part)
                # Never log the reply: it may hold personal data.
                _LOGGER.info(
                    "Panel %s not read (%s); trying again in %d minutes",
                    description,
                    type(err).__name__,
                    CONFIGURATION_RETRY_AFTER // 60,
                )
            return
        except FlexCError as err:
            # A lost connection says nothing about the reply's speed: the
            # count is kept, and a new session may read again at once.
            self._configuration_lost_generation[part] = self.client.session_generation
            self._configuration_lost_count[part] = (
                self._configuration_lost_count.get(part, 0) + 1
            )
            self._configuration_retry[part] = (now + CONFIGURATION_RETRY_AFTER, None)
            self._mark_configuration_stale(part)
            _LOGGER.info(
                "Panel %s not read (%s); trying again in %d minutes",
                description,
                err,
                CONFIGURATION_RETRY_AFTER // 60,
            )
            return
        self._configuration_retry.pop(part, None)
        self._configuration_timeouts.pop(part, None)
        self._configuration_lost_generation.pop(part, None)
        self._configuration_lost_count.pop(part, None)
        self._configuration_stale.discard(part)
        if part == "users":
            if self._configuration_listeners[part] <= 0:
                return
            self.state.users = value
        elif part == "user_profiles":
            self.state.user_profiles = value
        else:
            self.state.calendars, self.state.calendar_exceptions = value
        self._configuration_read_for[part] = stamp
        self._configuration_read_at[part] = now
        self._configuration_read_time[part] = dt_util.utcnow()

    def _drop_users_without_sensor(self) -> None:
        """Forget the users once no enabled sensor shows them (personal
        data). Called at the start of every panel update, before the panel
        is asked anything, so also while it cannot be reached."""
        if self._configuration_listeners["users"] <= 0 and (
            self.state.users or "users" in self._configuration_read_for
        ):
            self.state.users = {}
            self._configuration_stale.discard("users")
            self._configuration_read_time.pop("users", None)
            self._configuration_read_for.pop("users", None)

    def _mark_configuration_stale(self, part: str) -> None:
        """Mark the values kept after a failed read as not refreshed."""
        if part in self._configuration_read_for:
            self._configuration_stale.add(part)

    def _clear_configuration(self, part: str) -> None:
        self._configuration_timeouts.pop(part, None)
        self._configuration_lost_generation.pop(part, None)
        self._configuration_lost_count.pop(part, None)
        self._configuration_stale.discard(part)
        self._configuration_read_time.pop(part, None)
        if part == "users":
            self.state.users = {}
        elif part == "user_profiles":
            self.state.user_profiles = {}
        else:
            self.state.calendars = {}
            self.state.calendar_exceptions = {}

    async def _async_read_system_alerts_locked(self) -> bool:
        """Set panel faults from CMD_STATUS_PANEL; best effort, lock held.

        FlexC events keep updating these faults in real time. This read gives
        them their current state at start-up and once per panel poll, so they
        are not Unknown until a fault or restore event arrives.

        - A reply that says the command is not available or not permitted
          (``STATUS_PANEL_UNSUPPORTED_CODES``) stops the read for this FlexC
          session; a new session tries again.
        - Any other failure leaves the faults as they are and does not fail
          the update and returns False. Only the optional clock setting and
          Ethernet counter read follow it, and only when the panel answered
          (also with an unsupported or unreadable reply), so nothing else uses
          the transport after a timeout here.
        - A fault event received while the read was waiting wins over the
          older snapshot.

        Return True when the panel answered, False after a transport failure.
        """
        # The diagnostic snapshot is current only after a successful read.
        self.state.system_alerts = {}
        self.state.panel_ethernet = {}
        self.state.panel_status_at = None
        generation = self.client.session_generation
        if self._panel_status_unsupported_generation == generation:
            return True
        revisions = dict(self._fault_event_revisions)
        try:
            status = await async_retry_read_once(
                self.client.async_get_panel_status,
                description="reading panel status",
            )
        except FlexMLError as err:
            if is_status_panel_unsupported(err):
                self._panel_status_unsupported_generation = (
                    self.client.session_generation
                )
                _LOGGER.info(
                    "CMD_STATUS_PANEL not available, using events only "
                    "until the next FlexC session: %s",
                    err,
                )
            else:
                _LOGGER.debug("Ignoring unreadable CMD_STATUS_PANEL reply: %s", err)
            return True
        except FlexCError as err:
            _LOGGER.debug("Skipping CMD_STATUS_PANEL in this update: %s", err)
            return False
        self.state.system_alerts = {
            key: asdict(alert) for key, alert in status.alerts.items()
        }
        self.state.panel_ethernet = {
            key: value
            for key, value in status.ethernet.items()
            if key
            in ("FITTED", "STATE", "DHCP_ENABLED", "IP_ADDRESS", "NETMASK", "GATEWAY")
        }
        if self.state.system_alerts or self.state.panel_ethernet:
            self.state.panel_status_at = datetime.now(UTC)
        faults = self.state.faults
        tamper_before = faults.panel_tamper
        for field, alert_key in PANEL_FAULT_ALERTS.items():
            alert = status.alerts.get(alert_key)
            if alert is None:
                continue
            if self._fault_event_revisions.get(field, 0) != revisions.get(field, 0):
                continue
            setattr(faults, field, alert.active)
        tamper = faults.panel_tamper
        if tamper is not None and tamper != tamper_before:
            self._tamper_store.async_delay_save(lambda: {"panel_tamper": tamper}, 1)
        return True

    async def async_read_log(
        self, kind: str, object_id: int | None = None, sub_id: int | None = None
    ) -> list[dict[str, Any]]:
        """Read one panel log (read-only); records are returned newest first.

        Only one log read runs at a time for a panel; a second request while one
        is running raises ``LogReadBusy`` instead of waiting. The read holds the
        operation lock like any other command, so the polling waiting for that
        lock runs before the next log read can start.
        """
        if self._log_read_lock.locked():
            raise LogReadBusy(kind)
        async with self._log_read_lock, self._client_operation_lock:
            await self.client.async_ensure_connected()
            command = build_log_command(
                kind,
                object_id,
                self.client.command_username,
                self.client.command_password,
                sub_id,
            )
            response = await async_retry_read_once(
                partial(self.client.async_send_flexml, command),
                description=f"reading the {kind} log",
            )
        return parse_log(response, kind, dt_util.get_default_time_zone())

    def _set_clock_command(self, sent: list[datetime]) -> Callable[[], str]:
        """Build CMD_SET_CLOCK when it goes out, so no waiting makes it late.

        The command may wait for the FlexC transport; the time is taken only
        when the command is sent. ``sent`` receives the time that was sent.
        """

        def build() -> str:
            local_time = dt_util.now()
            sent.append(local_time)
            return build_set_clock_command(
                local_time, self.client.command_username, self.client.command_password
            )

        return build

    async def _async_keep_clock_in_sync_locked(self) -> bool:
        """Set the panel clock when it is off by more than the limit (lock held).

        Optional and last in the panel update. Sent at most once per
        CLOCK_SYNC_INTERVAL and never repeated within it, also when it failed
        or timed out; a failure is logged and never fails the update. The
        next panel update reads the clock again, so the offset shown is
        always the panel's own. A panel that answers that the command is not
        available or not permitted is not asked again until the integration
        is reloaded or a manual ``set_clock`` succeeds.

        Return False after a transport failure, True otherwise.
        """
        if self._clock_sync_refused or not self.entry.options.get(
            CONF_CLOCK_SYNC, DEFAULT_CLOCK_SYNC
        ):
            return True
        offset = self.state.panel.clock_offset
        if offset is None or abs(offset) <= CLOCK_SYNC_LIMIT:
            return True
        now = time.monotonic()
        if (
            self._clock_synced_at is not None
            and now - self._clock_synced_at < CLOCK_SYNC_INTERVAL
        ):
            return True
        self._clock_synced_at = now
        sent: list[datetime] = []
        try:
            parse_set_clock(
                await self.client.async_send_flexml(self._set_clock_command(sent))
            )
        except FlexCError as err:
            # Timeouts included: the next panel update reconnects if needed.
            _LOGGER.warning("Could not set the SPC panel clock (not repeated): %s", err)
            return False
        except FlexMLReplyError as err:
            if err.code in STATUS_PANEL_UNSUPPORTED_CODES:
                self._clock_sync_refused = True
                _LOGGER.warning(
                    "The panel answered SET_CLOCK with RESULT %s (not available, "
                    "or not in the Command Profile of the FlexC ATS); the clock "
                    "is not set automatically again until the integration is "
                    "reloaded",
                    err.code,
                )
            else:
                _LOGGER.warning("Could not set the SPC panel clock: %s", err)
            return True
        except FlexMLError as err:
            _LOGGER.warning("Could not set the SPC panel clock: %s", err)
            return True
        _LOGGER.info(
            "SPC panel clock was %+d s off; set to %s", offset, sent[-1].isoformat()
        )
        return True

    async def async_set_panel_clock(self) -> int | None:
        """Set the panel clock to Home Assistant's local time, then read it back.

        CMD_SET_CLOCK is sent once and never repeated. The panel summary is
        read afterwards, so the returned clock offset shows the panel's own
        clock rather than an assumed result. When the command got no reply,
        the read-back decides: ``ClockNotConfirmed`` carries the offset read,
        or None when the clock could not be read back either.
        """
        unconfirmed = False
        async with self._client_operation_lock:
            await self.client.async_ensure_connected()
            # A manual attempt also starts the automatic interval, so the
            # automatic setting does not follow right after it.
            self._clock_synced_at = time.monotonic()
            sent: list[datetime] = []
            try:
                parse_set_clock(
                    await self.client.async_send_flexml(self._set_clock_command(sent))
                )
            except FlexCError as err:
                # No reply: the command may or may not have reached the panel.
                unconfirmed = True
                _LOGGER.warning(
                    "SET_CLOCK got no reply (%s); reading the panel clock back "
                    "instead of repeating it",
                    err,
                )
                if isinstance(err, FlexCCommandTimeout):
                    try:
                        await self.client.async_recover_session()
                    except FlexCError as recover_err:
                        _LOGGER.warning(
                            "Could not recover the FlexC session: %s", recover_err
                        )
            else:
                _LOGGER.info("SPC panel clock set to %s", sent[-1].isoformat())
                self._clock_sync_refused = False
            try:
                summary = await async_retry_read_once(
                    self.client.async_get_panel_summary,
                    description="reading the panel clock after SET_CLOCK",
                )
            except (FlexCError, FlexMLError) as err:
                if unconfirmed:
                    raise ClockNotConfirmed(None) from err
                # The panel accepted the command; only the check failed.
                _LOGGER.warning("Could not read the panel clock back: %s", err)
                return None
            if not summary:
                # Keep the panel state, as the regular update does.
                if unconfirmed:
                    raise ClockNotConfirmed(None)
                return None
            self.state.panel = _panel_state_from_summary(summary, dt_util.now())
        self.async_update_listeners()
        offset = self.state.panel.clock_offset
        if unconfirmed:
            raise ClockNotConfirmed(offset)
        return offset

    async def async_restore_door_history(self) -> None:
        """Load historical access only, without creating any door entities."""
        try:
            saved = await self._door_history_store.async_load()
        except (HomeAssistantError, KeyError, OSError, TypeError, ValueError):
            _LOGGER.warning("Could not restore SPC door access history")
            return
        if not isinstance(saved, dict):
            return
        for raw_id, value in saved.items():
            door_id = _int_value(raw_id)
            if (
                door_id is None
                or not 1 <= door_id <= DOOR_DISCOVERY_MAX_ID
                or not isinstance(value, dict)
            ):
                continue
            event_id = value.get("event_id")
            raw_time = value.get("received_at")
            if (
                not isinstance(event_id, int)
                or event_id not in DOOR_ACCESS_EVENTS
                or not isinstance(raw_time, str)
            ):
                continue
            try:
                timestamp = datetime.fromisoformat(raw_time)
            except ValueError:
                continue
            if timestamp.tzinfo is None:
                continue
            user_id = value.get("user_id")
            self._door_history.setdefault(
                door_id,
                DoorAccessRecord(
                    event_id,
                    timestamp,
                    user_id
                    if isinstance(user_id, int) and not isinstance(user_id, bool)
                    else None,
                ),
            )

    def _save_door_history(self) -> dict[str, Any]:
        """Serialize only the last access event per door."""
        return {
            str(door_id): {
                "event_id": record.event_id,
                "received_at": record.received_at.isoformat(),
                "user_id": record.user_id,
            }
            for door_id, record in self._door_history.items()
        }

    def _merge_door_history(self, door: DoorState) -> None:
        """Restore history for a discovered door without replacing a live event."""
        if door.last_access_at is not None:
            return
        if (record := self._door_history.get(door.door_id)) is not None:
            door.last_access_event = record.event_id
            door.last_access_at = record.received_at
            door.last_access_user_id = record.user_id

    def _remember_door_access(self, door: DoorState) -> None:
        """Persist the latest observed access event, never contact or DRS states."""
        if (
            door.last_access_event is None
            or door.last_access_event not in DOOR_ACCESS_EVENTS
            or door.last_access_at is None
        ):
            return
        self._door_history[door.door_id] = DoorAccessRecord(
            door.last_access_event, door.last_access_at, door.last_access_user_id
        )
        self._door_history_changed = True
        self._door_history_store.async_delay_save(self._save_door_history, 1)

    async def async_flush_door_history(self) -> None:
        """Flush a pending access event on integration unload or reload."""
        if not self._door_history_changed:
            return
        try:
            await self._door_history_store.async_save(self._save_door_history())
        except (HomeAssistantError, OSError, TypeError, ValueError):
            _LOGGER.warning("Could not save SPC door access history")
        else:
            self._door_history_changed = False

    async def async_restore_area_history(self) -> None:
        """Restore persisted area history, never stale operating modes."""
        try:
            saved = await self._area_history_store.async_load()
        except Exception:
            _LOGGER.exception("Could not restore SPC area history")
            return
        if not isinstance(saved, dict):
            return
        for raw_id, value in saved.items():
            area_id = _int_value(raw_id)
            if area_id is None or not isinstance(value, dict):
                continue
            history: dict[str, Any] = {}
            for kind in ("arm", "disarm"):
                raw_time = value.get(f"last_{kind}_time")
                if not isinstance(raw_time, str):
                    continue
                try:
                    timestamp = datetime.fromisoformat(raw_time)
                except ValueError:
                    continue
                if timestamp.tzinfo is None:
                    continue
                history[f"last_{kind}_time"] = timestamp
                history[f"last_{kind}_user_id"] = _int_value(
                    value.get(f"last_{kind}_user_id")
                )
                name = value.get(f"last_{kind}_user_name")
                history[f"last_{kind}_user_name"] = (
                    name if isinstance(name, str) else None
                )
                history[f"last_{kind}_user_display_name"] = history[
                    f"last_{kind}_user_name"
                ]
            if history:
                self._area_history[area_id] = history

    def _save_area_history(self) -> dict[str, Any]:
        """Persist timestamps and identities only, never raw event data."""
        saved: dict[str, Any] = {}
        for area_id, history in self._area_history.items():
            item: dict[str, Any] = {}
            for kind in ("arm", "disarm"):
                timestamp = history.get(f"last_{kind}_time")
                if not isinstance(timestamp, datetime):
                    continue
                item[f"last_{kind}_time"] = timestamp.isoformat()
                item[f"last_{kind}_user_id"] = history.get(f"last_{kind}_user_id")
                item[f"last_{kind}_user_name"] = history.get(f"last_{kind}_user_name")
            if item:
                saved[str(area_id)] = item
        return saved

    def _display_user_name(
        self, user_id: int | None, raw_name: str | None
    ) -> str | None:
        """Apply user aliases without changing the raw SPC identity."""
        return display_user_name(
            user_id,
            raw_name,
            self.entry.options.get(CONF_USER_ALIASES, {}),
            self._user_names,
        )

    def _merge_area_history(self, area: AreaState) -> None:
        """Retain event history when area polling rebuilds the state object."""
        history = self._area_history.get(area.area_id, {})
        for kind in ("arm", "disarm"):
            history[f"last_{kind}_user_display_name"] = self._display_user_name(
                history.get(f"last_{kind}_user_id"),
                history.get(f"last_{kind}_user_name"),
            )
            for suffix in ("time", "user_id", "user_name", "user_display_name"):
                field = f"last_{kind}_{suffix}"
                if field in history:
                    setattr(area, field, history[field])

    def _apply_area_history_event(self, event: dict[str, str]) -> bool:
        """Track arm/disarm events without accepting duplicates or stale events."""
        event_id = _int_value(event.get("EV_ID"))
        area_id = _int_value(event.get("AREA_ID"))
        if event_id not in (3501, 3502, 3503, 3504) or area_id is None:
            return False
        area = self.state.areas.get(area_id)
        if area is None:
            return False
        timestamp = _spc_datetime(
            event.get("TIMESTAMP"), dt_util.get_default_time_zone()
        )
        if timestamp is None:
            return False
        history = self._area_history.setdefault(area_id, {})
        timestamps = [
            history.get(field) for field in ("last_arm_time", "last_disarm_time")
        ]
        newest = max(
            (value for value in timestamps if isinstance(value, datetime)),
            default=None,
        )
        if newest is not None and timestamp <= newest:
            return False
        kind = "disarm" if event_id == 3501 else "arm"
        user_name = event.get("USER_NAME") or None
        history.update(
            {
                f"last_{kind}_time": timestamp,
                f"last_{kind}_user_id": _int_value(event.get("USER_ID")),
                f"last_{kind}_user_name": user_name,
                f"last_{kind}_user_display_name": self._display_user_name(
                    _int_value(event.get("USER_ID")), user_name
                ),
            }
        )
        self._merge_area_history(area)
        self._area_history_store.async_delay_save(self._save_area_history, 1)
        return True

    def _handle_session_ready(self, generation: int) -> None:
        """Schedule state reconciliation after a replacement FlexC session."""
        if not self._discovery_requested or not self._discovery_complete:
            return
        self._pending_reconcile_generation = max(
            self._pending_reconcile_generation, generation
        )
        if (
            self._reconnect_reconcile_task is not None
            and not self._reconnect_reconcile_task.done()
        ):
            return
        self._reconnect_reconcile_task = self.entry.async_create_background_task(
            self.hass,
            self._async_reconcile_after_reconnect(),
            name=f"{DOMAIN} reconnect reconciliation",
            eager_start=False,
        )

    async def _async_reconcile_after_reconnect(self) -> None:
        """Refresh known live state after the SPC establishes a new session."""
        try:
            while self._pending_reconcile_generation > self._last_reconciled_generation:
                generation = self._pending_reconcile_generation
                started = asyncio.get_running_loop().time()
                _LOGGER.info(
                    "FlexC state reconciliation started after connection #%d",
                    generation,
                )
                try:
                    async with self._client_operation_lock:
                        await self.client.async_ensure_connected()
                        changed = await self._async_reconcile_known_state_locked()
                except asyncio.CancelledError:
                    raise
                except (FlexCError, FlexMLError) as err:
                    _LOGGER.warning(
                        "FlexC state reconciliation for connection #%d was interrupted: %s",
                        generation,
                        err,
                    )
                    return

                if self._pending_reconcile_generation != generation:
                    _LOGGER.info(
                        "FlexC state reconciliation for connection #%d completed "
                        "after connection #%d became ready; a fresh reconciliation "
                        "will follow",
                        generation,
                        self._pending_reconcile_generation,
                    )
                self._last_reconciled_generation = generation
                if changed:
                    self.async_set_updated_data(self.state)
                elapsed = asyncio.get_running_loop().time() - started
                _LOGGER.info(
                    "FlexC state reconciliation completed after connection #%d "
                    "in %.3fs (changed=%s)",
                    generation,
                    elapsed,
                    changed,
                )
        finally:
            self._reconnect_reconcile_task = None
            if self._pending_reconcile_generation > self._last_reconciled_generation:
                self._handle_session_ready(self._pending_reconcile_generation)

    async def _async_reconcile_known_state_locked(self) -> bool:
        """Refresh known base states while the shared operation lock is held."""
        changed = False
        timezone = dt_util.get_default_time_zone()

        if self._area_discovery_complete and self._detected_area_ids:
            area_ids = sorted(self._detected_area_ids)
            raw_areas = await async_retry_read_once(
                lambda: self.client.async_get_area_status(area_ids),
                description="reconciling areas after reconnect",
            )
            for raw_area in raw_areas:
                area = _area_state_from_status(raw_area, timezone)
                previous_area = self.state.areas.get(area.area_id)
                if previous_area is not None:
                    # Some reconnect responses omit history attributes. Absence
                    # does not mean the panel cleared its previous history.
                    history_fields = {
                        "LAST_SET_TIME": "last_set_time",
                        "LAST_SET_USER_ID": "last_set_user_id",
                        "LAST_SET_USER_NAME": "last_set_user_name",
                        "LAST_UNSET_TIME": "last_unset_time",
                        "LAST_UNSET_USER_ID": "last_unset_user_id",
                        "LAST_UNSET_USER_NAME": "last_unset_user_name",
                        "LAST_ALARM": "last_alarm",
                    }
                    for raw_key, field_name in history_fields.items():
                        if raw_key not in raw_area and raw_key in previous_area.raw:
                            area.raw[raw_key] = previous_area.raw[raw_key]
                            setattr(
                                area, field_name, getattr(previous_area, field_name)
                            )
                if previous_area is None or previous_area.raw != area.raw:
                    if previous_area is None:
                        _LOGGER.info(
                            "Area %d discovered during reconnect", area.area_id
                        )
                    else:
                        changes = _area_reconciliation_changes(
                            previous_area.raw, area.raw
                        )
                        _LOGGER.info(
                            "Area %d reconciliation after reconnect: %s",
                            area.area_id,
                            ", ".join(changes),
                        )
                    changed = True
                self._reconcile_area_intrusion(area, previous_area)
                self._merge_area_history(area)
                self.state.areas[area.area_id] = area

        if self._zone_discovery_complete and self._detected_zone_ids:
            zone_ids = sorted(self._detected_zone_ids)
            for index in range(0, len(zone_ids), ZONE_POLL_BATCH_SIZE):
                batch = zone_ids[index : index + ZONE_POLL_BATCH_SIZE]
                raw_zones = await async_retry_read_once(
                    partial(self.client.async_get_zone_status, batch),
                    description=f"reconciling zones {batch[0]}..{batch[-1]} after reconnect",
                )
                for raw_zone in raw_zones:
                    zone = _zone_state_from_status(raw_zone)
                    previous_zone = self.state.zones.get(zone.zone_id)
                    event_changed = _reconcile_zone_event_state(zone, previous_zone)
                    if (
                        previous_zone is None
                        or previous_zone.raw != zone.raw
                        or event_changed
                    ):
                        changed = True
                    self.state.zones[zone.zone_id] = zone

        if self._xbus_discovery_complete:
            raw_devices = await async_retry_read_once(
                partial(async_get_xbus_status, self.client),
                description="reconciling X-BUS devices after reconnect",
            )
            seen_serials: set[str] = set()
            for raw_device in raw_devices:
                serial = raw_device.get("SN")
                if not serial:
                    continue
                previous_xbus = self.state.xbus_devices.get(serial)
                device = _xbus_device_state_from_status(raw_device, previous_xbus)
                if device is None:
                    continue
                seen_serials.add(serial)
                if previous_xbus is None or previous_xbus.raw != device.raw:
                    changed = True
                self.state.xbus_devices[serial] = device
            missing_serials = set(self.state.xbus_devices) - seen_serials
            for serial in missing_serials:
                del self.state.xbus_devices[serial]
                changed = True
            if seen_serials != self._detected_xbus_serials:
                self._detected_xbus_serials = seen_serials
                changed = True

        return changed

    async def _async_update_data(self) -> SpcState:
        self._drop_users_without_sensor()
        try:
            async with self._client_operation_lock:
                await self.client.async_ensure_connected()
                summary = await async_retry_read_once(
                    self.client.async_get_panel_summary,
                    description="reading panel summary",
                )
                if summary:
                    self.state.panel = _panel_state_from_summary(summary, dt_util.now())
                alerts = await async_retry_read_once(
                    self.client.async_get_alert_status,
                    description="reading panel alerts",
                )
                if not alerts:
                    self.state.faults.modem_1_fault = False
                    self.state.faults.modem_1_line_fault = False
                    self.state.faults.rf_jamming = False
                    self.state.faults.xbus_battery_fault = False
                    self.state.faults.xbus_mains_fault = False
                timezone = dt_util.get_default_time_zone()
                if self._ats_discovery_complete:
                    for ats_id in sorted(self._detected_ats_ids):
                        try:
                            ats_status = await async_retry_read_once(
                                partial(self.client.async_get_flexc_ats_status, ats_id),
                                description=f"reading ATS {ats_id}",
                            )
                        except FlexMLError as err:
                            _LOGGER.debug(
                                "Ignoring unavailable previously detected FlexC ATS %d: %s",
                                ats_id,
                                err,
                            )
                            continue
                        if ats_status:
                            ats = _ats_state_from_status(ats_status, timezone)
                            self.state.ats[ats.ats_id] = ats
                if self._area_discovery_complete and self._detected_area_ids:
                    area_ids = sorted(self._detected_area_ids)
                    raw_areas = await async_retry_read_once(
                        lambda: self.client.async_get_area_status(area_ids),
                        description="reading area status",
                    )
                    for raw_area in raw_areas:
                        area = _area_state_from_status(raw_area, timezone)
                        previous = self.state.areas.get(area.area_id)
                        if previous is not None and previous.mode != area.mode:
                            _LOGGER.warning(
                                "SPC area reconciliation changed mode: area_id=%d name=%r %s -> %s",
                                area.area_id,
                                area.name,
                                previous.mode,
                                area.mode,
                            )
                        self._reconcile_area_intrusion(area, previous)
                        self._merge_area_history(area)
                        self.state.areas[area.area_id] = area
                # Optional and last: see _async_read_system_alerts_locked.
                # The clock is set only on an offset read in this update.
                if await self._async_read_system_alerts_locked() and (
                    not summary or await self._async_keep_clock_in_sync_locked()
                ):
                    if await self._async_read_ethernet_counters_locked():
                        await self._async_read_configuration_locked()
                else:
                    # No usable transport: do not keep showing old counters,
                    # and read them again as soon as the panel answers.
                    self.state.ethernet_counters = {}
                    self.state.ethernet_totals = {}
                    self._ethernet_history_generation = None
                    self._ethernet_counters_read_at = None

            if self._discovery_requested and not self._discovery_complete:
                self._schedule_discovery()
            return self.state
        except FlexCError as err:
            raise UpdateFailed(f"FlexC update failed: {err}") from err

    @property
    def _discovery_complete(self) -> bool:
        return (
            self._ats_discovery_complete
            and self._area_discovery_complete
            and self._zone_discovery_complete
            and self._door_discovery_complete
            and self._xbus_discovery_complete
        )

    def async_start_background_discovery(self) -> None:
        self._discovery_requested = True
        self._schedule_discovery()

    def _schedule_discovery(self) -> None:
        if self._discovery_complete:
            return
        if self._discovery_task is not None and not self._discovery_task.done():
            return
        self._discovery_task = self.entry.async_create_background_task(
            self.hass,
            self._async_discover_panel_objects(),
            name=f"{DOMAIN} discovery",
            eager_start=False,
        )

    async def _async_discover_panel_objects(self) -> None:
        try:
            timezone = dt_util.get_default_time_zone()
            async with self._client_operation_lock:
                await self.client.async_ensure_connected()
                detected_ats_ids: set[int] = set()
                for ats_id in ATS_IDS:
                    try:
                        ats_status = await async_retry_read_once(
                            partial(self.client.async_get_flexc_ats_status, ats_id),
                            description=f"discovering ATS {ats_id}",
                        )
                    except FlexMLError as err:
                        _LOGGER.debug("FlexC ATS %d not detected: %s", ats_id, err)
                        continue
                    if ats_status:
                        ats = _ats_state_from_status(ats_status, timezone)
                        self.state.ats[ats.ats_id] = ats
                        detected_ats_ids.add(ats.ats_id)
                self._detected_ats_ids.update(detected_ats_ids)
                self._ats_discovery_complete = True
                detected_area_ids: set[int] = set()
                raw_areas = await async_retry_read_once(
                    lambda: async_discover_areas(self.client, AREA_DISCOVERY_MAX_ID),
                    description="discovering areas",
                )
                for raw_area in raw_areas:
                    area = _area_state_from_status(raw_area, timezone)
                    self._merge_area_history(area)
                    self.state.areas[area.area_id] = area
                    detected_area_ids.add(area.area_id)
                self._detected_area_ids.update(detected_area_ids)
                self._area_discovery_complete = True
                detected_zone_ids: set[int] = set()
                raw_zones = await async_retry_read_once(
                    lambda: async_discover_zones(self.client, ZONE_DISCOVERY_MAX_ID),
                    description="discovering zones",
                )
                for raw_zone in raw_zones:
                    zone = _zone_state_from_status(raw_zone)
                    self.state.zones[zone.zone_id] = zone
                    detected_zone_ids.add(zone.zone_id)
                self._detected_zone_ids.update(detected_zone_ids)
                self._zone_discovery_complete = True
                detected_door_ids: set[int] = set()
                raw_doors = await async_retry_read_once(
                    lambda: async_discover_doors(self.client, DOOR_DISCOVERY_MAX_ID),
                    description="discovering doors",
                )
                for raw_door in raw_doors:
                    door = _door_state_from_status(raw_door)
                    door.keep_from(self.state.doors.get(door.door_id))
                    self._merge_door_history(door)
                    self.state.doors[door.door_id] = door
                    detected_door_ids.add(door.door_id)
                self._detected_door_ids.update(detected_door_ids)
                self._door_discovery_complete = True
                detected_xbus_serials: set[str] = set()
                raw_xbus_devices = await async_retry_read_once(
                    partial(async_get_xbus_status, self.client),
                    description="discovering X-BUS devices",
                )
                for raw_device in raw_xbus_devices:
                    serial = raw_device.get("SN")
                    if not serial:
                        _LOGGER.warning(
                            "Ignoring X-BUS ENETNODE without a serial number: %s",
                            raw_device,
                        )
                        continue
                    previous = self.state.xbus_devices.get(serial)
                    device = _xbus_device_state_from_status(raw_device, previous)
                    if device is None:
                        continue
                    self.state.xbus_devices[serial] = device
                    detected_xbus_serials.add(serial)
                self._detected_xbus_serials = detected_xbus_serials
                self._xbus_discovery_complete = True
                # Resolve only users referenced by restored events; do not scan
                # the whole user database or persist sensitive user configuration.
                known_user_ids = {
                    user_id
                    for history in self._area_history.values()
                    for kind in ("arm", "disarm")
                    if isinstance((user_id := history.get(f"last_{kind}_user_id")), int)
                    and 1 <= user_id <= 9999
                }
                for user_id in sorted(known_user_ids):
                    try:
                        name = await self.client.async_get_user_name(user_id)
                    except (FlexCError, FlexMLError, ValueError):
                        # Responses may contain private fields: never log them.
                        continue
                    if name:
                        self._user_names[user_id] = name
                for area in self.state.areas.values():
                    self._merge_area_history(area)
            _LOGGER.info(
                "FlexC discovery completed: ATS=%s areas=%s zones=%s doors=%s X-BUS=%s",
                sorted(self._detected_ats_ids),
                sorted(self._detected_area_ids),
                sorted(self._detected_zone_ids),
                sorted(self._detected_door_ids),
                sorted(self._detected_xbus_serials),
            )
            self.async_set_updated_data(self.state)
            self._schedule_zone_polling()
            self._schedule_xbus_polling()
        except asyncio.CancelledError:
            raise
        except (FlexCError, FlexMLError) as err:
            _LOGGER.debug("FlexC background discovery interrupted: %s", err)
        finally:
            current_task = asyncio.current_task()
            if self._discovery_task is current_task:
                self._discovery_task = None

    def _should_run_polling(self) -> bool:
        """Allow polling only while discovery is active and HA is running."""
        return self._discovery_requested and self.hass.state not in (
            CoreState.stopping,
            CoreState.stopped,
        )

    def _schedule_zone_polling(self) -> None:
        if not self._should_run_polling():
            return
        if not self._zone_discovery_complete or not self._detected_zone_ids:
            return
        if self._zone_poll_task is not None and not self._zone_poll_task.done():
            return
        self._zone_poll_task = self.entry.async_create_background_task(
            self.hass,
            self._async_zone_poll_loop(),
            name=f"{DOMAIN} zone polling",
            eager_start=False,
        )

    async def _async_zone_poll_loop(self) -> None:
        """Poll zones without allowing one malformed reply to stop live updates."""
        _LOGGER.debug("SPC zone polling started")
        previous_poll_started: float | None = None
        poll_loop_started = asyncio.get_running_loop().time()
        try:
            while True:
                await asyncio.sleep(
                    poll_delay_for_phase(ZONE_POLL_PHASE, ZONE_POLL_INTERVAL)
                )
                if not self._zone_discovery_complete:
                    continue
                zone_ids = sorted(self._detected_zone_ids)
                if not zone_ids:
                    continue
                try:
                    # Temporary beta timing diagnostics; no scheduling changes.
                    clock = asyncio.get_running_loop()
                    poll_started = clock.time()
                    interval_ms = (
                        (poll_started - previous_poll_started) * 1000
                        if previous_poll_started is not None
                        else None
                    )
                    previous_poll_started = poll_started
                    raw_zones: list[dict[str, str]] = []
                    poll_event_generations: dict[int, int] = {}
                    batch_timings: list[tuple[int, int, float]] = []
                    # Release the coordinator operation lock between batches
                    # so area/door/user commands are not queued behind an
                    # entire zone scan. Each individual batch remains atomic.
                    lock_wait_total_ms = 0.0
                    resync_wait_total_ms = 0.0
                    for index in range(0, len(zone_ids), ZONE_POLL_BATCH_SIZE):
                        batch = zone_ids[index : index + ZONE_POLL_BATCH_SIZE]
                        # A spontaneous EVENT invalidates the command context.
                        # Wait for the next SPC POLL *before* taking the shared
                        # coordinator lock, so other tasks are not blocked by
                        # this zone poll while the transport resynchronizes.
                        # The command layer rechecks the context under its own
                        # lock to handle races with newer EVENTs.
                        resync_wait_total_ms += (
                            await self.client.async_wait_for_event_resync()
                        )
                        waiting_since = clock.time()
                        async with self._client_operation_lock:
                            lock_wait_total_ms += (clock.time() - waiting_since) * 1000
                            await self.client.async_ensure_connected()
                            request_started = clock.time()
                            generations_before_read = {
                                zone_id: self._pir_event_generation.get(zone_id, 0)
                                for zone_id in batch
                            }
                            batch_zones = await async_retry_read_once(
                                partial(self.client.async_get_zone_status, batch),
                                description=f"polling zones {batch[0]}..{batch[-1]}",
                            )
                            batch_timings.append(
                                (
                                    batch[0],
                                    batch[-1],
                                    (clock.time() - request_started) * 1000,
                                )
                            )
                            raw_zones.extend(batch_zones)
                            poll_event_generations.update(generations_before_read)
                    read_finished = clock.time()
                    lock_wait_ms = lock_wait_total_ms
                    read_ms = sum(batch_ms for _, _, batch_ms in batch_timings)
                    interval_display = (
                        round(interval_ms, 1) if interval_ms is not None else None
                    )
                    level = slow_read_log_level(read_ms)
                    in_startup_grace = (
                        _pir_slow_poll_log_level(clock.time() - poll_loop_started)
                        == logging.DEBUG
                    )
                    if level is not None and in_startup_grace:
                        # Keep slow-read history, but avoid startup-only warnings.
                        level = logging.DEBUG
                    if level is not None:
                        burst = self.pir_slow_reads.record(
                            read_ms,
                            interval_ms=interval_ms,
                            lock_wait_ms=lock_wait_ms,
                            resync_wait_ms=resync_wait_total_ms,
                            batches=batch_timings,
                            log_level=level,
                            startup_grace=in_startup_grace,
                        )
                        _LOGGER.log(
                            level,
                            "FlexC PIR poll slow: interval_ms=%s lock_wait_ms=%.1f "
                            "read_ms=%.1f resync_wait_ms=%.1f batches=%s",
                            interval_display,
                            lock_wait_ms,
                            read_ms,
                            resync_wait_total_ms,
                            batch_timings,
                        )
                        if burst is not None and not in_startup_grace:
                            _LOGGER.warning(
                                "FlexC PIR repeated slow reads: count=%d "
                                "window_seconds=60 max_read_ms=%.1f",
                                burst[0],
                                burst[1],
                            )
                        self.async_update_listeners()
                    elif (
                        lock_wait_ms >= 1000
                        or resync_wait_total_ms >= 1000
                        or (interval_ms is not None and interval_ms >= 2000)
                    ):
                        _LOGGER.debug(
                            "FlexC PIR poll delayed: interval_ms=%s "
                            "resync_wait_ms=%.1f lock_wait_ms=%.1f read_ms=%.1f",
                            interval_display,
                            resync_wait_total_ms,
                            lock_wait_ms,
                            read_ms,
                        )

                    changed = False
                    restored_area_ids: set[int] = set()
                    for raw_zone in raw_zones:
                        zone = _zone_state_from_status(raw_zone)
                        previous = self.state.zones.get(zone.zone_id)
                        if (
                            previous is not None
                            and previous.zone_type in (0, 1, 2, 30)
                            and self._pir_event_generation.get(zone.zone_id, 0)
                            != poll_event_generations.get(zone.zone_id, 0)
                        ):
                            # The response may predate a live EVENT received
                            # during this request. Keep the newer PIR state;
                            # a subsequent poll will reconcile it.
                            zone.logic_input = previous.logic_input
                        event_changed = _reconcile_zone_event_state(zone, previous)
                        # Temporary beta diagnostic: log motion-zone changes only.
                        # A nonzero actuation counter may reveal motion that
                        # returned to idle before the status read completed.
                        if zone.zone_type in (0, 1, 2, 30) and previous is not None:
                            input_changed = previous.logic_input != zone.logic_input
                            actuations_changed = (
                                previous.actuations_since_last_read
                                != zone.actuations_since_last_read
                            )
                            if input_changed or actuations_changed:
                                _LOGGER.debug(
                                    "FlexC PIR diagnostic: ZONE_ID=%s "
                                    "LOGIC_INPUT=%s->%s ACTUATIONS=%s->%s "
                                    "interval_ms=%s lock_wait_ms=%.1f read_ms=%.1f "
                                    "batches=%s",
                                    zone.zone_id,
                                    previous.logic_input,
                                    zone.logic_input,
                                    previous.actuations_since_last_read,
                                    zone.actuations_since_last_read,
                                    interval_display,
                                    lock_wait_ms,
                                    read_ms,
                                    batch_timings,
                                )
                        # Diagnostic only: track SPC zone status while an area
                        # retains an intrusion. Do not infer alarm clearance here.
                        area = (
                            self.state.areas.get(zone.area_id)
                            if zone.area_id is not None
                            else None
                        )
                        if (
                            _LOGGER.isEnabledFor(logging.DEBUG)
                            and area is not None
                            and area.alarm_event_active
                        ):
                            before_status = (
                                (
                                    previous.alarm_state,
                                    previous.proc_state,
                                    previous.restore_allowed,
                                )
                                if previous is not None
                                else None
                            )
                            after_status = (
                                zone.alarm_state,
                                zone.proc_state,
                                zone.restore_allowed,
                            )
                            if before_status != after_status:
                                _LOGGER.debug(
                                    "FlexC zone restore diagnostic: "
                                    "AREA_ID=%s ZONE_ID=%s "
                                    "before=%s after=%s",
                                    zone.area_id,
                                    zone.zone_id,
                                    before_status,
                                    after_status,
                                )
                        if (
                            event_changed
                            or previous is None
                            or (
                                previous.input_state != zone.input_state
                                or previous.logic_input != zone.logic_input
                                or previous.proc_state != zone.proc_state
                                or previous.status != zone.status
                                or previous.alarm_state != zone.alarm_state
                                or previous.inhibited != zone.inhibited
                                or previous.restore_allowed != zone.restore_allowed
                                or previous.actuations_since_last_read
                                != zone.actuations_since_last_read
                            )
                        ):
                            changed = True
                        # A restore event may arrive after polling already
                        # observed ALARM_STATE=0. Keep its pending confirmation
                        # until the next authoritative zone-status response.
                        if (
                            zone.area_id is not None
                            and (zone.area_id, zone.zone_id)
                            in self._pending_zone_restores
                        ):
                            restored_area_ids.add(zone.area_id)
                        self.state.zones[zone.zone_id] = zone
                    polled_zone_ids = {
                        _int_value(raw.get("ZONE_ID")) for raw in raw_zones
                    }
                    for area_id in restored_area_ids:
                        area = self.state.areas.get(area_id)
                        if (
                            area is None
                            or area.mode in (None, 0)
                            or not area.alarm_event_active
                        ):
                            continue
                        # Remove only individually confirmed restored zones;
                        # preserve the area alarm until the last one is cleared.
                        restored_zones = {
                            zone_id
                            for zone_id in area.triggered_alarm_zones
                            if (
                                (known_zone := self.state.zones.get(zone_id))
                                is not None
                                and known_zone.area_id == area_id
                                and known_zone.alarm_state == 0
                                and (area_id, zone_id) in self._pending_zone_restores
                                and zone_id in polled_zone_ids
                            )
                        }
                        if not restored_zones:
                            continue
                        area.triggered_alarm_zones.difference_update(restored_zones)
                        self._pending_zone_restores.difference_update(
                            {(area_id, zone_id) for zone_id in restored_zones}
                        )
                        # Active intrusion is cleared by FlexC return events, not
                        # by a restored alarm status alone.
                        _LOGGER.debug(
                            "FlexC confirmed zone alarm restoration: "
                            "AREA_ID=%s RESTORED=%s REMAINING=%s",
                            area_id,
                            tuple(sorted(restored_zones)),
                            tuple(sorted(area.triggered_alarm_zones)),
                        )
                        if (
                            not area.triggered_alarm_zones
                            and not area.active_alarm_zones
                        ):
                            area.alarm_event_active = False
                        changed = True
                    if changed:
                        publish_started = clock.time()
                        self.async_set_updated_data(self.state)
                        _LOGGER.debug(
                            "FlexC PIR publish diagnostic: processing_ms=%.1f "
                            "publish_call_ms=%.1f total_ms=%.1f",
                            (publish_started - read_finished) * 1000,
                            (clock.time() - publish_started) * 1000,
                            (clock.time() - poll_started) * 1000,
                        )
                except asyncio.CancelledError:
                    raise
                except (FlexCError, FlexMLError) as err:
                    _LOGGER.debug("SPC zone polling failed: %s", err)
                except Exception:
                    _LOGGER.exception(
                        "Unexpected error while polling SPC zones; polling will continue"
                    )
        except asyncio.CancelledError:
            if self._should_run_polling():
                _LOGGER.warning(
                    "SPC zone polling cancelled: entry_state=%s hass_state=%s discovery_requested=%s",
                    self.entry.state,
                    self.hass.state,
                    self._discovery_requested,
                )
            else:
                _LOGGER.debug(
                    "SPC zone polling cancelled: entry_state=%s hass_state=%s discovery_requested=%s",
                    self.entry.state,
                    self.hass.state,
                    self._discovery_requested,
                )
            raise
        finally:
            _LOGGER.debug("SPC zone polling stopped")
            current_task = asyncio.current_task()
            if self._zone_poll_task is current_task:
                self._zone_poll_task = None
                if self._should_run_polling():
                    _LOGGER.warning("SPC zone polling stopped unexpectedly; restarting")
                    self._schedule_zone_polling()

    def _schedule_xbus_polling(self) -> None:
        """Start periodic aggregate X-BUS reconciliation."""
        if not self._should_run_polling():
            return
        if not self._xbus_discovery_complete:
            return
        if self._xbus_poll_task is not None and not self._xbus_poll_task.done():
            return
        self._xbus_poll_task = self.entry.async_create_background_task(
            self.hass,
            self._async_xbus_poll_loop(),
            name=f"{DOMAIN} X-BUS polling",
            eager_start=False,
        )

    async def _async_xbus_poll_loop(self) -> None:
        """Periodically reconcile X-BUS inventory and raw status fields."""
        _LOGGER.debug("SPC X-BUS polling started")
        try:
            while True:
                await asyncio.sleep(
                    poll_delay_for_phase(XBUS_POLL_PHASE, XBUS_POLL_INTERVAL)
                )
                if not self._xbus_discovery_complete:
                    continue
                try:
                    async with self._client_operation_lock:
                        await self.client.async_ensure_connected()
                        raw_devices = await async_retry_read_once(
                            partial(async_get_xbus_status, self.client),
                            description="polling X-BUS devices",
                        )

                    changed = False
                    seen_serials: set[str] = set()
                    for raw_device in raw_devices:
                        serial = raw_device.get("SN")
                        if not serial:
                            _LOGGER.warning(
                                "Ignoring X-BUS ENETNODE without a serial number: %s",
                                raw_device,
                            )
                            continue
                        previous = self.state.xbus_devices.get(serial)
                        device = _xbus_device_state_from_status(raw_device, previous)
                        if device is None:
                            continue
                        seen_serials.add(serial)
                        if previous is None or previous.raw != device.raw:
                            changed = True
                        self.state.xbus_devices[serial] = device

                    missing_serials = set(self.state.xbus_devices) - seen_serials
                    if missing_serials:
                        changed = True
                        for serial in missing_serials:
                            del self.state.xbus_devices[serial]

                    if seen_serials != self._detected_xbus_serials:
                        self._detected_xbus_serials = seen_serials
                        changed = True

                    if changed:
                        self.async_set_updated_data(self.state)
                except asyncio.CancelledError:
                    raise
                except (FlexCError, FlexMLError) as err:
                    _LOGGER.debug("SPC X-BUS polling failed: %s", err)
                except Exception:
                    _LOGGER.exception(
                        "Unexpected error while polling SPC X-BUS; polling will continue"
                    )
        except asyncio.CancelledError:
            if self._should_run_polling():
                _LOGGER.warning(
                    "SPC X-BUS polling cancelled: entry_state=%s hass_state=%s discovery_requested=%s",
                    self.entry.state,
                    self.hass.state,
                    self._discovery_requested,
                )
            else:
                _LOGGER.debug(
                    "SPC X-BUS polling cancelled: entry_state=%s hass_state=%s discovery_requested=%s",
                    self.entry.state,
                    self.hass.state,
                    self._discovery_requested,
                )
            raise
        finally:
            _LOGGER.debug("SPC X-BUS polling stopped")
            current_task = asyncio.current_task()
            if self._xbus_poll_task is current_task:
                self._xbus_poll_task = None
                if self._should_run_polling():
                    _LOGGER.warning(
                        "SPC X-BUS polling stopped unexpectedly; restarting"
                    )
                    self._schedule_xbus_polling()

    async def async_shutdown(self) -> None:
        self._discovery_requested = False
        zone_task = self._zone_poll_task
        self._zone_poll_task = None
        if zone_task is not None and not zone_task.done():
            zone_task.cancel()
            with suppress(asyncio.CancelledError):
                await zone_task
        xbus_task = self._xbus_poll_task
        self._xbus_poll_task = None
        if xbus_task is not None and not xbus_task.done():
            xbus_task.cancel()
            with suppress(asyncio.CancelledError):
                await xbus_task
        reconcile_task = self._reconnect_reconcile_task
        self._reconnect_reconcile_task = None
        if reconcile_task is not None and not reconcile_task.done():
            reconcile_task.cancel()
            with suppress(asyncio.CancelledError):
                await reconcile_task
        discovery_task = self._discovery_task
        self._discovery_task = None
        if discovery_task is not None and not discovery_task.done():
            discovery_task.cancel()
            with suppress(asyncio.CancelledError):
                await discovery_task
        await self.client.async_close()
        if self._ethernet_history_changed:
            try:
                await self._ethernet_history_store.async_save(
                    self._ethernet_history.dump()
                )
            except (HomeAssistantError, OSError, TypeError, ValueError):
                _LOGGER.warning("Could not save Ethernet diagnostic history")

    @staticmethod
    def _reconcile_area_intrusion(area: AreaState, previous: AreaState | None) -> None:
        """Preserve alarm events across polling; clear them on confirmed unset."""
        if area.mode == 0:
            return
        if previous is not None and previous.mode == area.mode:
            area.active_alarm_zones = set(previous.active_alarm_zones)
            area.triggered_alarm_zones = set(previous.triggered_alarm_zones)
            area.alarm_event_active = previous.alarm_event_active

    def _handle_flexc_event(self, event: dict[str, str]) -> None:
        # Diagnostic only: do not log raw EVENT attributes (may contain user data).
        def _number(key: str) -> int | None:
            try:
                return int(str(event.get(key)))
            except (TypeError, ValueError):
                return None

        event_id = _number("EV_ID")
        if event_id == 7000:
            boot = _spc_datetime(
                event.get("TIMESTAMP"), dt_util.get_default_time_zone()
            )
            if boot is not None and self._ethernet_history.observe_boot(
                boot.astimezone(UTC), datetime.now(UTC)
            ):
                self._save_ethernet_history()
        area_id = _number("AREA_ID")
        zone_id = _number("ZONE_ID")
        if event_id is not None:
            # Identifiers only: never retain raw EVENT data or user details.
            self._last_event_identifiers = {
                "event_id": event_id,
                "area_id": area_id,
                "zone_id": zone_id,
                "received_at": datetime.now(UTC).isoformat(),
            }
            self._recent_event_identifiers = (
                getattr(self, "_recent_event_identifiers", [])
                + [self._last_event_identifiers]
            )[-20:]

        diagnostic_area = self.state.areas.get(area_id) if area_id is not None else None

        def _alarm_snapshot() -> (
            tuple[int | None, bool, tuple[int, ...], tuple[int, ...]] | None
        ):
            if diagnostic_area is None:
                return None
            return (
                diagnostic_area.mode,
                diagnostic_area.alarm_event_active,
                tuple(sorted(diagnostic_area.active_alarm_zones)),
                tuple(sorted(diagnostic_area.triggered_alarm_zones)),
            )

        before = _alarm_snapshot() if _LOGGER.isEnabledFor(logging.DEBUG) else None
        mapped_fault = EVENT_STATE_MAP.get(event_id) if event_id is not None else None
        if mapped_fault is not None and mapped_fault[0] in PANEL_FAULT_ALERTS:
            revisions = self._fault_event_revisions
            revisions[mapped_fault[0]] = revisions.get(mapped_fault[0], 0) + 1
        fault_changed = apply_event(self.state.faults, event)
        if fault_changed and str(event.get("EV_ID")) in ("5206", "5207"):
            panel_tamper = self.state.faults.panel_tamper
            if panel_tamper is not None:
                self._tamper_store.async_delay_save(
                    lambda: {"panel_tamper": panel_tamper}, 1
                )
        panel_changed = apply_panel_event(self.state.panel, event)
        history_changed = SpcFlexCCoordinator._apply_area_history_event(self, event)
        # Ignore duplicate/out-of-order mode events; preserve the current mode.
        is_mode_event = event_id in (3501, 3502, 3503, 3504)
        # Events without timestamps still carry valid live state transitions.
        # Only reject a mode event when its timestamp is provably stale.
        event_time = (
            _spc_datetime(event.get("TIMESTAMP"), dt_util.get_default_time_zone())
            if is_mode_event
            else None
        )
        area_history = (
            self._area_history.get(area_id, {}) if area_id is not None else {}
        )
        latest_time = max(
            (
                value
                for key in ("last_arm_time", "last_disarm_time")
                if isinstance((value := area_history.get(key)), datetime)
            ),
            default=None,
        )
        stale_mode_event = (
            is_mode_event
            and event_time is not None
            and latest_time is not None
            and event_time < latest_time
        )
        area_changed = (
            False if stale_mode_event else apply_area_event(self.state.areas, event)
        )
        intrusion_changed = apply_area_intrusion_event(self.state.areas, event)
        if event_id in (1100, 1101) and area_id is not None and zone_id is not None:
            area = self.state.areas.get(area_id)
            if (
                area is not None
                and area.mode in (1, 2, 3)
                and zone_id in area.triggered_alarm_zones
            ):
                self._pending_zone_restores.add((area_id, zone_id))
                if zone_id in area.active_alarm_zones:
                    area.active_alarm_zones.discard(zone_id)
                    intrusion_changed = True
        elif event_id in (1000, 1001) and area_id is not None and zone_id is not None:
            self._pending_zone_restores.discard((area_id, zone_id))
        elif event_id == 3501 and area_id is not None:
            self._pending_zone_restores = {
                key for key in self._pending_zone_restores if key[0] != area_id
            }
        if str(event.get("EV_ID")) == "3501":
            try:
                area_id = int(str(event.get("AREA_ID")))
            except (TypeError, ValueError):
                area_id = None
            area = self.state.areas.get(area_id) if area_id is not None else None
            if area is not None and area.mode == 0:
                if (
                    area.alarm_event_active
                    or area.active_alarm_zones
                    or area.triggered_alarm_zones
                ):
                    intrusion_changed = True
                area.active_alarm_zones.clear()
                area.triggered_alarm_zones.clear()
                area.alarm_event_active = False
        if _LOGGER.isEnabledFor(logging.DEBUG):
            _LOGGER.debug(
                "FlexC alarm diagnostic: EV_ID=%s AREA_ID=%s ZONE_ID=%s "
                "before=%s after=%s",
                event_id,
                area_id,
                zone_id,
                before,
                _alarm_snapshot(),
            )
        zone_changed = apply_zone_event(self.state.zones, event)
        if event_id in (2100, 2101) and zone_id is not None:
            zone = self.state.zones.get(zone_id)
            if (
                zone is not None
                and zone.zone_type in (0, 1, 2, 30)
                and (area_id is None or zone.area_id == area_id)
            ):
                new_logic_input = 1 if event_id == 2100 else 0
                self._pir_event_generation[zone_id] = (
                    self._pir_event_generation.get(zone_id, 0) + 1
                )
                zone_changed = zone.logic_input != new_logic_input or zone_changed
                zone.logic_input = new_logic_input
                zone.updated_at = datetime.now(UTC)
                _LOGGER.debug(
                    "FlexC zone EVENT state: EV_ID=%s ZONE_ID=%s active=%s",
                    event_id,
                    zone_id,
                    bool(new_logic_input),
                )
        xbus_changed = apply_xbus_event(self.state.xbus_devices, event)
        if (
            fault_changed
            or panel_changed
            or area_changed
            or history_changed
            or intrusion_changed
            or zone_changed
            or xbus_changed
            or event_id is not None
        ):
            self.async_set_updated_data(self.state)
