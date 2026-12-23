"""Config flow for SPC FlexC."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CONF_CALENDARS,
    CONF_CLOCK_SYNC,
    CONF_COMMAND_PASSWORD,
    CONF_COMMAND_USERNAME,
    CONF_CUSTOM_IV,
    CONF_KEY,
    CONF_PORT,
    CONF_USER_ALIASES,
    DEFAULT_CALENDARS,
    DEFAULT_CLOCK_SYNC,
    DEFAULT_PORT,
    DOMAIN,
)
from .flexc.iv import parse_custom_iv

_ADVANCED = "advanced"


def _config_schema(
    defaults: dict[str, Any] | None = None,
) -> vol.Schema:
    """Return the SPC FlexC configuration schema."""
    defaults = defaults or {}

    return vol.Schema(
        {
            vol.Required(
                CONF_HOST,
                default=defaults.get(CONF_HOST, ""),
            ): str,
            vol.Optional(
                CONF_PORT,
                default=defaults.get(CONF_PORT, DEFAULT_PORT),
            ): int,
            vol.Required(
                CONF_KEY,
                default=defaults.get(CONF_KEY, ""),
            ): selector.TextSelector(
                selector.TextSelectorConfig(
                    type=selector.TextSelectorType.PASSWORD,
                )
            ),
            vol.Required(
                CONF_COMMAND_USERNAME,
                default=defaults.get(CONF_COMMAND_USERNAME, ""),
            ): str,
            vol.Required(
                CONF_COMMAND_PASSWORD,
                default=defaults.get(CONF_COMMAND_PASSWORD, ""),
            ): selector.TextSelector(
                selector.TextSelectorConfig(
                    type=selector.TextSelectorType.PASSWORD,
                )
            ),
            vol.Optional(_ADVANCED): section(
                vol.Schema(  # type: ignore[arg-type]
                    {
                        vol.Optional(
                            CONF_CUSTOM_IV,
                            description={
                                "suggested_value": defaults.get(CONF_CUSTOM_IV, "")
                            },
                        ): selector.TextSelector(
                            selector.TextSelectorConfig(
                                type=selector.TextSelectorType.PASSWORD,
                            )
                        ),
                    }
                ),
                {"collapsed": True},
            ),
        }
    )


def _connection_data(
    user_input: dict[str, Any], existing: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Flatten advanced settings without dropping unrelated entry data."""
    data = {**(existing or {}), **user_input}
    advanced = data.pop(_ADVANCED, None)
    if advanced is not None:
        custom_iv = parse_custom_iv(advanced.get(CONF_CUSTOM_IV))
        if custom_iv is None:
            data.pop(CONF_CUSTOM_IV, None)
        else:
            data[CONF_CUSTOM_IV] = custom_iv.hex()
    return data


class SpcFlexCConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for SPC FlexC."""

    VERSION = 1

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> SpcFlexCOptionsFlow:
        """Expose display-name overrides in integration options."""
        return SpcFlexCOptionsFlow()

    def _host_is_configured(
        self,
        host: str,
        *,
        exclude_entry_id: str | None = None,
    ) -> bool:
        """Return whether the SPC host is already configured."""
        return any(
            entry.entry_id != exclude_entry_id and entry.data.get(CONF_HOST) == host
            for entry in self._async_current_entries()
        )

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial configuration step."""
        if user_input is not None:
            if self._host_is_configured(user_input[CONF_HOST]):
                return self.async_abort(reason="already_configured")

            try:
                data = _connection_data(user_input)
            except ValueError:
                return self.async_show_form(
                    step_id="user",
                    data_schema=_config_schema(user_input),  # type: ignore[arg-type]
                    errors={"base": "invalid_iv"},
                )

            # Do not use the IP address as the config entry unique_id.
            # A stable panel identifier (serial number) is assigned after
            # PANEL_SUMMARY is successfully retrieved during setup.
            return self.async_create_entry(
                title=f"SPC {user_input[CONF_HOST]}",
                data=data,
            )

        return self.async_show_form(
            step_id="user",
            data_schema=_config_schema(),  # type: ignore[arg-type]
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle reconfiguration of an existing SPC FlexC entry."""
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            if self._host_is_configured(
                user_input[CONF_HOST],
                exclude_entry_id=entry.entry_id,
            ):
                return self.async_abort(reason="already_configured")

            try:
                data = _connection_data(user_input, dict(entry.data))
            except ValueError:
                return self.async_show_form(
                    step_id="reconfigure",
                    data_schema=_config_schema(  # type: ignore[arg-type]
                        {**entry.data, **user_input}
                    ),
                    errors={"base": "invalid_iv"},
                )

            return self.async_update_reload_and_abort(
                entry,
                data=data,
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_config_schema(dict(entry.data)),  # type: ignore[arg-type]
        )


class SpcFlexCOptionsFlow(config_entries.OptionsFlow):
    """User display names, panel clock and calendars; never SPC credentials."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Configure aliases (one USER_ID=Display name per line), clock, calendars."""
        if user_input is not None:
            from .user_names import parse_user_aliases

            clock_sync = bool(user_input.get(CONF_CLOCK_SYNC, DEFAULT_CLOCK_SYNC))
            calendars = bool(user_input.get(CONF_CALENDARS, DEFAULT_CALENDARS))
            try:
                aliases = parse_user_aliases(user_input.get(CONF_USER_ALIASES, ""))
            except ValueError:
                return self.async_show_form(
                    step_id="init",
                    data_schema=self._schema(  # type: ignore[arg-type]
                        user_input.get(CONF_USER_ALIASES, ""), clock_sync, calendars
                    ),
                    errors={"base": "invalid_aliases"},
                )
            return self.async_create_entry(
                title="",
                data={
                    CONF_USER_ALIASES: aliases,
                    CONF_CLOCK_SYNC: clock_sync,
                    CONF_CALENDARS: calendars,
                },
            )
        existing = self.config_entry.options.get(CONF_USER_ALIASES, {})
        default = "\n".join(
            f"{user_id}={name}" for user_id, name in sorted(existing.items())
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self._schema(  # type: ignore[arg-type]
                default,
                self.config_entry.options.get(CONF_CLOCK_SYNC, DEFAULT_CLOCK_SYNC),
                self.config_entry.options.get(CONF_CALENDARS, DEFAULT_CALENDARS),
            ),
        )

    @staticmethod
    def _schema(default: str, clock_sync: bool, calendars: bool) -> vol.Schema:
        return vol.Schema(
            {
                vol.Optional(CONF_USER_ALIASES, default=default): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
                vol.Optional(
                    CONF_CLOCK_SYNC, default=clock_sync
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_CALENDARS, default=calendars
                ): selector.BooleanSelector(),
            }
        )
