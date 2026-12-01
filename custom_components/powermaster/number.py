"""Number entity: the safety margin (writable option)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .const import CONF_SAFETY_MARGIN
from .controls import PowerMasterOptionControl
from .device import device_info
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

# Option changes are written one at a time.
PARALLEL_UPDATES = 1

# Same range as the options flow: no margin, up to the largest OS shutdown choice.
MIN_SAFETY_MARGIN = 0
MAX_SAFETY_MARGIN = OS_SHUTDOWN_CHOICES[-1]


class SafetyMarginNumber(PowerMasterOptionControl, NumberEntity):
    """Seconds added to the assumed OS shutdown time."""

    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = MIN_SAFETY_MARGIN
    _attr_native_max_value = MAX_SAFETY_MARGIN
    _attr_native_step = 1

    @property
    def native_value(self) -> float:
        return float(self._current)

    async def async_set_native_value(self, value: float) -> None:
        self._store(int(value))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the number entity of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [SafetyMarginNumber(entry, info, CONF_SAFETY_MARGIN, "safety_margin")]
    )
