"""Tests for the SPC FlexC config flow."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.spc_flexc.const import (
    CONF_COMMAND_PASSWORD,
    CONF_COMMAND_USERNAME,
    CONF_CUSTOM_IV,
    CONF_KEY,
    CONF_PORT,
    DOMAIN,
)

OLD_DATA = {
    CONF_HOST: "192.168.1.200",
    CONF_PORT: 52000,
    CONF_KEY: "1" * 64,
    CONF_COMMAND_USERNAME: "homeassistant",
    CONF_COMMAND_PASSWORD: "old-password",
}

NEW_DATA = {
    CONF_HOST: "192.168.1.201",
    CONF_PORT: 52001,
    CONF_KEY: "2" * 64,
    CONF_COMMAND_USERNAME: "new-homeassistant",
    CONF_COMMAND_PASSWORD: "new-password",
}


async def test_user_flow(hass: HomeAssistant) -> None:
    """Test the initial user config flow without opening a real FlexC socket."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch(
        "custom_components.spc_flexc.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            OLD_DATA,
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "SPC 192.168.1.200"
    assert result["data"] == OLD_DATA
    assert result["result"].unique_id is None


async def test_duplicate_host_aborts(hass: HomeAssistant) -> None:
    """Test that an already configured SPC host is rejected."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SPC",
        data=OLD_DATA,
        unique_id="SPC12345678",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        OLD_DATA,
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_flow(hass: HomeAssistant) -> None:
    """Test updating all SPC FlexC connection settings."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SPC",
        data=OLD_DATA,
        unique_id="SPC12345678",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        NEW_DATA,
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == NEW_DATA
    assert entry.unique_id == "SPC12345678"


async def test_reconfigure_duplicate_host_aborts(
    hass: HomeAssistant,
) -> None:
    """Test reconfiguration cannot reuse another SPC entry host."""
    first_entry = MockConfigEntry(
        domain=DOMAIN,
        title="SPC first",
        data=OLD_DATA,
        unique_id="SPC12345678",
    )
    first_entry.add_to_hass(hass)

    second_data = {
        **OLD_DATA,
        CONF_HOST: "192.168.1.250",
    }
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        title="SPC second",
        data=second_data,
        unique_id="SPC87654321",
    )
    second_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": first_entry.entry_id,
        },
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            **NEW_DATA,
            CONF_HOST: "192.168.1.250",
        },
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert first_entry.data == OLD_DATA
    assert first_entry.unique_id == "SPC12345678"


async def test_options_user_aliases(hass: HomeAssistant) -> None:
    """User aliases are saved independently of SPC connection credentials."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SPC",
        data=OLD_DATA,
        options={},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_aliases": "9995=Home Assistant\n1=Nicolas"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["user_aliases"] == {
        "9995": "Home Assistant",
        "1": "Nicolas",
    }
    assert entry.data == OLD_DATA
    assert entry.options["keep_clock_in_sync"] is False

    reopened = await hass.config_entries.options.async_init(entry.entry_id)
    assert reopened["type"] is FlowResultType.FORM
    alias_field = next(iter(reopened["data_schema"].schema))
    assert alias_field.default() == "1=Nicolas\n9995=Home Assistant"


async def test_options_keep_clock_in_sync(hass: HomeAssistant) -> None:
    """The clock option is off by default and can be turned on."""
    entry = MockConfigEntry(domain=DOMAIN, title="SPC", data=OLD_DATA, options={})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key): key for key in result["data_schema"].schema}
    assert fields["keep_clock_in_sync"].default() is False

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_aliases": "", "keep_clock_in_sync": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["keep_clock_in_sync"] is True

    reopened = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key): key for key in reopened["data_schema"].schema}
    assert fields["keep_clock_in_sync"].default() is True


async def test_options_read_calendars(hass: HomeAssistant) -> None:
    """The calendar option is off by default and can be turned on."""
    entry = MockConfigEntry(domain=DOMAIN, title="SPC", data=OLD_DATA, options={})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key): key for key in result["data_schema"].schema}
    assert fields["read_calendars"].default() is False

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_aliases": "", "read_calendars": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["read_calendars"] is True
    assert entry.options["keep_clock_in_sync"] is False


async def test_options_reject_invalid_aliases(hass: HomeAssistant) -> None:
    """Reject invalid user IDs without saving any options."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SPC",
        data=OLD_DATA,
        options={},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_aliases": "invalid=Home Assistant"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_aliases"}
    assert entry.options == {}


@pytest.mark.parametrize("value", ["", "AB" * 16])
async def test_user_flow_custom_iv(hass: HomeAssistant, value: str) -> None:
    """A blank IV preserves defaults; a valid IV is normalized and saved."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    fields = {str(key): val for key, val in result["data_schema"].schema.items()}
    assert fields["advanced"].options["collapsed"] is True

    with patch(
        "custom_components.spc_flexc.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**OLD_DATA, "advanced": {CONF_CUSTOM_IV: value}}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    expected = {**OLD_DATA, CONF_CUSTOM_IV: value.lower()} if value else OLD_DATA
    assert result["data"] == expected


@pytest.mark.parametrize("value", ["a" * 31, "z" * 32, "a" * 33, "a " * 16])
async def test_user_flow_invalid_iv(hass: HomeAssistant, value: str) -> None:
    """Malformed inputs cannot create a config entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**OLD_DATA, "advanced": {CONF_CUSTOM_IV: value}}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_iv"}


@pytest.mark.parametrize(
    ("advanced", "expected_iv"),
    [
        (None, "ab" * 16),
        ({CONF_CUSTOM_IV: "CD" * 16}, "cd" * 16),
        ({CONF_CUSTOM_IV: ""}, None),
        ({}, None),
    ],
)
async def test_reconfigure_custom_iv(
    hass: HomeAssistant, advanced: dict | None, expected_iv: str | None
) -> None:
    """Preserve, replace or remove a custom IV without losing entry identity."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**OLD_DATA, CONF_CUSTOM_IV: "ab" * 16},
        unique_id="SPC12345678",
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    fields = {str(key): val for key, val in result["data_schema"].schema.items()}
    iv_field = next(iter(fields["advanced"].schema.schema))
    assert iv_field.description["suggested_value"] == "ab" * 16

    submitted = dict(NEW_DATA)
    if advanced is not None:
        submitted["advanced"] = advanced
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], submitted
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    expected = dict(NEW_DATA)
    if expected_iv:
        expected[CONF_CUSTOM_IV] = expected_iv
    assert entry.data == expected
    assert entry.unique_id == "SPC12345678"


async def test_reconfigure_invalid_iv(hass: HomeAssistant) -> None:
    """A bad IV does not replace valid existing connection settings."""
    data = {**OLD_DATA, CONF_CUSTOM_IV: "ab" * 16}
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**NEW_DATA, "advanced": {CONF_CUSTOM_IV: "invalid"}}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_iv"}
    assert entry.data == data
