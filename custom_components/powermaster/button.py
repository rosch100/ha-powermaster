"""PowerMaster+ button that runs the configured command script once (command test)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import CONF_HOST, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import PowerMasterConfigEntry
from .client import PowerMasterError
from .const import CONF_COMMAND_FILE, options_with_defaults
from .coordinator import PowerMasterCoordinator
from .device import device_info

# Each press runs the command script. The script can shut the host down, so the button
# is disabled in the entity registry by default and must be enabled on purpose.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the command test button."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            PowerMasterRunCommandTestButton(
                coordinator,
                entry.data[CONF_HOST],
                device_info(entry, coordinator.data["spec"]),
            )
        ]
    )


class PowerMasterRunCommandTestButton(
    CoordinatorEntity[PowerMasterCoordinator], ButtonEntity
):
    """Runs the command script that is set in the options, once."""

    _attr_has_entity_name = True
    _attr_translation_key = "run_command_test"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        host: str,
        device_info: DeviceInfo,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"powermaster_{host}_run_command_test"
        self._attr_device_info = device_info

    async def async_press(self) -> None:
        """Run the configured command script once."""
        command_file = options_with_defaults(self.coordinator.config_entry.options)[
            CONF_COMMAND_FILE
        ]
        try:
            await self.coordinator.client.async_run_command_test(command_file)
        except PowerMasterError as err:
            raise HomeAssistantError(f"Command test failed: {err}") from err
