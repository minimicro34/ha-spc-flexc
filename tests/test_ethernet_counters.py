"""GET_ETHERNET_STATUS traffic counters (read-only, enabled by default)."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import EntityCategory

from custom_components.spc_flexc.const import ETHERNET_COUNTER_INTERVAL
from custom_components.spc_flexc.coordinator import SpcFlexCCoordinator
from custom_components.spc_flexc.ethernet_history import EthernetHistory
from custom_components.spc_flexc.flexc.connection import FlexCCommandTimeout
from custom_components.spc_flexc.flexc.flexml import FlexMLError, FlexMLReplyError
from custom_components.spc_flexc.flexc.panel_status import (
    ETHERNET_COUNTERS,
    build_ethernet_status_command,
    parse_ethernet_counters,
)
from custom_components.spc_flexc.models import SpcState
from custom_components.spc_flexc.sensor import (
    ETHERNET_COUNTER_DESCRIPTIONS,
    ETHERNET_TOTAL_DESCRIPTIONS,
    SpcEthernetCounterSensor,
    SpcEthernetTotalSensor,
    SpcObservedBootAgeSensor,
    SpcObservedBootSensor,
)

# Reply shape from an SPC4300 (firmware 3.14.1); addresses replaced.
REPLY = (
    '<FLEXML_REPLY VER="1.0"><REPLY_GET_ETHERNET_STATUS RESULT="0" CMD_RESULT="OK">'
    '<ETHERNET_STATUS FITTED="1" STATE="1" DHCP_ENABLED="1" '
    'MAC_ADDRESS="00:00:5E:00:53:01" IP_ADDRESS="192.0.2.10" '
    'NETMASK="255.255.255.0" GATEWAY="192.0.2.1" TX_PACKETS="1493061" '
    'TX_BYTES="596231074" RX_PACKETS="1390692" RX_BYTES="223018868" />'
    "</REPLY_GET_ETHERNET_STATUS></FLEXML_REPLY>"
)
COUNTERS = {
    "TX_PACKETS": 1493061,
    "TX_BYTES": 596231074,
    "RX_PACKETS": 1390692,
    "RX_BYTES": 223018868,
}


def test_build_command() -> None:
    assert "<CMD_GET_ETHERNET_STATUS />" in build_ethernet_status_command("u", "p")


def test_parse_keeps_only_the_counters() -> None:
    assert parse_ethernet_counters(REPLY) == COUNTERS


def test_parse_skips_invalid_counters() -> None:
    reply = REPLY.replace('TX_BYTES="596231074"', 'TX_BYTES="-1"').replace(
        'RX_PACKETS="1390692"', 'RX_PACKETS="x"'
    )
    assert parse_ethernet_counters(reply) == {
        "TX_PACKETS": 1493061,
        "RX_BYTES": 223018868,
    }


def test_parse_error_raises() -> None:
    with pytest.raises(FlexMLReplyError):
        parse_ethernet_counters(
            '<FLEXML_REPLY VER="1.0"><REPLY_GET_ETHERNET_STATUS RESULT="65" />'
            "</FLEXML_REPLY>"
        )


def _coordinator(listeners: int = 1, generation: int = 1) -> MagicMock:
    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator._ethernet_history = EthernetHistory()
    coordinator._ethernet_history_generation = None
    coordinator._ethernet_counter_listeners = listeners
    coordinator._ethernet_counters_read_at = None
    coordinator._ethernet_unsupported_generation = None
    coordinator.client.session_generation = generation
    coordinator.client.async_get_ethernet_counters = AsyncMock(
        return_value=dict(COUNTERS)
    )
    return coordinator


async def _read(coordinator) -> bool:
    return await SpcFlexCCoordinator._async_read_ethernet_counters_locked(coordinator)


@pytest.mark.asyncio
async def test_not_read_without_an_enabled_sensor() -> None:
    coordinator = _coordinator(listeners=0)
    assert await _read(coordinator) is True
    coordinator.client.async_get_ethernet_counters.assert_not_awaited()
    assert coordinator.state.ethernet_counters == {}


@pytest.mark.asyncio
async def test_read_at_most_once_per_interval() -> None:
    coordinator = _coordinator()
    path = "custom_components.spc_flexc.coordinator.time.monotonic"
    with patch(path, return_value=1000.0):
        await _read(coordinator)
    assert coordinator.state.ethernet_counters == COUNTERS
    with patch(path, return_value=1000.0 + ETHERNET_COUNTER_INTERVAL - 6):
        await _read(coordinator)
    assert coordinator.client.async_get_ethernet_counters.await_count == 1
    with patch(path, return_value=1000.0 + ETHERNET_COUNTER_INTERVAL - 5):
        await _read(coordinator)
    assert coordinator.client.async_get_ethernet_counters.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["17", "65", "103"])
async def test_unsupported_reply_stops_the_read_for_this_session(code) -> None:
    coordinator = _coordinator()
    coordinator.client.async_get_ethernet_counters = AsyncMock(
        side_effect=FlexMLReplyError("failed", code=code)
    )
    await _read(coordinator)
    coordinator._ethernet_counters_read_at = None
    await _read(coordinator)
    assert coordinator.client.async_get_ethernet_counters.await_count == 1
    assert coordinator._ethernet_unsupported_generation == 1

    coordinator.client.session_generation = 2
    await _read(coordinator)
    assert coordinator.client.async_get_ethernet_counters.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [FlexMLError("invalid reply"), FlexCCommandTimeout("timeout")]
)
async def test_failed_read_clears_the_counters(error) -> None:
    coordinator = _coordinator()
    await _read(coordinator)
    assert coordinator.state.ethernet_counters == COUNTERS
    coordinator._ethernet_counters_read_at = None
    coordinator.client.async_get_ethernet_counters = AsyncMock(side_effect=error)
    # Only a transport failure tells the update to stop using the transport.
    assert await _read(coordinator) is isinstance(error, FlexMLError)
    assert coordinator.state.ethernet_counters == {}
    assert coordinator._ethernet_unsupported_generation is None


def test_listener_registration_resets_the_interval_and_clears_on_last() -> None:
    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator._ethernet_counter_listeners = 0
    coordinator._ethernet_counters_read_at = 1000.0
    first = SpcFlexCCoordinator.register_ethernet_counter_listener(coordinator)
    second = SpcFlexCCoordinator.register_ethernet_counter_listener(coordinator)
    assert coordinator._ethernet_counter_listeners == 2
    assert coordinator._ethernet_counters_read_at is None
    coordinator.state.ethernet_counters = dict(COUNTERS)
    first()
    assert coordinator.state.ethernet_counters == COUNTERS
    second()
    assert coordinator._ethernet_counter_listeners == 0
    assert coordinator.state.ethernet_counters == {}


def test_sensors() -> None:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "entry"
    coordinator.data = SpcState()
    coordinator.last_update_success = True
    assert {d.key for d in ETHERNET_COUNTER_DESCRIPTIONS} == set(ETHERNET_COUNTERS)
    sensors = [
        SpcEthernetCounterSensor(coordinator, description)
        for description in ETHERNET_COUNTER_DESCRIPTIONS
    ]
    for sensor in sensors:
        assert sensor.entity_registry_enabled_default is True
        assert sensor.entity_category is EntityCategory.DIAGNOSTIC
        assert sensor.state_class is SensorStateClass.TOTAL_INCREASING
        assert sensor.available is False
        assert sensor.native_value is None
    assert len({sensor.unique_id for sensor in sensors}) == 4

    coordinator.data.ethernet_counters = dict(COUNTERS)
    for sensor in sensors:
        assert sensor.available is True
        assert sensor.native_value == COUNTERS[sensor.entity_description.key]


def test_parse_rejects_non_ascii_digits() -> None:
    # "²".isdigit() is True, but int("²") raises.
    reply = REPLY.replace('TX_BYTES="596231074"', 'TX_BYTES="5²"')
    assert "TX_BYTES" not in parse_ethernet_counters(reply)


@pytest.mark.asyncio
async def test_unsupported_reply_after_a_reconnect_keeps_the_new_session() -> None:
    coordinator = _coordinator(generation=1)

    async def reconnect_then_unsupported():
        coordinator.client.session_generation = 2
        raise FlexMLReplyError("failed", code="65")

    coordinator.client.async_get_ethernet_counters = reconnect_then_unsupported
    await _read(coordinator)
    assert coordinator._ethernet_unsupported_generation == 2


@pytest.mark.asyncio
async def test_reply_after_the_last_sensor_was_disabled_is_dropped() -> None:
    coordinator = _coordinator()

    async def disabled_while_reading():
        coordinator._ethernet_counter_listeners = 0
        return dict(COUNTERS)

    coordinator.client.async_get_ethernet_counters = disabled_while_reading
    await _read(coordinator)
    assert coordinator.state.ethernet_counters == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("status_answered", [True, False])
@pytest.mark.parametrize("counters_read", [True, False])
async def test_transport_failure_before_the_read_clears_the_counters(
    status_answered, counters_read
) -> None:
    class _Lock:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *exc):
            return False

    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator.state.ethernet_counters = dict(COUNTERS)
    coordinator._ethernet_counters_read_at = 1000.0
    coordinator._client_operation_lock = _Lock()
    coordinator._ats_discovery_complete = False
    coordinator._area_discovery_complete = False
    coordinator._discovery_requested = False
    coordinator.client.async_ensure_connected = AsyncMock()
    coordinator.client.async_get_panel_summary = AsyncMock(return_value={})
    coordinator.client.async_get_alert_status = AsyncMock(return_value=[])
    coordinator._async_read_system_alerts_locked = AsyncMock(
        return_value=status_answered
    )
    coordinator._async_read_ethernet_counters_locked = AsyncMock(
        return_value=counters_read
    )
    coordinator._async_read_configuration_locked = AsyncMock()
    coordinator._async_keep_clock_in_sync_locked = AsyncMock(return_value=True)

    await SpcFlexCCoordinator._async_update_data(coordinator)

    # No summary in this update: the clock is not set on an old offset.
    coordinator._async_keep_clock_in_sync_locked.assert_not_awaited()
    if status_answered:
        coordinator._async_read_ethernet_counters_locked.assert_awaited_once()
        # Nothing else uses the transport after the counters lost it.
        assert coordinator._async_read_configuration_locked.await_count == int(
            counters_read
        )
        assert coordinator.state.ethernet_counters == COUNTERS
    else:
        coordinator._async_read_ethernet_counters_locked.assert_not_awaited()
        coordinator._async_read_configuration_locked.assert_not_awaited()
        assert coordinator.state.ethernet_counters == {}
        assert coordinator._ethernet_counters_read_at is None


@pytest.mark.asyncio
async def test_transport_failure_while_setting_the_clock_skips_the_counters() -> None:
    """The clock setting runs before the counters; after it fails, nothing follows."""

    class _Lock:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *exc):
            return False

    coordinator = MagicMock()
    coordinator.state = SpcState()
    coordinator.state.ethernet_counters = dict(COUNTERS)
    coordinator._ethernet_counters_read_at = 1000.0
    coordinator._client_operation_lock = _Lock()
    coordinator._ats_discovery_complete = False
    coordinator._area_discovery_complete = False
    coordinator._discovery_requested = False
    coordinator.client.async_ensure_connected = AsyncMock()
    coordinator.client.async_get_panel_summary = AsyncMock(
        return_value={"INSTALLATION_NAME": "Home"}
    )
    coordinator.client.async_get_alert_status = AsyncMock(return_value=[])
    coordinator._async_read_system_alerts_locked = AsyncMock(return_value=True)
    coordinator._async_keep_clock_in_sync_locked = AsyncMock(return_value=False)
    coordinator._async_read_ethernet_counters_locked = AsyncMock()

    await SpcFlexCCoordinator._async_update_data(coordinator)

    coordinator._async_keep_clock_in_sync_locked.assert_awaited_once()
    coordinator._async_read_ethernet_counters_locked.assert_not_awaited()
    assert coordinator.state.ethernet_counters == {}


def test_totals_and_boot_sensors_are_separate_and_enabled_by_default() -> None:
    coordinator = MagicMock()
    coordinator.entry.entry_id = "entry"
    coordinator.data = SpcState()
    coordinator._ethernet_history = EthernetHistory()
    coordinator.last_update_success = True
    sensors = [
        SpcEthernetTotalSensor(coordinator, description)
        for description in ETHERNET_TOTAL_DESCRIPTIONS
    ]
    assert len({sensor.unique_id for sensor in sensors}) == 4
    for sensor in sensors:
        assert sensor.entity_registry_enabled_default is True
        assert sensor.entity_category is EntityCategory.DIAGNOSTIC
        assert sensor.state_class is SensorStateClass.TOTAL_INCREASING
        assert sensor.available is False
    coordinator.data.ethernet_totals = dict(COUNTERS)
    for sensor in sensors:
        assert sensor.available
        assert sensor.native_value == COUNTERS[sensor.entity_description.key]
    for sensor in (
        SpcObservedBootSensor(coordinator),
        SpcObservedBootAgeSensor(coordinator),
    ):
        assert sensor.entity_registry_enabled_default is True
        assert sensor.native_value is None


def test_dated_boot_event_is_retained_without_journal_reads() -> None:
    coordinator = _coordinator()
    expected = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    with patch(
        "custom_components.spc_flexc.coordinator.dt_util.get_default_time_zone",
        return_value=UTC,
    ):
        for timestamp in ("invalid", "12000001012026", "12000001012026"):
            SpcFlexCCoordinator._handle_flexc_event(
                coordinator, {"EV_ID": "7000", "TIMESTAMP": timestamp}
            )
    assert coordinator._ethernet_history.last_boot == expected
    coordinator._save_ethernet_history.assert_called_once_with()
    assert not coordinator.client.method_calls


@pytest.mark.asyncio
async def test_history_restore_is_optional_and_preserves_totals() -> None:
    coordinator = _coordinator()
    coordinator._ethernet_history.observe(COUNTERS, datetime(2026, 1, 1, tzinfo=UTC))
    saved = coordinator._ethernet_history.dump()
    coordinator._ethernet_history_store.async_load = AsyncMock(return_value=saved)
    await SpcFlexCCoordinator.async_restore_ethernet_history(coordinator)
    assert coordinator._ethernet_history.dump() == saved
    coordinator._ethernet_history_store.async_load.side_effect = OSError("storage")
    await SpcFlexCCoordinator.async_restore_ethernet_history(coordinator)
    assert coordinator._ethernet_history.dump() == saved


@pytest.mark.asyncio
async def test_incomplete_sample_invalidates_totals_and_rollover_continuity() -> None:
    """Partial replies may expose raw values but cannot establish continuity."""
    coordinator = _coordinator()
    await _read(coordinator)
    assert coordinator.state.ethernet_totals == dict.fromkeys(COUNTERS, 0)
    assert coordinator._ethernet_history_generation == 1
    original = coordinator._ethernet_history.dump()
    coordinator._save_ethernet_history.reset_mock()

    coordinator._ethernet_counters_read_at = None
    coordinator.client.async_get_ethernet_counters.return_value = {"TX_BYTES": 10}
    await _read(coordinator)

    assert coordinator.state.ethernet_counters == {"TX_BYTES": 10}
    assert coordinator.state.ethernet_totals == {}
    assert coordinator._ethernet_history_generation is None
    assert coordinator._ethernet_history.dump() == original
    coordinator._save_ethernet_history.assert_not_called()


@pytest.mark.parametrize("storage_fails", [False, True])
def test_history_save_scheduling_preserves_in_memory_state(
    storage_fails: bool, caplog: pytest.LogCaptureFixture
) -> None:
    """A failed diagnostic storage request must not disrupt observations."""
    coordinator = _coordinator()
    coordinator._ethernet_history_changed = False
    coordinator._ethernet_history.observe(COUNTERS, datetime(2026, 1, 1, tzinfo=UTC))
    snapshot = coordinator._ethernet_history.dump()
    if storage_fails:
        coordinator._ethernet_history_store.async_delay_save.side_effect = OSError(
            "storage unavailable"
        )

    SpcFlexCCoordinator._save_ethernet_history(coordinator)

    assert coordinator._ethernet_history_changed
    callback, delay = (
        coordinator._ethernet_history_store.async_delay_save.call_args.args
    )
    assert delay == 1
    assert callback() == snapshot
    assert coordinator._ethernet_history.dump() == snapshot
    assert (
        "Could not schedule Ethernet diagnostic history save" in caplog.text
    ) is storage_fails


@pytest.mark.asyncio
@pytest.mark.parametrize("storage_fails", [False, True])
async def test_shutdown_flushes_changed_ethernet_history(
    storage_fails: bool, caplog: pytest.LogCaptureFixture
) -> None:
    """Closing FlexC must not discard the observation or fail on storage errors."""
    coordinator = _coordinator()
    coordinator._zone_poll_task = None
    coordinator._xbus_poll_task = None
    coordinator._reconnect_reconcile_task = None
    coordinator._discovery_task = None
    coordinator.client.async_close = AsyncMock()
    coordinator._ethernet_history_changed = True
    coordinator._ethernet_history.observe(COUNTERS, datetime(2026, 1, 1, tzinfo=UTC))
    snapshot = coordinator._ethernet_history.dump()
    coordinator._ethernet_history_store.async_save = AsyncMock()

    async def save(data):
        coordinator.client.async_close.assert_awaited_once()
        assert data == snapshot
        if storage_fails:
            raise OSError("storage unavailable")

    coordinator._ethernet_history_store.async_save.side_effect = save
    await SpcFlexCCoordinator.async_shutdown(coordinator)

    coordinator._ethernet_history_store.async_save.assert_awaited_once_with(snapshot)
    assert coordinator._ethernet_history.dump() == snapshot
    assert (
        "Could not save Ethernet diagnostic history" in caplog.text
    ) is storage_fails


def test_observed_boot_age_handles_future_timestamp_after_clock_change() -> None:
    """The elapsed diagnostic must never show a negative duration."""
    coordinator = _coordinator()
    coordinator.entry.entry_id = "entry"
    boot = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    coordinator._ethernet_history.last_boot = boot
    timestamp = SpcObservedBootSensor(coordinator)
    age = SpcObservedBootAgeSensor(coordinator)
    assert timestamp.native_value == boot
    with patch("custom_components.spc_flexc.sensor.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
        assert age.native_value == 300
        clock.now.return_value = boot
        assert age.native_value == 0
        clock.now.return_value = datetime(2026, 1, 1, 11, 59, tzinfo=UTC)
        assert age.native_value is None
    assert timestamp.native_value == boot


async def test_default_enabled_does_not_override_existing_registry_choices(
    hass,
) -> None:
    """HA keeps previous user and integration disable choices on rediscovery."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    coordinator = MagicMock()
    coordinator.entry.entry_id = "entry"
    sensors = [
        *(
            SpcEthernetCounterSensor(coordinator, d)
            for d in ETHERNET_COUNTER_DESCRIPTIONS
        ),
        *(SpcEthernetTotalSensor(coordinator, d) for d in ETHERNET_TOTAL_DESCRIPTIONS),
        SpcObservedBootSensor(coordinator),
        SpcObservedBootAgeSensor(coordinator),
    ]
    for sensor in sensors:
        assert sensor.entity_registry_enabled_default
        for suffix, disabled_by in (
            ("user", er.RegistryEntryDisabler.USER),
            ("integration", er.RegistryEntryDisabler.INTEGRATION),
            ("enabled", None),
        ):
            unique_id = f"{sensor.unique_id}_{suffix}"
            old = registry.async_get_or_create(
                "sensor", "spc_flexc", unique_id, disabled_by=disabled_by
            )
            rediscovered = registry.async_get_or_create(
                "sensor", "spc_flexc", unique_id
            )
            assert rediscovered.entity_id == old.entity_id
            assert rediscovered.disabled_by == disabled_by
        new = registry.async_get_or_create("sensor", "spc_flexc", sensor.unique_id)
        assert not new.disabled
