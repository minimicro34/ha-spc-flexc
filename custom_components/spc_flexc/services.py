"""Services of the SPC FlexC integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN
from .coordinator import ClockNotConfirmed
from .ethernet_history import EthernetRepairError
from .flexc.connection import FlexCError
from .flexc.flexml import FlexMLError, FlexMLReplyError
from .flexc.logs import LOG_KINDS, LogReadBusy
from .flexc.panel_status import ETHERNET_COUNTERS

if TYPE_CHECKING:
    from .coordinator import SpcFlexCCoordinator

SERVICE_GET_LOG = "get_log"
SERVICE_SET_CLOCK = "set_clock"
SERVICE_REPAIR_ETHERNET_TOTALS = "repair_ethernet_totals"

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_LOG = "log"
ATTR_ID = "id"
ATTR_LIMIT = "limit"
ATTR_ATP = "atp"
DEFAULT_LIMIT = 100
# FlexML RESULT: the command is not ticked in the ATS's Command Profile.
RESULT_NOT_PERMITTED = "65"

SET_CLOCK_SCHEMA = vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string})


def _nonnegative_integer(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise vol.Invalid("expected a non-negative integer")
    return value


REPAIR_ETHERNET_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required("offsets"): vol.Schema(
            {vol.Required(key): _nonnegative_integer for key in ETHERNET_COUNTERS}
        ),
        vol.Optional("confirmation"): cv.string,
    }
)


GET_LOG_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_LOG): vol.In(sorted(LOG_KINDS)),
        vol.Optional(ATTR_ID): vol.All(vol.Coerce(int), vol.Range(min=1, max=999)),
        vol.Optional(ATTR_ATP): vol.All(vol.Coerce(int), vol.Range(min=1, max=16)),
        vol.Optional(ATTR_LIMIT, default=DEFAULT_LIMIT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=2000)
        ),
    }
)


def _coordinator(hass: HomeAssistant, call: ServiceCall) -> SpcFlexCCoordinator:
    """Return the coordinator of the requested (or only) loaded SPC FlexC entry."""
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
    if entry_id is not None:
        entries = [entry for entry in entries if entry.entry_id == entry_id]
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="no_loaded_entry"
        )
    if len(entries) > 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="several_entries"
        )
    return entries[0].runtime_data


async def _async_get_log(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    kind: str = call.data[ATTR_LOG]
    object_id: int | None = call.data.get(ATTR_ID)
    log = LOG_KINDS[kind]
    if log.id_attribute is not None and object_id is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="log_needs_id",
            translation_placeholders={"log": kind},
        )
    coordinator = _coordinator(hass, call)
    try:
        if log.sub_id_attribute is not None:
            records = await coordinator.async_read_log(
                kind, object_id, call.data.get(ATTR_ATP, 1)
            )
        else:
            records = await coordinator.async_read_log(
                kind, object_id if log.id_attribute is not None else None
            )
    except LogReadBusy as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="log_read_busy"
        ) from err
    except FlexMLReplyError as err:
        if err.code == RESULT_NOT_PERMITTED:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="log_not_permitted",
                translation_placeholders={"log": kind, "command": log.command},
            ) from err
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="log_read_failed",
            translation_placeholders={"log": kind, "error": str(err)},
        ) from err
    except (FlexCError, FlexMLError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="log_read_failed",
            translation_placeholders={"log": kind, "error": str(err)},
        ) from err
    # The panel always sends the whole log; the limit only shortens the result.
    entries: list[Any] = records[: call.data[ATTR_LIMIT]]
    return {
        "log": kind,
        "count": len(entries),
        "total": len(records),
        "entries": entries,
    }


async def _async_set_clock(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(hass, call)
    try:
        offset = await coordinator.async_set_panel_clock()
    except ClockNotConfirmed as err:
        if err.offset is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="set_clock_not_read_back",
            ) from err
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="set_clock_not_confirmed",
            translation_placeholders={"offset": str(err.offset)},
        ) from err
    except FlexMLReplyError as err:
        if err.code == RESULT_NOT_PERMITTED:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="set_clock_not_permitted"
            ) from err
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="set_clock_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    except (FlexCError, FlexMLError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="set_clock_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    return {"clock_offset": offset}


async def _async_repair_ethernet_totals(
    hass: HomeAssistant, call: ServiceCall
) -> ServiceResponse:
    coordinator = _coordinator(hass, call)
    try:
        return await coordinator.async_repair_ethernet_totals(
            call.data["offsets"], call.data.get("confirmation")
        )
    except EthernetRepairError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="ethernet_repair_invalid"
        ) from err
    except (HomeAssistantError, OSError, TypeError, ValueError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="ethernet_repair_save_failed"
        ) from err


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's services (once).

    The panel logs hold who came and went and when, so reading them is limited
    to Home Assistant administrators. Setting the panel clock changes the
    panel, so it is limited to administrators too.
    """
    if hass.services.has_service(DOMAIN, SERVICE_GET_LOG):
        return

    async def get_log(call: ServiceCall) -> ServiceResponse:
        return await _async_get_log(hass, call)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_GET_LOG,
        get_log,
        schema=GET_LOG_SCHEMA,  # type: ignore[arg-type]
        supports_response=SupportsResponse.ONLY,
    )

    async def set_clock(call: ServiceCall) -> ServiceResponse:
        return await _async_set_clock(hass, call)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_SET_CLOCK,
        set_clock,
        schema=SET_CLOCK_SCHEMA,  # type: ignore[arg-type]
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def repair_ethernet_totals(call: ServiceCall) -> ServiceResponse:
        return await _async_repair_ethernet_totals(hass, call)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_REPAIR_ETHERNET_TOTALS,
        repair_ethernet_totals,
        schema=REPAIR_ETHERNET_SCHEMA,  # type: ignore[arg-type]
        supports_response=SupportsResponse.ONLY,
    )
