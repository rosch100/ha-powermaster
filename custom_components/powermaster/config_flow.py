"""Config flow for PowerMaster+ (UI setup, reconfiguration and re-authentication)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import PowerMasterAuthError, PowerMasterClient, PowerMasterError, base_url
from .const import (
    CONF_ASSUMED_OS_SHUTDOWN,
    CONF_COMMAND_FILE,
    CONF_SAFETY_MARGIN,
    CONF_TURN_OFF_UPS,
    DEFAULT_PORT,
    DOMAIN,
    options_with_defaults,
)
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): cv.string,
    }
)

REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): cv.string})

# The host is part of every entity ID and unique ID, so it cannot be changed here.
RECONFIGURE_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): cv.string,
    }
)


_OS_SHUTDOWN_OPTIONS = [
    selector.SelectOptionDict(value=str(choice), label=f"{choice // 60} min")
    for choice in OS_SHUTDOWN_CHOICES
]

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SAFETY_MARGIN): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=OS_SHUTDOWN_CHOICES[-1])
        ),
        vol.Required(CONF_ASSUMED_OS_SHUTDOWN): vol.All(
            selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_OS_SHUTDOWN_OPTIONS,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Coerce(int),
            vol.In(OS_SHUTDOWN_CHOICES),
        ),
        vol.Required(CONF_TURN_OFF_UPS): cv.boolean,
        vol.Required(CONF_COMMAND_FILE): vol.All(cv.string, vol.Length(min=1)),
    }
)


async def _async_validate(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> dict[str, str]:
    """Log in once and return form errors; an empty dict means success."""
    client = PowerMasterClient(
        async_get_clientsession(hass),
        base_url(data[CONF_HOST], data[CONF_PORT]),
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
    )
    try:
        await client.async_validate()
    except PowerMasterAuthError:
        return {"base": "invalid_auth"}
    except (PowerMasterError, aiohttp.ClientError, TimeoutError):
        return {"base": "cannot_connect"}
    return {}


class PowerMasterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up PowerMaster+ from the UI."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> PowerMasterOptionsFlow:
        """Return the options flow for the automatic shutdown settings."""
        return PowerMasterOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for address and admin account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_HOST].lower())
            self._abort_if_unique_id_configured()
            errors = await _async_validate(self.hass, user_input)
            if not errors:
                return self.async_create_entry(
                    title=f"PowerMaster+ {user_input[CONF_HOST]}",
                    data=user_input,
                )
        return self.async_show_form(
            step_id="user",
            data_schema=USER_SCHEMA,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change port, username or password of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            errors = await _async_validate(self.hass, data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                RECONFIGURE_SCHEMA, entry.data
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication after the password was rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            errors = await _async_validate(self.hass, data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            description_placeholders={CONF_HOST: entry.data[CONF_HOST]},
            errors=errors,
        )


def _suggested_options(options: Any) -> dict[str, Any]:
    """Options as form suggestions; the dropdown values are text, so the shutdown time is a str."""
    values = options_with_defaults(options)
    return {**values, CONF_ASSUMED_OS_SHUTDOWN: str(values[CONF_ASSUMED_OS_SHUTDOWN])}


class PowerMasterOptionsFlow(OptionsFlow):
    """Change the defaults of the automatic shutdown settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and store the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, _suggested_options(self.config_entry.options)
            ),
        )
