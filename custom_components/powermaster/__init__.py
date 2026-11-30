"""PowerMaster+ integration (local REST API, read-only)."""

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
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import PowerMasterClient, base_url
from .const import DOMAIN
from .coordinator import PowerMasterCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

type PowerMasterConfigEntry = ConfigEntry[PowerMasterCoordinator]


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
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant, entry: PowerMasterConfigEntry
) -> None:
    """Unload a PowerMaster+ config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unload_failed",
        )
