"""Regression tests for locally persisted, minimal door access history."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.spc_flexc.coordinator import SpcFlexCCoordinator
from custom_components.spc_flexc.models import DoorState, SpcState
from custom_components.spc_flexc.sensor import SpcDoorLastAccessSensor
from custom_components.spc_flexc.zone_control_coordinator import (
    SpcFlexCZoneControlCoordinator,
)

WHEN = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
WHEN_ISO = WHEN.isoformat()


def _coordinator(saved=None):
    """Use a real coordinator's event/history methods without a connection."""
    coordinator = object.__new__(SpcFlexCZoneControlCoordinator)
    coordinator._door_history = {}
    coordinator._door_history_changed = False
    coordinator._door_history_store = MagicMock()
    coordinator._door_history_store.async_load = AsyncMock(return_value=saved)
    coordinator._door_history_store.async_save = AsyncMock()
    coordinator.state = SpcState(doors={1: DoorState(door_id=1)})
    coordinator._door_discovery_complete = False
    coordinator.async_set_updated_data = MagicMock()
    return coordinator


def _event(coordinator, event_id, door_id=1, **fields):
    with patch.object(SpcFlexCCoordinator, "_handle_flexc_event"):
        coordinator._handle_flexc_event(
            {"EV_ID": str(event_id), "DOOR_ID": str(door_id), **fields}
        )


def _record(event_id=3000, received_at=WHEN_ISO, user_id=7):
    return {"event_id": event_id, "received_at": received_at, "user_id": user_id}


@pytest.mark.asyncio
async def test_roundtrip_preserves_only_last_observed_access_and_current_alias():
    coordinator = _coordinator()
    await coordinator.async_restore_door_history()
    await coordinator.async_flush_door_history()
    coordinator._door_history_store.async_save.assert_not_awaited()

    _event(coordinator, 3000, USER_ID="7", USER_NAME="private", CARD="private")
    _event(coordinator, 3003, USER_ID="8", PIN="private")
    _event(coordinator, 3010)
    _event(coordinator, 3012)
    _event(coordinator, 3001, door_id=2)  # Unknown door.
    assert coordinator._door_history_store.async_delay_save.call_count == 2

    door = coordinator.state.doors[1]
    expected = _record(3003, door.last_access_at.isoformat(), 8)
    assert coordinator._save_door_history() == {"1": expected}
    await coordinator.async_flush_door_history()
    coordinator._door_history_store.async_save.assert_awaited_once_with({"1": expected})

    restored = _coordinator({"1": expected, "2": _record()})
    restored.state.doors.clear()
    await restored.async_restore_door_history()
    assert restored.state.doors == {}  # No phantom doors before discovery.
    discovered = DoorState(door_id=1, mode=2)
    restored._merge_door_history(discovered)
    assert discovered.last_access_event == 3003
    assert discovered.last_access_at == door.last_access_at
    assert discovered.last_access_user_id == 8
    assert discovered.mode == 2
    assert discovered.door_open_event is None
    assert discovered.drs_input is None
    assert discovered.dps_input is None

    entity_coordinator = MagicMock()
    entity_coordinator.entry.entry_id = "test"
    entity_coordinator.entry.options = {}
    entity_coordinator.data = SpcState(doors={1: discovered})
    sensor = SpcDoorLastAccessSensor(entity_coordinator, 1)
    assert sensor.native_value == "exit_denied"
    assert sensor.extra_state_attributes["user_display_name"] is None
    entity_coordinator.entry.options["user_aliases"] = {"8": "Current alias"}
    assert sensor.extra_state_attributes["user_display_name"] == "Current alias"
    assert restored._save_door_history()["1"] == expected


@pytest.mark.asyncio
async def test_restore_rejects_malformed_records_and_does_not_replace_live_event():
    coordinator = _coordinator(
        {
            "1": _record(),
            "2": _record(event_id=3012),
            "3": _record(received_at="invalid"),
            "4": _record(received_at="2026-12-20T10:00:00"),
            "5": _record(user_id=True),
            "6": _record(user_id="not a number"),
            "7": _record(event_id=[]),
            "8": _record(received_at=None),
            "9": "not a record",
            "10": _record(user_id=None),
            "0": _record(),
            "invalid": _record(),
            "129": _record(),
        }
    )
    _event(coordinator, 3002)
    live = coordinator.state.doors[1]
    await coordinator.async_restore_door_history()
    assert set(coordinator._door_history) == {1, 5, 6, 10}
    assert coordinator._save_door_history()["1"]["event_id"] == 3002
    assert coordinator._save_door_history()["5"]["user_id"] is None
    assert coordinator._save_door_history()["6"]["user_id"] is None
    assert coordinator._save_door_history()["10"]["user_id"] is None

    # An already-discovered door may have a newer event than the saved one.
    live.last_access_event = 3001
    coordinator._merge_door_history(live)
    assert live.last_access_event == 3001


@pytest.mark.asyncio
@pytest.mark.parametrize("saved", [None, [], "invalid"])
async def test_empty_or_invalid_store_leaves_history_unknown(saved):
    coordinator = _coordinator(saved)
    await coordinator.async_restore_door_history()
    door = coordinator.state.doors[1]
    coordinator._merge_door_history(door)
    assert door.last_access_event is None
    assert coordinator._save_door_history() == {}


@pytest.mark.asyncio
async def test_storage_errors_do_not_prevent_live_access(caplog):
    coordinator = _coordinator()
    coordinator._door_history_store.async_load.side_effect = OSError("private")
    await coordinator.async_restore_door_history()
    _event(coordinator, 3000)
    coordinator._door_history_store.async_save.side_effect = OSError("private")
    await coordinator.async_flush_door_history()
    assert coordinator.state.doors[1].last_access_event == 3000
    assert coordinator._door_history_changed is True
    assert "private" not in caplog.text
    coordinator._door_history_store.async_save.side_effect = None
    await coordinator.async_flush_door_history()
    assert coordinator._door_history_changed is False


@pytest.mark.asyncio
async def test_store_scope_is_per_entry_and_restart_restores_data(hass):
    """Exercise the actual HA Store without opening a panel connection."""
    with patch("custom_components.spc_flexc.coordinator.FlexCClient"):
        entry = SimpleNamespace(entry_id="first", data={}, options={})
        original = SpcFlexCZoneControlCoordinator(hass, entry)
        original.state.doors[1] = DoorState(
            door_id=1, last_access_event=3000, last_access_at=WHEN
        )
        original._remember_door_access(original.state.doors[1])
        await original.async_flush_door_history()
        restored = SpcFlexCZoneControlCoordinator(hass, entry)
        await restored.async_restore_door_history()
        door = DoorState(door_id=1)
        restored._merge_door_history(door)
        assert door.last_access_event == 3000
        assert door.last_access_at == WHEN
        other = SpcFlexCZoneControlCoordinator(
            hass, SimpleNamespace(entry_id="second", data={}, options={})
        )
        await other.async_restore_door_history()
        other_door = DoorState(door_id=1)
        other._merge_door_history(other_door)
        assert other_door.last_access_event is None
