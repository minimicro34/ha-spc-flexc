"""Administrative and persistent diagnostic repair, without panel writes."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers.storage import Store

from custom_components.spc_flexc.coordinator import SpcFlexCCoordinator
from custom_components.spc_flexc.ethernet_history import EthernetHistory
from custom_components.spc_flexc.models import SpcState
from custom_components.spc_flexc.services import (
    REPAIR_ETHERNET_SCHEMA,
    _async_repair_ethernet_totals,
    async_setup_services,
)

COUNTERS = {"TX_PACKETS": 1000, "TX_BYTES": 2000, "RX_PACKETS": 3000, "RX_BYTES": 4000}
OFFSETS = {"TX_PACKETS": 11, "TX_BYTES": 22, "RX_PACKETS": 33, "RX_BYTES": 44}


def _coordinator():
    c = MagicMock()
    c._client_operation_lock = asyncio.Lock()
    c._ethernet_history = EthernetHistory()
    c.state = SpcState()
    c.state.ethernet_counters = COUNTERS.copy()
    c.state.ethernet_totals = c._ethernet_history.observe(COUNTERS, datetime.now(UTC))
    c._ethernet_history_store.async_save = AsyncMock()

    async def repair(*args):
        verifier = MagicMock()
        verifier.async_load = AsyncMock(side_effect=lambda: c.saved)
        with patch(
            "custom_components.spc_flexc.coordinator.Store", return_value=verifier
        ):
            return await SpcFlexCCoordinator.async_repair_ethernet_totals(c, *args)

    c.saved = None

    async def save(data):
        c.saved = data

    c._ethernet_history_store.async_save.side_effect = save
    c.async_repair_ethernet_totals = repair
    return c


def _hass(c):
    hass = MagicMock()
    entry = MagicMock()
    entry.state = ConfigEntryState.LOADED
    entry.runtime_data = c
    hass.config_entries.async_entries.return_value = [entry]
    return hass


def _call(confirmation=None):
    call = MagicMock()
    call.data = {"offsets": OFFSETS}
    if confirmation is not None:
        call.data["confirmation"] = confirmation
    return call


@pytest.mark.asyncio
async def test_repair_saves_and_retries_without_double_counting():
    c = _coordinator()
    hass = _hass(c)
    preview = await _async_repair_ethernet_totals(hass, _call())
    c._ethernet_history_store.async_save.assert_not_awaited()
    assert c.state.ethernet_totals == dict.fromkeys(COUNTERS, 0)
    confirmation = preview["confirmation"]
    receipt = await _async_repair_ethernet_totals(hass, _call(confirmation))
    assert c.state.ethernet_totals == OFFSETS
    saved = c._ethernet_history_store.async_save.call_args.args[0]
    c._ethernet_history = EthernetHistory.restore(saved)
    assert await _async_repair_ethernet_totals(hass, _call(confirmation)) == receipt
    assert c.state.ethernet_totals == OFFSETS
    assert c.state.ethernet_counters == COUNTERS
    assert c.client.mock_calls == []


@pytest.mark.asyncio
async def test_uncertain_save_and_retry():
    c = _coordinator()
    hass = _hass(c)
    preview = await _async_repair_ethernet_totals(hass, _call())
    c._ethernet_history_store.async_save.side_effect = OSError("disk")
    with pytest.raises(HomeAssistantError) as err:
        await _async_repair_ethernet_totals(hass, _call(preview["confirmation"]))
    assert err.value.translation_key == "ethernet_repair_save_failed"

    async def save(data):
        c.saved = data

    c._ethernet_history_store.async_save.side_effect = save
    await _async_repair_ethernet_totals(hass, _call(preview["confirmation"]))
    assert c.state.ethernet_totals == OFFSETS


@pytest.mark.asyncio
async def test_missing_sample_and_non_admin():
    c = _coordinator()
    hass = _hass(c)
    c.state.ethernet_counters = {}
    with pytest.raises(ServiceValidationError):
        await _async_repair_ethernet_totals(hass, _call())
    hass.services.has_service.return_value = False
    async_setup_services(hass)
    handler = next(
        call.args[2]
        for call in hass.services.async_register.call_args_list
        if call.args[1] == "repair_ethernet_totals"
    )
    user = MagicMock()
    user.is_admin = False
    hass.auth.async_get_user = AsyncMock(return_value=user)
    call = _call()
    call.context.user_id = "user"
    with pytest.raises(Unauthorized):
        await handler(call)


@pytest.mark.parametrize("value", [-1, True, 1.5, "12"])
def test_schema_rejects_non_integer_or_negative(value):
    with pytest.raises(vol.Invalid):
        REPAIR_ETHERNET_SCHEMA({"offsets": {**OFFSETS, "TX_BYTES": value}})


def test_schema_accepts_exact_four_counters():
    assert REPAIR_ETHERNET_SCHEMA({"offsets": OFFSETS}) == {"offsets": OFFSETS}
    with pytest.raises(vol.Invalid):
        REPAIR_ETHERNET_SCHEMA({"offsets": {"TX_BYTES": 2}})


@pytest.mark.asyncio
async def test_silent_store_failure_is_detected():
    c = _coordinator()
    hass = _hass(c)
    preview = await _async_repair_ethernet_totals(hass, _call())
    c._ethernet_history_store.async_save.side_effect = None
    with pytest.raises(HomeAssistantError) as err:
        await _async_repair_ethernet_totals(hass, _call(preview["confirmation"]))
    assert err.value.translation_key == "ethernet_repair_save_failed"
    assert c.state.ethernet_totals == dict.fromkeys(COUNTERS, 0)


@pytest.mark.asyncio
async def test_real_store_readback_and_concurrent_duplicate(hass):
    c = _coordinator()
    c.hass = hass
    c._ethernet_history_store = Store(
        hass, 1, "spc_flexc.ethernet_history.synthetic", atomic_writes=True
    )
    preview = await SpcFlexCCoordinator.async_repair_ethernet_totals(c, OFFSETS)

    async def apply():
        return await SpcFlexCCoordinator.async_repair_ethernet_totals(
            c, OFFSETS, preview["confirmation"]
        )

    first, second = await asyncio.gather(apply(), apply())
    assert first == second
    assert c.state.ethernet_totals == OFFSETS
    saved = await Store(
        hass, 1, "spc_flexc.ethernet_history.synthetic", read_only=True
    ).async_load()
    restored = EthernetHistory.restore(saved)
    assert restored.totals == OFFSETS
    assert restored.repair == first
    assert restored.previous == COUNTERS
