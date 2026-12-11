"""Tests for the SPC FlexC config flow."""

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.spc_flexc.const import (
    CONF_COMMAND_PASSWORD,
    CONF_COMMAND_USERNAME,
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
    assert entry.options["keep_clock_in_sync"] is True

    reopened = await hass.config_entries.options.async_init(entry.entry_id)
    assert reopened["type"] is FlowResultType.FORM
    alias_field = next(iter(reopened["data_schema"].schema))
    assert alias_field.default() == "1=Nicolas\n9995=Home Assistant"


async def test_options_keep_clock_in_sync(hass: HomeAssistant) -> None:
    """The clock option is on by default and can be turned off."""
    entry = MockConfigEntry(domain=DOMAIN, title="SPC", data=OLD_DATA, options={})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key): key for key in result["data_schema"].schema}
    assert fields["keep_clock_in_sync"].default() is True

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_aliases": "", "keep_clock_in_sync": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["keep_clock_in_sync"] is False

    reopened = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key): key for key in reopened["data_schema"].schema}
    assert fields["keep_clock_in_sync"].default() is False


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
