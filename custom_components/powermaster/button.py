"""Button: runs the command test now (the same as the admin service)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .controls import PowerMasterControl
from .device import device_info
from .services import run_command_test

# Each press runs the script once; they run one at a time.
PARALLEL_UPDATES = 1


class RunCommandTestButton(PowerMasterControl, ButtonEntity):
    """Runs the command script now; a script that shuts down the host really shuts it down."""

    async def async_press(self) -> None:
        await run_command_test(self._entry)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the button of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [
            RunCommandTestButton(
                entry, info, "button_run_command_test", "run_command_test"
            )
        ]
    )
