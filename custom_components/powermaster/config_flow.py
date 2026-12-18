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
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import (
    PowerMasterAuthError,
    PowerMasterClient,
    PowerMasterError,
    base_url,
    host_unique_id,
    normalize_host,
    validate_command_file_name,
)
from .const import (
    CONF_ASSUMED_OS_SHUTDOWN,
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_COMMAND_FILE,
    CONF_ENABLE_SCHEDULED_SELFTEST,
    CONF_PING_TARGET,
    CONF_SAFETY_MARGIN,
    CONF_SELFTEST_INTERVAL_DAYS,
    CONF_TURN_OFF_UPS,
    DEFAULT_PORT,
    DOMAIN,
    MAX_SELFTEST_INTERVAL_DAYS,
    MIN_SELFTEST_INTERVAL_DAYS,
    OS_SHUTDOWN_MEASURED,
    SECONDS_PER_MINUTE,
    options_with_defaults,
)
from .os_shutdown_measurement import is_valid_ping_target
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

_PASSWORD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
    }
)

REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR})

# The host is part of every entity ID and unique ID, so it cannot be changed here.
RECONFIGURE_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
    }
)


_MAX_SAFETY_MARGIN_MINUTES = OS_SHUTDOWN_CHOICES[-1] // SECONDS_PER_MINUTE

_OS_SHUTDOWN_OPTIONS = [
    selector.SelectOptionDict(value=OS_SHUTDOWN_MEASURED, label=OS_SHUTDOWN_MEASURED),
    *(
        selector.SelectOptionDict(
            value=str(choice), label=f"{choice // SECONDS_PER_MINUTE} min"
        )
        for choice in OS_SHUTDOWN_CHOICES
    ),
]


def _os_shutdown_option(value: Any) -> int | str:
    """Return measured or a valid page choice in seconds."""
    if value == OS_SHUTDOWN_MEASURED:
        return OS_SHUTDOWN_MEASURED
    coerced = int(value)
    if coerced not in OS_SHUTDOWN_CHOICES:
        raise vol.Invalid(f"unsupported OS shutdown choice: {value}")
    return coerced


def _command_file_option(value: str) -> str:
    """Accept only a plain command file name (no path)."""
    try:
        return validate_command_file_name(value)
    except ServiceValidationError as err:
        raise vol.Invalid(str(err)) from err


def _ping_target_option(value: str) -> str:
    """Accept empty or a host/IP that the ping observer can use."""
    cleaned = value.strip() if isinstance(value, str) else ""
    if cleaned and not is_valid_ping_target(cleaned):
        raise vol.Invalid(f"Invalid ping target for OS shutdown measurement: {cleaned}")
    return cleaned


OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_AUTO_APPLY_SHUTDOWN_SETTINGS): cv.boolean,
        # Form value is minutes; stored option remains seconds (see options step).
        vol.Required(CONF_SAFETY_MARGIN): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=_MAX_SAFETY_MARGIN_MINUTES)
        ),
        vol.Required(CONF_ASSUMED_OS_SHUTDOWN): vol.All(
            selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_OS_SHUTDOWN_OPTIONS,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="os_shutdown_source",
                )
            ),
            _os_shutdown_option,
        ),
        vol.Required(CONF_TURN_OFF_UPS): cv.boolean,
        vol.Required(CONF_COMMAND_FILE): vol.All(cv.string, _command_file_option),
        vol.Required(CONF_ENABLE_SCHEDULED_SELFTEST): cv.boolean,
        vol.Required(CONF_SELFTEST_INTERVAL_DAYS): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_SELFTEST_INTERVAL_DAYS, max=MAX_SELFTEST_INTERVAL_DAYS),
        ),
        vol.Optional(CONF_PING_TARGET, default=""): vol.All(
            cv.string, _ping_target_option
        ),
    }
)


def _normalized_user_input(data: Mapping[str, Any]) -> dict[str, Any]:
    """Copy flow data with a clean host (no scheme/path/port in the field)."""
    normalized = dict(data)
    normalized[CONF_HOST] = normalize_host(str(data[CONF_HOST]))
    return normalized


def _host_already_configured(flow: ConfigFlow, host: str) -> bool:
    """True if any entry matches this host after normalization (legacy unique_ids)."""
    wanted = host_unique_id(host)
    for entry in flow._async_current_entries(include_ignore=True):
        other = entry.data.get(CONF_HOST)
        if other is not None and host_unique_id(str(other)) == wanted:
            return True
    return False


async def _async_validate(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> dict[str, str]:
    """Log in once and return form errors; an empty dict means success."""
    try:
        url = base_url(data[CONF_HOST], data[CONF_PORT])
    except ValueError:
        return {"base": "cannot_connect"}
    client = PowerMasterClient(
        async_get_clientsession(hass),
        url,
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
            try:
                user_input = _normalized_user_input(user_input)
            except ValueError:
                errors = {"base": "cannot_connect"}
            else:
                await self.async_set_unique_id(host_unique_id(user_input[CONF_HOST]))
                self._abort_if_unique_id_configured()
                if _host_already_configured(self, user_input[CONF_HOST]):
                    return self.async_abort(reason="already_configured")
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
    """Options as form suggestions; safety margin as minutes, shutdown dropdown as text."""
    values = options_with_defaults(options)
    return {
        **values,
        CONF_SAFETY_MARGIN: values[CONF_SAFETY_MARGIN] // SECONDS_PER_MINUTE,
        CONF_ASSUMED_OS_SHUTDOWN: str(values[CONF_ASSUMED_OS_SHUTDOWN]),
    }


def _safety_margin_seconds_from_form(minutes: int, stored_seconds: int) -> int:
    """Convert form minutes to stored seconds without silently shortening remainder.

    The options form edits whole minutes. A legacy store of 239 s suggests 3 min;
    accepting that suggestion must keep 239 s, not write 180 s. Changing the
    minutes field stores an exact whole-minute value.
    """
    if (
        minutes == stored_seconds // SECONDS_PER_MINUTE
        and stored_seconds % SECONDS_PER_MINUTE
    ):
        return stored_seconds
    return minutes * SECONDS_PER_MINUTE


class PowerMasterOptionsFlow(OptionsFlow):
    """Change the defaults of the automatic shutdown settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and store the options."""
        if user_input is not None:
            stored = options_with_defaults(self.config_entry.options)[
                CONF_SAFETY_MARGIN
            ]
            user_input[CONF_SAFETY_MARGIN] = _safety_margin_seconds_from_form(
                user_input[CONF_SAFETY_MARGIN], stored
            )
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, _suggested_options(self.config_entry.options)
            ),
        )
