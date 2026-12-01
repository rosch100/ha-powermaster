"""Select entity: the assumed OS shutdown time (writable option)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .const import CONF_ASSUMED_OS_SHUTDOWN
from .controls import PowerMasterOptionControl
from .device import device_info
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

# Option changes are written one at a time.
PARALLEL_UPDATES = 1


class AssumedOsShutdownSelect(PowerMasterOptionControl, SelectEntity):
    """Choose the assumed OS shutdown time from the choices of the PowerMaster+ page."""

    _attr_options = [str(choice) for choice in OS_SHUTDOWN_CHOICES]

    @property
    def current_option(self) -> str:
        return str(self._current)

    async def async_select_option(self, option: str) -> None:
        self._store(int(option))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the select entity of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [
            AssumedOsShutdownSelect(
                entry, info, CONF_ASSUMED_OS_SHUTDOWN, "assumed_os_shutdown"
            )
        ]
    )
