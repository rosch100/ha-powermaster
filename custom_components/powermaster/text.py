"""Text entity: the command script that the command test runs (writable option)."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .const import CONF_COMMAND_FILE
from .controls import PowerMasterOptionControl
from .device import device_info

# Option changes are written one at a time.
PARALLEL_UPDATES = 1


class CommandFileText(PowerMasterOptionControl, TextEntity):
    """Name of the command script; it must not be empty."""

    _attr_native_min = 1

    @property
    def native_value(self) -> str:
        return str(self._current)

    async def async_set_value(self, value: str) -> None:
        self._store(value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the text entity of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [CommandFileText(entry, info, CONF_COMMAND_FILE, "command_file")]
    )
