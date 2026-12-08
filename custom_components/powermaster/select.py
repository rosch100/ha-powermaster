"""Select entity: the assumed OS shutdown time (writable option)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .const import CONF_ASSUMED_OS_SHUTDOWN, OS_SHUTDOWN_MEASURED
from .controls import OptionControl
from .device import device_info
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

# Option changes are written one at a time.
PARALLEL_UPDATES = 1

OS_SHUTDOWN_VALUES: list[str] = [
    OS_SHUTDOWN_MEASURED,
    *(str(choice) for choice in OS_SHUTDOWN_CHOICES),
]


class AssumedOsShutdownSelect(OptionControl, SelectEntity):
    """Choose the assumed OS shutdown time from a measurement or the page choices."""

    _attr_options = OS_SHUTDOWN_VALUES

    @property
    def current_option(self) -> str:
        return str(self._current)

    async def async_select_option(self, option: str) -> None:
        self._store(option if option == OS_SHUTDOWN_MEASURED else int(option))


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
