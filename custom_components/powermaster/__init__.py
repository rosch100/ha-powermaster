"""PowerMaster+ integration (local REST API; reads values and writes shutdown settings on request)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import PowerMasterClient, base_url
from .const import DOMAIN
from .coordinator import PowerMasterCoordinator
from .services import async_register_services

PLATFORMS: list[Platform] = [Platform.SENSOR]

type PowerMasterConfigEntry = ConfigEntry[PowerMasterCoordinator]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the PowerMaster+ services."""
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PowerMasterConfigEntry) -> None:
    """Set up PowerMaster+ from a config entry."""
    client = PowerMasterClient(
        async_get_clientsession(hass),
        base_url(entry.data[CONF_HOST], entry.data[CONF_PORT]),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coordinator = PowerMasterCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _remove_button_entities(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


def _remove_button_entities(hass: HomeAssistant, entry: PowerMasterConfigEntry) -> None:
    """Remove the button of earlier versions; the command test is a service now.

    A button could be pressed by every user who may control the entity, but the
    command test runs a script that can shut the host down and is admin only.
    """
    registry = er.async_get(hass)
    for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if registry_entry.domain == "button":
            registry.async_remove(registry_entry.entity_id)


async def _async_options_updated(
    hass: HomeAssistant, entry: PowerMasterConfigEntry
) -> None:
    """Reload the entry so that the sensors use the changed options."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: PowerMasterConfigEntry
) -> None:
    """Unload a PowerMaster+ config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unload_failed",
        )
