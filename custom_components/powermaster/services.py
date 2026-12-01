"""Service that writes the recommended shutdown settings to PowerMaster+."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .client import PowerMasterError, PowerMasterUnverifiedError
from .const import (
    CONF_COMMAND_FILE,
    CONF_TURN_OFF_UPS,
    DOMAIN,
    SERVICE_APPLY_RECOMMENDED,
    SERVICE_RUN_COMMAND_TEST,
    options_with_defaults,
)
from .coordinator import PowerMasterCoordinator
from .shutdown_settings import ShutdownValues

ATTR_ENTRY_ID = "entry_id"

SERVICE_SCHEMA = vol.Schema({vol.Required(ATTR_ENTRY_ID): cv.string})


def build_shutdown_values(
    data: dict[str, Any], options: dict[str, Any]
) -> ShutdownValues:
    """Return the shutdown settings to write; refuse when the calculation reports a problem."""
    recommendation = data["recommendation"]
    if recommendation["problem"] is not None:
        raise ServiceValidationError(recommendation["problem"])
    return ShutdownValues(
        shutdown_time_seconds=recommendation["shutdown_time"],
        turn_off_ups=options[CONF_TURN_OFF_UPS],
    )


def _loaded_entry(
    hass: HomeAssistant, entry_id: str
) -> ConfigEntry[PowerMasterCoordinator]:
    """Return a loaded PowerMaster+ entry, or explain why there is none."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(f"No PowerMaster+ entry with id {entry_id}")
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(f"PowerMaster+ entry {entry_id} is not loaded")
    return entry


async def _async_apply_shutdown_settings(
    hass: HomeAssistant, call: ServiceCall
) -> None:
    entry = _loaded_entry(hass, call.data[ATTR_ENTRY_ID])
    coordinator = entry.runtime_data
    # Calculate from fresh readings, not from data up to one update interval old.
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        raise HomeAssistantError("PowerMaster+ could not be read; nothing was changed")
    values = build_shutdown_values(
        coordinator.data, options_with_defaults(entry.options)
    )
    try:
        await coordinator.client.async_apply_shutdown_settings(values)
    except PowerMasterUnverifiedError as err:
        raise HomeAssistantError(
            "PowerMaster+ may have stored the settings, but they could not be verified; "
            f"check them in the web UI: {err}"
        ) from err
    except PowerMasterError as err:
        raise HomeAssistantError(
            f"PowerMaster+ did not accept the settings: {err}"
        ) from err
    finally:
        # Show what PowerMaster+ reports now, whether the write succeeded or not.
        await coordinator.async_request_refresh()


async def run_command_test(entry: ConfigEntry[PowerMasterCoordinator]) -> None:
    """Run the command script of the options once; shared by the service and the button."""
    command_file = options_with_defaults(entry.options)[CONF_COMMAND_FILE]
    try:
        await entry.runtime_data.client.async_run_command_test(command_file)
    except PowerMasterError as err:
        raise HomeAssistantError(f"Command test failed: {err}") from err


def async_register_services(hass: HomeAssistant) -> None:
    """Register the PowerMaster+ services (once per Home Assistant start).

    Admin only: the services change the shutdown behaviour of the host, and the
    command test runs a script that can shut it down.
    """

    async def _apply(call: ServiceCall) -> None:
        await _async_apply_shutdown_settings(hass, call)

    async def _run_test(call: ServiceCall) -> None:
        await run_command_test(_loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    async_register_admin_service(
        hass, DOMAIN, SERVICE_APPLY_RECOMMENDED, _apply, schema=SERVICE_SCHEMA
    )
    async_register_admin_service(
        hass, DOMAIN, SERVICE_RUN_COMMAND_TEST, _run_test, schema=SERVICE_SCHEMA
    )
